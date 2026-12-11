import hashlib
import logging
import math
import re
from typing import Dict, List, Tuple

import numpy as np
from openai import AsyncOpenAI

from app.core.config import settings

logger = logging.getLogger(__name__)

# Domain-agnostic B2B concept clusters (NO company names) used only in documented
# offline/demo fallback mode when OpenAI embeddings are unavailable.
_CONCEPT_CLUSTERS: Dict[str, Dict[str, float]] = {
    "food_dining_delivery": {
        "food": 1.0, "delivery": 1.0, "restaurant": 1.0, "dining": 0.9, "meal": 0.9,
        "grocery": 0.8, "quick commerce": 0.8, "kitchen": 0.7, "order": 0.5, "beverages": 0.7,
        "takeout": 0.8, "culinary": 0.7, "snacks": 0.7, "feast": 0.6,
    },
    "payments_upi_fintech": {
        "payment": 1.0, "payments": 1.0, "upi": 1.0, "wallet": 0.9, "checkout": 0.9,
        "merchant": 0.9, "cashback": 0.95, "transaction": 0.8, "digital payment": 1.0,
        "qr": 0.8, "fintech": 0.9, "pay": 0.7, "settlement": 0.7, "gateway": 0.8,
    },
    "banking_cards_credit": {
        "bank": 1.0, "banking": 1.0, "credit card": 1.0, "debit card": 0.95, "card": 0.8,
        "emi": 0.9, "loan": 0.8, "finance": 0.85, "financial": 0.85, "rewards": 0.8,
        "cashback": 0.85, "discount": 0.65, "spend": 0.7, "co-branded": 0.9,
    },
    "retail_ecommerce_offers": {
        "ecommerce": 1.0, "e-commerce": 1.0, "shopping": 1.0, "retail": 1.0, "sale": 0.9,
        "discount": 0.9, "offer": 0.9, "offers": 0.9, "promotion": 0.9, "promo": 0.8,
        "deal": 0.85, "deals": 0.85, "marketplace": 0.9, "consumer": 0.7, "checkout": 0.75,
    },
    "festive_seasonal_campaigns": {
        "diwali": 1.0, "festive": 1.0, "festival": 1.0, "holiday": 0.9, "seasonal": 0.9,
        "sale": 0.7, "celebration": 0.8, "campaign": 0.7, "week": 0.4, "special": 0.5,
    },
    "b2b_partnerships_loyalty": {
        "partner": 0.9, "partnership": 1.0, "co-marketing": 1.0, "loyalty": 0.9, "rewards": 0.85,
        "alliance": 0.9, "cross-promotion": 1.0, "voucher": 0.8, "coupon": 0.8,
    },
    "automotive_mobility": {
        "automobile": 1.0, "automotive": 1.0, "vehicle": 1.0, "motorcycle": 1.0, "scooter": 1.0,
        "car": 0.9, "two-wheeler": 1.0, "three-wheeler": 0.9, "ev": 0.85, "electric vehicle": 1.0,
        "dealership": 0.9, "engine": 0.9, "chassis": 0.9, "mobility": 0.8, "manufacturing": 0.75,
        "spare parts": 0.9, "fleet": 0.7,
    },
    "cloud_ai_enterprise_saas": {
        "saas": 1.0, "cloud": 1.0, "api": 0.9, "enterprise": 0.8, "software": 0.9,
        "ai": 0.9, "llm": 0.9, "analytics": 0.85, "automation": 0.85, "infrastructure": 0.8,
        "security": 0.8, "cybersecurity": 0.9, "platform": 0.7,
    },
    "logistics_supply_chain": {
        "logistics": 1.0, "supply chain": 1.0, "warehouse": 0.9, "shipping": 0.9,
        "freight": 0.95, "courier": 0.9, "last-mile": 0.9, "fulfillment": 0.9, "delivery": 0.5,
    },
    "travel_hospitality": {
        "travel": 1.0, "flight": 1.0, "hotel": 1.0, "hospitality": 1.0, "booking": 0.9,
        "tourism": 0.9, "airline": 0.95, "resort": 0.9,
    },
}

# Cross-cluster commercial synergy weights (purely domain-level, never brand-specific)
_CLUSTER_SYNERGIES: Dict[Tuple[str, str], float] = {
    ("food_dining_delivery", "payments_upi_fintech"): 0.78,
    ("food_dining_delivery", "banking_cards_credit"): 0.72,
    ("food_dining_delivery", "retail_ecommerce_offers"): 0.58,
    ("food_dining_delivery", "festive_seasonal_campaigns"): 0.70,
    ("food_dining_delivery", "b2b_partnerships_loyalty"): 0.65,
    ("payments_upi_fintech", "banking_cards_credit"): 0.80,
    ("payments_upi_fintech", "retail_ecommerce_offers"): 0.80,
    ("payments_upi_fintech", "festive_seasonal_campaigns"): 0.72,
    ("payments_upi_fintech", "b2b_partnerships_loyalty"): 0.75,
    ("banking_cards_credit", "retail_ecommerce_offers"): 0.76,
    ("banking_cards_credit", "festive_seasonal_campaigns"): 0.70,
    ("banking_cards_credit", "travel_hospitality"): 0.68,
    ("retail_ecommerce_offers", "festive_seasonal_campaigns"): 0.78,
    ("retail_ecommerce_offers", "logistics_supply_chain"): 0.65,
    ("automotive_mobility", "banking_cards_credit"): 0.30,  # auto loans exist, weak for daily food promos
}


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)?", text.lower())


