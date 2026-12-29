"""Read-only, permission-scoped AI inventory assistant endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.assistant import answer_inventory_question
from app.core.database import get_db
from app.core.dependencies import get_language, require_permission
from app.i18n.translator import translator
from app.models.enterprise import AiConversationMessage
from app.models.user import User
from app.schemas.common import ApiResponse

router = APIRouter(prefix="/ai/assistant", tags=["AI Assistant"])


class AssistantQueryIn(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=1000)


@router.post("/ask", response_model=ApiResponse[dict[str, Any]])
def ask_assistant(
    payload: AssistantQueryIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("ai:assistant")),
) -> ApiResponse[dict[str, Any]]:
    result = answer_inventory_question(
        db,
        prompt=payload.prompt,
        user_id=user.id,
        user_role=user.role,
        language=language,
    )
    db.add(
        AiConversationMessage(
            user_id=user.id,
            role="user",
            content=payload.prompt[:1000],
            provider="user",
            sources_json=[],
            language=language,
        )
    )
    db.add(
        AiConversationMessage(
            user_id=user.id,
            role="assistant",
            content=str(result["answer"])[:4000],
            provider=str(result["provider"]),
            sources_json=result["sources"],
            language=language,
        )
    )
    db.commit()
    return ApiResponse(
        success=True,
        code="ASSISTANT_ANSWERED",
        message=translator.translate("ai.assistant_ready", language=language),
        data=result,
    )


@router.get("/history", response_model=ApiResponse[list[dict[str, Any]]])
def assistant_history(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("ai:assistant")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = list(
        db.execute(
            select(AiConversationMessage)
            .where(AiConversationMessage.user_id == user.id)
            .order_by(AiConversationMessage.created_at.desc())
            .limit(30)
        )
        .scalars()
        .all()
    )
    return ApiResponse(
        success=True,
        code="ASSISTANT_HISTORY",
        message=translator.translate("ai.assistant_ready", language=language),
        data=[
            {
                "id": str(m.id),
                "role": m.role,
                "content": m.content,
                "provider": m.provider,
                "sources": m.sources_json,
                "created_at": m.created_at.isoformat(),
            }
            for m in reversed(rows)
        ],
    )
