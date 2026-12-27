"""Customer-facing WhatsApp-style web chat API backed by opaque access tokens."""

import asyncio
import hashlib

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, desc, select

from .engine import MissingConversation, Pending
from .repository import Store
from .schema import actions, chat_links, conversations, episodes, messages, suppressions
from .tms import Rejected, TmsError

router = APIRouter(prefix="/chat", tags=["customer-chat"])


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class ChatMessageInput(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    text: str = Field(min_length=1, max_length=4000)


async def _resolve_link(request: Request, token: str):
    if not token or len(token) < 16 or len(token) > 256:
        raise HTTPException(404)
    digest = _digest(token)
    async with request.app.state.db.sessions() as s:
        row = (
            await s.execute(
                select(chat_links.c.tenant_id, chat_links.c.conversation_id).where(
                    chat_links.c.token_hash == digest
                )
            )
        ).first()
    if not row:
        raise HTTPException(404)
    return row.tenant_id, row.conversation_id


@router.get("/{token}")
async def get_chat_session(token: str, request: Request):
    tenant_id, cid = await _resolve_link(request, token)
    store = Store(request.app.state.db.sessions, tenant_id)
    async with request.app.state.db.sessions() as s:
        row = (
            await s.execute(
                select(conversations, episodes)
                .select_from(
                    conversations.join(
                        episodes,
                        and_(
                            conversations.c.tenant_id == episodes.c.tenant_id,
                            conversations.c.ndr_id == episodes.c.ndr_id,
                        ),
                    )
                )
                .where(
                    conversations.c.tenant_id == tenant_id,
                    conversations.c.conversation_id == cid,
                )
            )
        ).first()
        if not row:
            raise HTTPException(404)
        msg_rows = (
            await s.execute(
                select(
                    messages.c.message_id,
                    messages.c.role,
                    messages.c.body,
                    messages.c.created_at,
                )
                .where(
                    messages.c.tenant_id == tenant_id,
                    messages.c.conversation_id == cid,
                )
                .order_by(messages.c.created_at, messages.c.message_id)
            )
        ).all()
        latest_action = (
            await s.execute(
                select(actions.c.kind, actions.c.status)
                .where(
                    actions.c.tenant_id == tenant_id,
                    actions.c.ndr_id == row.ndr_id,
                )
                .order_by(desc(actions.c.updated_at), desc(actions.c.revision))
                .limit(1)
            )
        ).first()
        is_suppressed = bool(
            await s.scalar(
                select(suppressions.c.phone_ref).where(
                    suppressions.c.tenant_id == tenant_id,
                    suppressions.c.phone_ref == row.phone_ref,
                )
            )
        )

    slots = store.open(row.slots) if row.slots else {}
    return {
        "awb": row.awb,
        "brand": row.brand,
        "reason_code": row.reason_code,
        "city": row.city,
        "state": row.state,
        "language": row.language or slots.get("lang") or "en",
        "human_active": bool(row.owner),
        "suppressed": is_suppressed or row.state == "suppressed",
        "pending_action": bool(
            row.state == "pending"
            or (
                latest_action
                and latest_action.status in {"authorized", "dispatching", "uncertain"}
            )
        ),
        "action": (
            {"kind": latest_action.kind, "status": latest_action.status}
            if latest_action
            else None
        ),
        "messages": [
            {
                "message_id": str(m.message_id),
                "role": m.role,
                "text": store.open(m.body),
                "created_at": m.created_at.isoformat(),
            }
            for m in msg_rows
        ],
    }


@router.post("/{token}/messages")
async def send_chat_message(token: str, body: ChatMessageInput, request: Request):
    tenant_id, cid = await _resolve_link(request, token)
    store = Store(request.app.state.db.sessions, tenant_id)
    pending = False
    error_notice = None
    answers: list[str] = []
    try:
        async with asyncio.timeout(15):
            answers = await request.app.state.engine.turn(cid, body.text)
    except MissingConversation:
        raise HTTPException(404) from None
    except Pending:
        pending = True
    except (Rejected, TmsError, TimeoutError):
        error_notice = (
            "We could not confirm that update with the courier right now. "
            "Our operations team has been notified to assist."
        )

    conv = await store.conversation(cid)
    return {
        "messages": [{"text": x} for x in answers],
        "state": conv.state if conv else "unknown",
        "pending": pending or (conv.state == "pending" if conv else False),
        "human_active": bool(conv and conv.owner),
        "suppressed": bool(conv and conv.state == "suppressed"),
        "error_notice": error_notice,
    }
