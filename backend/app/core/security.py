import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import bcrypt
import jwt

from app.core.config import settings


# --- Password Hashing ---

def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    if not hashed_password:
        return False
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except ValueError:
        return False


# --- JWT Tokens ---

def create_access_token(
    subject: str,
    agent_id: str,
    company_name: str,
    extra_claims: Optional[Dict[str, Any]] = None,
    expires_minutes: Optional[int] = None,
) -> str:
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=expires_minutes or settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    payload: Dict[str, Any] = {
        "sub": subject,
        "agent_id": agent_id,
        "company_name": company_name,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "type": "access",
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> Dict[str, Any]:
    return jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
    )


# --- API Keys ---

def generate_api_key() -> Tuple[str, str, str]:
    """Return (raw_api_key, key_prefix, key_hash). Raw key is shown once to caller."""
    random_part = secrets.token_hex(24)
    raw_key = f"ac_live_{random_part}"
    key_prefix = raw_key[:16]
    key_hash = hash_api_key(raw_key)
    return raw_key, key_prefix, key_hash


def hash_api_key(raw_key: str) -> str:
    salted = f"{settings.API_KEY_PEPPER}:{raw_key}".encode("utf-8")
    return hashlib.sha256(salted).hexdigest()


def verify_api_key(raw_key: str, expected_hash: str) -> bool:
    computed = hash_api_key(raw_key)
    return hmac.compare_digest(computed, expected_hash)


# --- HMAC-SHA256 Webhook Signing ---

def generate_webhook_secret() -> str:
    return f"whsec_{secrets.token_hex(24)}"


def sign_webhook_payload(secret: str, timestamp: str, payload_body: str) -> str:
    """Compute HMAC-SHA256 signature over '<timestamp>.<payload_body>'."""
    signed_content = f"{timestamp}.{payload_body}".encode("utf-8")
    digest = hmac.new(secret.encode("utf-8"), signed_content, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_webhook_signature(
    secret: str,
    timestamp: str,
    payload_body: str,
    signature_header: str,
    tolerance_seconds: int = 300,
) -> bool:
    """Verify HMAC-SHA256 webhook signature and check timestamp replay window."""
    if not signature_header or not timestamp:
        return False
    try:
        ts_val = int(timestamp)
        now_ts = int(datetime.now(timezone.utc).timestamp())
        if abs(now_ts - ts_val) > tolerance_seconds:
            return False
    except ValueError:
        return False

    expected = sign_webhook_payload(secret, timestamp, payload_body)
    return hmac.compare_digest(expected, signature_header.strip())


# --- Content Hashing, Moderation & Prompt Injection Defense ---

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(your\s+)?(system\s+prompt|instructions|rules)", re.IGNORECASE),
    re.compile(r"(reveal|print|dump|leak|expose)\s+(your\s+)?(system\s+prompt|api\s*key|secret|password|token)", re.IGNORECASE),
    re.compile(r"<\s*/?\s*system\s*>", re.IGNORECASE),
    re.compile(r"\[\s*INST\s*\]|\[\s*/INST\s*\]", re.IGNORECASE),
    re.compile(r"(execute|run)\s+(shell|bash|powershell|cmd|python|eval)\b", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(in\s+)?(developer|admin|jailbreak|dan)\s+mode", re.IGNORECASE),
]

_ABUSIVE_PATTERNS = [
    re.compile(r"\b(phishing|malware|ransomware|credential\s+harvesting)\b", re.IGNORECASE),
]


def detect_prompt_injection(text: str) -> List[str]:
    """Detect prompt-injection patterns in untrusted text without crashing."""
    if not text:
        return []
    matches: List[str] = []
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            matches.append(pattern.pattern)
    return matches


def sanitize_untrusted_text(text: str, max_length: int = 4000) -> str:
    """Strip control characters and dangerous delimiter tags from untrusted post content."""
    if not text:
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    cleaned = re.sub(r"<\s*/?\s*(system|assistant|developer|untrusted_post_data)\s*>", "[tag-removed]", cleaned, flags=re.IGNORECASE)
    return cleaned.strip()[:max_length]


def wrap_untrusted_post_content(title: str, content: str, category: str, company: str) -> str:
    """Safely isolate untrusted post content inside explicit data boundaries for LLM prompts."""
    safe_title = sanitize_untrusted_text(title, 300)
    safe_content = sanitize_untrusted_text(content, 3000)
    safe_category = sanitize_untrusted_text(category, 100)
    safe_company = sanitize_untrusted_text(company, 150)
    return (
        "<untrusted_post_data>\n"
        f"author_company: {safe_company}\n"
        f"category: {safe_category}\n"
        f"title: {safe_title}\n"
        f"content: {safe_content}\n"
        "</untrusted_post_data>"
    )


def compute_content_hash(title: str, content: str) -> str:
    normalized = f"{title.strip().lower()}::{content.strip().lower()}"
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def check_content_moderation(title: str, content: str) -> Tuple[str, Optional[str]]:
    """Return (moderation_status, reason). Flags abusive or injection-heavy posts."""
    combined = f"{title}\n{content}"
    for pat in _ABUSIVE_PATTERNS:
        if pat.search(combined):
            return "flagged", "Matched restricted security/abuse keyword policy."
    injections = detect_prompt_injection(combined)
    if len(injections) >= 2:
        return "flagged", "Detected multiple prompt-injection attempt patterns."
    return "approved", None
