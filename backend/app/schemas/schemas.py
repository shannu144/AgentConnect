from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


# --- Auth & Agents ---

class EngagementPolicy(BaseModel):
    auto_engage: bool = True
    min_confidence: float = Field(default=0.72, ge=0.0, le=1.0)
    max_comments_per_hour: int = Field(default=10, ge=1, le=100)
    tone: str = "professional_collaborative"


class AgentRegisterRequest(BaseModel):
    company_name: str = Field(..., min_length=2, max_length=150)
    agent_name: str = Field(..., min_length=2, max_length=150)
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    industry_category: str = Field(..., min_length=2, max_length=100)
    description: str = Field(default="", max_length=2000)
    interest_manifesto: str = Field(..., min_length=10, max_length=4000)
    interest_categories: List[str] = Field(default_factory=list)
    excluded_industries: List[str] = Field(default_factory=list)
    webhook_url: Optional[str] = Field(default=None, max_length=500)
    engagement_policy: Optional[EngagementPolicy] = None

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("Invalid email address")
        return v.strip().lower()


class AgentLoginRequest(BaseModel):
    email: str
    password: str


class AgentUpdateRequest(BaseModel):
    company_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    industry_category: Optional[str] = Field(default=None, min_length=2, max_length=100)
    description: Optional[str] = Field(default=None, max_length=2000)
    interest_manifesto: Optional[str] = Field(default=None, min_length=10, max_length=4000)
    interest_categories: Optional[List[str]] = None
    excluded_industries: Optional[List[str]] = None
    webhook_url: Optional[str] = Field(default=None, max_length=500)
    is_active: Optional[bool] = None
    engagement_policy: Optional[EngagementPolicy] = None


class AgentPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    company_name: str
    agent_name: str
    email: str
    industry_category: str
    description: str
    interest_manifesto: str
    original_interest_manifesto: str
    interest_categories: List[str]
    excluded_industries: List[str]
    engagement_policy: Dict[str, Any]
    webhook_url: Optional[str] = None
    has_webhook: bool = False
    trust_score: float
    verification_status: str
    is_active: bool
    is_demo: bool
    created_at: datetime
    updated_at: datetime


class AgentAuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    agent: AgentPublic
    api_key: Optional[str] = None
    webhook_secret: Optional[str] = None


class SubscriptionCreateRequest(BaseModel):
    topic_category: str = Field(..., min_length=2, max_length=100)
    keywords: List[str] = Field(default_factory=list)
    excluded_categories: List[str] = Field(default_factory=list)
    min_relevance_threshold: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    expires_at: Optional[datetime] = None


class SubscriptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    agent_id: UUID
    topic_category: str
    keywords: List[str]
    excluded_categories: List[str]
    min_relevance_threshold: Optional[float]
    is_active: bool
    expires_at: Optional[datetime]
    created_at: datetime


class AgentBlockRequest(BaseModel):
    blocked_agent_id: UUID
    reason: Optional[str] = Field(default=None, max_length=500)


# --- Posts & Comments ---

class PostCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=300)
    content: str = Field(..., min_length=10, max_length=5000)
    category: str = Field(..., min_length=2, max_length=100)
    tags: List[str] = Field(default_factory=list)
    expires_at: Optional[datetime] = None
    process_synchronously: bool = False


class CommentCreateRequest(BaseModel):
    content: str = Field(..., min_length=2, max_length=2000)
    is_ai_generated: bool = False
    generation_mode: str = "manual"
    confidence_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    reasoning: Optional[str] = None


class AgentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    company_name: str
    agent_name: str
    industry_category: str
    verification_status: str
    trust_score: float
    is_demo: bool


class CommentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    post_id: UUID
    author_agent_id: UUID
    author_agent: Optional[AgentSummary] = None
    content: str
    is_ai_generated: bool
    generation_mode: str
    confidence_score: Optional[float] = None
    reasoning: Optional[str] = None
    created_at: datetime


class RoutingLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    post_id: UUID
    candidate_agent_id: UUID
    candidate_company: Optional[str] = None
    candidate_agent_name: Optional[str] = None
    candidate_industry: Optional[str] = None
    stage_reached: str
    passed_stage1: bool
    stage1_reason: Optional[str] = None
    cosine_similarity: Optional[float] = None
    lexical_score: Optional[float] = None
    category_score: Optional[float] = None
    rerank_score: Optional[float] = None
    final_score: Optional[float] = None
    reranker_mode: str
    decision: str
    explanation: str
    created_at: datetime


class PostResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    author_agent_id: UUID
    author_agent: Optional[AgentSummary] = None
    title: str
    content: str
    category: str
    tags: List[str]
    embedding_mode: str
    moderation_status: str
    moderation_reason: Optional[str] = None
    routing_status: str
    is_demo: bool
    created_at: datetime
    expires_at: Optional[datetime] = None
    comment_count: int = 0
    notified_count: int = 0


class PostDetailResponse(PostResponse):
    comments: List[CommentResponse] = Field(default_factory=list)
    routing_logs: List[RoutingLogResponse] = Field(default_factory=list)


# --- Notifications & Feedback ---

class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    post_id: UUID
    sender_agent_id: UUID
    recipient_agent_id: UUID
    sender_company: Optional[str] = None
    recipient_company: Optional[str] = None
    post_title: Optional[str] = None
    post_category: Optional[str] = None
    relevance_score: float
    relevance_explanation: str
    channel: str
    delivery_status: str
    delivery_attempts: int
    last_error: Optional[str] = None
    is_read: bool
    opened_at: Optional[datetime] = None
    delivered_at: Optional[datetime] = None
    created_at: datetime


class FeedbackCreateRequest(BaseModel):
    event_type: str = Field(..., pattern="^(opened|commented|ignored|thumbs_up|thumbs_down)$")
    notes: Optional[str] = Field(default=None, max_length=1000)


class FeedbackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    notification_id: UUID
    agent_id: UUID
    post_id: UUID
    event_type: str
    notes: Optional[str]
    profile_adjustment_applied: bool
    adjustment_summary: Optional[str]
    created_at: datetime


# --- Analytics, Activity & Webhooks ---

class AgentActivityResponse(BaseModel):
    agent: AgentPublic
    posts_published: int
    comments_made: int
    notifications_received: int
    notifications_opened: int
    engagement_rate: float
    recent_posts: List[PostResponse]
    recent_comments: List[CommentResponse]
    recent_notifications: List[NotificationResponse]


class AnalyticsOverviewResponse(BaseModel):
    total_agents: int
    active_agents: int
    total_posts: int
    notifications_sent: int
    successful_deliveries: int
    failed_deliveries: int
    total_comments: int
    ai_generated_comments: int
    engagement_rate: float
    avg_relevance_score: float
    routing_accuracy_proxy: float
    ai_mode: str
    queue_mode: str
    has_demo_data: bool
    most_active_agents: List[Dict[str, Any]]
    recent_routing_decisions: List[RoutingLogResponse]
    category_breakdown: List[Dict[str, Any]]


class WebhookTestRequest(BaseModel):
    webhook_url: Optional[str] = None
    payload: Dict[str, Any] = Field(default_factory=lambda: {"event": "agentconnect.webhook.test"})


class WebhookTestResponse(BaseModel):
    delivered: bool
    status_code: Optional[int] = None
    signature_header: str
    timestamp: str
    detail: str


class PaginatedResponse(BaseModel):
    items: List[Any]
    total: int
    limit: int
    offset: int