class LocalSemanticEmbedder:
    """
    Deterministic 1536-dim semantic embedding generator used when OPENAI_API_KEY is unset
    or the OpenAI API is unreachable. Encodes B2B concept clusters, cross-domain synergies,
    and hashed token/bigram projections into an L2-normalized vector.
    """

    def __init__(self, dimensions: int = 1536) -> None:
        self.dimensions = dimensions
        self.cluster_names = list(_CONCEPT_CLUSTERS.keys())
        self.concept_dims = 512
        self.hash_dims = dimensions - self.concept_dims

    def embed(self, text: str) -> List[float]:
        vec = np.zeros(self.dimensions, dtype=np.float32)
        lowered = (text or "").lower()
        tokens = _tokenize(lowered)

        # 1. Concept cluster activation + synergy projection into [0..512)
        cluster_scores: Dict[str, float] = {}
        for cluster_name, keywords in _CONCEPT_CLUSTERS.items():
            score = 0.0
            for kw, weight in keywords.items():
                if " " in kw:
                    if kw in lowered:
                        score += weight * 1.3
                else:
                    count = tokens.count(kw)
                    if count > 0:
                        score += weight * min(2.0, 1.0 + 0.3 * (count - 1))
            if score > 0:
                cluster_scores[cluster_name] = min(score, 4.0)

        # Propagate cross-domain commercial synergies
        propagated = dict(cluster_scores)
        for (c1, c2), syn in _CLUSTER_SYNERGIES.items():
            if c1 in cluster_scores:
                propagated[c2] = max(propagated.get(c2, 0.0), cluster_scores[c1] * syn)
            if c2 in cluster_scores:
                propagated[c1] = max(propagated.get(c1, 0.0), cluster_scores[c2] * syn)

        # Map each cluster into a smooth multi-dimensional basis in [0..512)
        for idx, cname in enumerate(self.cluster_names):
            val = propagated.get(cname, 0.0)
            if val <= 0:
                continue
            stride = 40
            start = (idx * 37) % (self.concept_dims - stride)
            for offset in range(stride):
                # Deterministic orthogonal-like weights per cluster
                seed = f"{cname}:{offset}".encode("utf-8")
                h = int.from_bytes(hashlib.blake2b(seed, digest_size=4).digest(), "big")
                sign = 1.0 if (h & 1) == 0 else -1.0
                weight = 0.5 + ((h % 100) / 200.0)
                vec[start + offset] += float(val * sign * weight)

        # 2. Token & bigram feature hashing into [512..1536)
        features = list(tokens)
        features.extend(f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1))
        for feat in features:
            digest = hashlib.sha256(feat.encode("utf-8")).digest()
            slot = int.from_bytes(digest[:4], "big") % self.hash_dims
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[self.concept_dims + slot] += sign * 0.45

        norm = float(np.linalg.norm(vec))
        if norm > 1e-9:
            vec /= norm
        else:
            vec[0] = 1.0
        return vec.astype(float).tolist()


class EmbeddingService:
    """Generates vector embeddings via OpenAI text-embedding-3-small with explicit fallback."""

    def __init__(self) -> None:
        self.dimensions = settings.OPENAI_EMBEDDING_DIMENSIONS
        self.fallback = LocalSemanticEmbedder(dimensions=self.dimensions)
        self._client: AsyncOpenAI | None = (
            AsyncOpenAI(api_key=settings.OPENAI_API_KEY) if settings.has_openai_key else None
        )

    async def generate_embedding(self, text: str) -> Tuple[List[float], str]:
        """Return (embedding_vector, mode) where mode is 'openai' or 'local_semantic_fallback'."""
        cleaned = (text or "").strip()
        if not cleaned:
            return self.fallback.embed(""), "local_semantic_fallback"

        if self._client is not None:
            try:
                response = await self._client.embeddings.create(
                    model=settings.OPENAI_EMBEDDING_MODEL,
                    input=cleaned[:8000],
                    dimensions=self.dimensions,
                )
                return list(response.data[0].embedding), "openai"
            except Exception as exc:
                logger.warning("OpenAI embedding call failed (%s); using local_semantic_fallback.", exc)

        return self.fallback.embed(cleaned), "local_semantic_fallback"


def cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    a = np.asarray(vec_a, dtype=np.float32)
    b = np.asarray(vec_b, dtype=np.float32)
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom <= 1e-9:
        return 0.0
    sim = float(np.dot(a, b) / denom)
    return max(-1.0, min(1.0, sim))


embedding_service = EmbeddingService()
