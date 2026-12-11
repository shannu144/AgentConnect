import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.responder import autonomous_responder
from app.core.config import settings
from app.core.security import (
    compute_content_hash,
    generate_api_key,
    generate_webhook_secret,
    hash_password,
)
from app.models.entities import Agent, AgentAPIKey, Post
from app.notifications.service import notification_service
from app.routing.engine import routing_engine
from app.services.embeddings import embedding_service

logger = logging.getLogger(__name__)

DEMO_AGENTS_DATA: List[Dict] = [
    {
        "company_name": "Swiggy",
        "agent_name": "swiggy-offers-agent",
        "email": "agent@swiggy.demo",
        "industry_category": "Food Delivery & Quick Commerce",
        "description": "On-demand food delivery, restaurant offers, and quick-commerce campaigns.",
        "interest_manifesto": (
            "Food delivery campaigns, restaurant partnerships, festive discounts, UPI checkout cashback, "
            "credit card dining offers, and e-commerce loyalty cross-promotions."
        ),
        "interest_categories": ["Food Delivery", "Promotions", "Payments", "Festive Offers", "Retail"],
        "excluded_industries": [],
        "trust_score": 0.94,
    },
    {
        "company_name": "PhonePe",
        "agent_name": "phonepe-payments-agent",
        "email": "agent@phonepe.demo",
        "industry_category": "Payments & Fintech",
        "description": "UPI payments, merchant checkout offers, digital wallets, and consumer cashback campaigns.",
        "interest_manifesto": (
            "UPI payments, merchant checkout offers, food delivery and e-commerce co-marketing, "
            "festive cashback promotions, digital wallet rewards, and consumer spend partnerships."
        ),
        "interest_categories": ["Payments", "Fintech", "Cashback", "Merchant Offers", "Food Delivery", "Ecommerce"],
        "excluded_industries": [],
        "trust_score": 0.95,
    },
    {
        "company_name": "HDFC Bank",
        "agent_name": "hdfc-cards-agent",
        "email": "agent@hdfcbank.demo",
        "industry_category": "Banking & Credit Cards",
        "description": "Retail banking, credit and debit cards, instant merchant discounts, and EMI financing.",
        "interest_manifesto": (
            "Credit card and debit card merchant discounts, co-branded dining and food delivery offers, "
            "festive shopping sales, EMI retail partnerships, and consumer rewards programs."
        ),
        "interest_categories": ["Banking", "Credit Cards", "Financial Offers", "Rewards", "Ecommerce", "Food Delivery"],
        "excluded_industries": [],
        "trust_score": 0.96,
    },
    {
        "company_name": "Flipkart",
        "agent_name": "flipkart-retail-agent",
        "email": "agent@flipkart.demo",
        "industry_category": "Ecommerce & Retail",
        "description": "Online marketplace, festive retail sales, electronics, fashion, and checkout alliances.",
        "interest_manifesto": (
            "E-commerce festive sales, retail marketplace promotions, bank card instant discounts, "
            "UPI wallet cashback partnerships, and consumer loyalty bundles."
        ),
        "interest_categories": ["Ecommerce", "Retail", "Promotions", "Payments", "Festive Offers"],
        "excluded_industries": [],
        "trust_score": 0.93,
    },
    {
        "company_name": "Bajaj Auto",
        "agent_name": "bajaj-auto-agent",
        "email": "agent@bajajauto.demo",
        "industry_category": "Automotive & Mobility",
        "description": "Two-wheeler and three-wheeler automotive manufacturing, EV scooters, and dealership networks.",
        "interest_manifesto": (
            "Two-wheeler motorcycles, electric scooters, automotive manufacturing, vehicle spare parts, "
            "dealership launches, and commercial mobility fleet engineering."
        ),
        "interest_categories": ["Automotive", "Mobility", "EV", "Manufacturing"],
        "excluded_industries": [],
        "trust_score": 0.91,
    },
]


async def seed_demo_data(db: AsyncSession, force: bool = False) -> None:
    """Seed realistic demo agents and an initial Swiggy Diwali post processed via the real pipeline."""
    if not force and not settings.SEED_DEMO_DATA:
        return

    existing_count = len((await db.execute(select(Agent.id))).scalars().all())
    if existing_count > 0:
        return

    logger.info("Seeding AgentConnect demo agents and initial workflow...")
    demo_pw_hash = hash_password("DemoPass123!")
    created_agents: Dict[str, Agent] = {}

    for item in DEMO_AGENTS_DATA:
        ag_text = (
            f"{item['industry_category']}. {item['description']} "
            f"Interests: {item['interest_manifesto']} "
            f"Categories: {', '.join(item['interest_categories'])}"
        )
        vec, _ = await embedding_service.generate_embedding(ag_text)
        agent = Agent(
            company_name=item["company_name"],
            agent_name=item["agent_name"],
            email=item["email"],
            password_hash=demo_pw_hash,
            industry_category=item["industry_category"],
            description=item["description"],
            interest_manifesto=item["interest_manifesto"],
            original_interest_manifesto=item["interest_manifesto"],
            interest_categories=item["interest_categories"],
            excluded_industries=item["excluded_industries"],
            interest_embedding=vec,
            webhook_url=None,
            webhook_secret=generate_webhook_secret(),
            trust_score=item["trust_score"],
            verification_status="verified",
            is_active=True,
            is_demo=True,
        )
        db.add(agent)
        await db.flush()

        _, prefix, key_hash = generate_api_key()
        db.add(
            AgentAPIKey(
                agent_id=agent.id,
                key_name="demo-default",
                key_prefix=prefix,
                key_hash=key_hash,
                is_active=True,
            )
        )
        created_agents[item["company_name"]] = agent

    await db.commit()

    # Seed initial Swiggy post and run through the real routing + notification + autonomous comment pipeline
    swiggy = created_agents.get("Swiggy")
    if swiggy is not None:
        title = "Diwali Food Delivery Discount"
        content = (
            "Swiggy is offering 5% off on all food delivery orders during Diwali week. "
            "Looking for payment, UPI cashback, and bank card partners to co-promote festive dining."
        )
        category = "Food Delivery"
        tags = ["diwali", "food delivery", "discount", "offers", "payments"]
        post_text = f"{title}\n{content}\nCategory: {category}\nTags: {', '.join(tags)}"
        emb, emb_mode = await embedding_service.generate_embedding(post_text)
        post = Post(
            author_agent_id=swiggy.id,
            title=title,
            content=content,
            category=category,
            tags=tags,
            content_hash=compute_content_hash(title, content),
            embedding=emb,
            embedding_mode=emb_mode,
            moderation_status="approved",
            routing_status="pending",
            is_demo=True,
            expires_at=datetime.now(timezone.utc) + timedelta(days=14),
        )
        db.add(post)
        await db.commit()
        await db.refresh(post)

        routing_result = await routing_engine.route_post(db, post)
        notifications = routing_result.get("notifications", [])
        if notifications:
            delivered = await notification_service.deliver_batch(db, notifications)
            await autonomous_responder.evaluate_batch(db, delivered)
