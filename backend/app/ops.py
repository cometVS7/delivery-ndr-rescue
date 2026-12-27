"""Authenticated operations console API, tenant onboarding, and metrics."""

import base64
import hashlib
import hmac
import os
import secrets
import statistics
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import and_, desc, func, select, update
from sqlalchemy.dialects.postgresql import insert

from .replies import reply
from .repository import Store
from .schema import (
    actions,
    audit,
    chat_links,
    conversations,
    episodes,
    messages,
    ops_operators,
    ops_sessions,
    suppressions,
    tenants,
)

SESSION_COOKIE = "ndr_ops_session"
SESSION_TTL_HOURS = 12
PBKDF2_ITERATIONS = 200_000
RTO_COST_MIDPOINT_INR = 175  # Midpoint of INR 150-200 two-way freight from client brief


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS
    )
    return (
        f"pbkdf2_sha256${PBKDF2_ITERATIONS}$"
        f"{base64.urlsafe_b64encode(salt).decode()}$"
        f"{base64.urlsafe_b64encode(digest).decode()}"
    )


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iter_s, salt_b64, hash_b64 = stored.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_s)
        salt = base64.urlsafe_b64decode(salt_b64.encode())
        expected = base64.urlsafe_b64decode(hash_b64.encode())
    except Exception:
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(actual, expected)


def token_digest(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def mask_text(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = value.strip()
    if len(cleaned) <= 4:
        return "***"
    return f"{cleaned[:2]}***{cleaned[-2:]}"


def mask_slots(raw_slots: dict | None) -> dict:
    if not raw_slots:
        return {}
    address = raw_slots.get("address")
    masked_address = None
    if isinstance(address, dict):
        masked_address = {
            "city": address.get("city"),
            "pincode": address.get("pincode"),
            "line1_masked": mask_text(address.get("line1")),
            "landmark_masked": mask_text(address.get("landmark")),
        }
    return {
        "flow": raw_slots.get("flow"),
        "lang": raw_slots.get("lang"),
        "expected": raw_slots.get("expected"),
        "date": raw_slots.get("date"),
        "slot": raw_slots.get("slot"),
        "address": masked_address,
        "last_activity": raw_slots.get("last"),
        "pending_review": bool(raw_slots.get("pending_review")),
        "opt_out_review": bool(raw_slots.get("opt_out_review")),
    }


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class LoginInput(StrictModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)
    tenant_id: UUID | None = None


class OwnershipInput(StrictModel):
    version: int = Field(ge=0)


class OperatorMessageInput(StrictModel):
    text: str = Field(min_length=1, max_length=4000)


class OnboardTenantInput(StrictModel):
    tms_api_key: SecretStr = Field(min_length=1, max_length=2048)
    username: str = Field(min_length=2, max_length=64)
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=256)
    role: str = Field(default="operator", pattern="^(operator|admin)$")


class OperatorContext(BaseModel):
    operator_id: UUID
    tenant_id: UUID
    username: str
    display_name: str
    role: str


async def get_operator(request: Request) -> OperatorContext:
    raw = request.cookies.get(SESSION_COOKIE)
    if not raw:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            raw = auth[7:].strip()
    if not raw:
        raise HTTPException(401)
    digest = token_digest(raw)
    now = datetime.now(UTC)
    async with request.app.state.db.sessions() as s:
        row = (
            await s.execute(
                select(
                    ops_operators.c.operator_id,
                    ops_operators.c.tenant_id,
                    ops_operators.c.username,
                    ops_operators.c.display_name,
                    ops_operators.c.role,
                )
                .select_from(
                    ops_sessions.join(
                        ops_operators,
                        ops_sessions.c.operator_id == ops_operators.c.operator_id,
                    )
                )
                .where(
                    ops_sessions.c.token_hash == digest,
                    ops_sessions.c.revoked_at.is_(None),
                    ops_sessions.c.expires_at > now,
                    ops_operators.c.active.is_(True),
                )
            )
        ).first()
    if not row:
        raise HTTPException(401)
    return OperatorContext(
        operator_id=row.operator_id,
        tenant_id=row.tenant_id,
        username=row.username,
        display_name=row.display_name,
        role=row.role,
    )


async def ensure_bootstrap_operator(db, settings) -> None:
    """Create a configured bootstrap tenant/operator once if provided via env."""
    if (
        not settings.ops_bootstrap_user
        or not settings.ops_bootstrap_password
        or not settings.ops_bootstrap_tms_key
    ):
        return
    if not os.environ.get("NDR_ENCRYPTION_KEY") or not os.environ.get(
        "NDR_SUPPRESSION_KEY"
    ):
        return
    tms_key = settings.ops_bootstrap_tms_key.get_secret_value()
    tenant_id = UUID(bytes=hashlib.sha256(tms_key.encode()).digest()[:16])
    store = Store(db.sessions, tenant_id)
    async with db.sessions.begin() as s:
        await s.execute(
            insert(tenants)
            .values(tenant_id=tenant_id, credential=store.seal(tms_key))
            .on_conflict_do_nothing()
        )
        await s.execute(
            insert(ops_operators)
            .values(
                operator_id=uuid4(),
                tenant_id=tenant_id,
                username=settings.ops_bootstrap_user,
                display_name="Lead NDR Operator",
                role="admin",
                password_hash=hash_password(
                    settings.ops_bootstrap_password.get_secret_value()
                ),
                active=True,
            )
            .on_conflict_do_nothing()
        )


router = APIRouter(prefix="/ops", tags=["operations"])


@router.post("/auth/login")
async def login(body: LoginInput, request: Request, response: Response):
    async with request.app.state.db.sessions() as s:
        stmt = select(ops_operators).where(
            ops_operators.c.username == body.username,
            ops_operators.c.active.is_(True),
        )
        if body.tenant_id:
            stmt = stmt.where(ops_operators.c.tenant_id == body.tenant_id)
        rows = (await s.execute(stmt)).all()
    if len(rows) != 1 or not verify_password(body.password, rows[0].password_hash):
        raise HTTPException(401)
    op_row = rows[0]
    raw_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(UTC) + timedelta(hours=SESSION_TTL_HOURS)
    async with request.app.state.db.sessions.begin() as s:
        await s.execute(
            insert(ops_sessions).values(
                session_id=uuid4(),
                token_hash=token_digest(raw_token),
                operator_id=op_row.operator_id,
                tenant_id=op_row.tenant_id,
                expires_at=expires_at,
            )
        )
    response.set_cookie(
        key=SESSION_COOKIE,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=(
            request.app.state.settings.session_cookie_secure
            or request.url.scheme == "https"
        ),
        max_age=SESSION_TTL_HOURS * 3600,
        path="/",
    )
    return {
        "operator": {
            "operator_id": str(op_row.operator_id),
            "tenant_id": str(op_row.tenant_id),
            "username": op_row.username,
            "display_name": op_row.display_name,
            "role": op_row.role,
        }
    }


@router.post("/auth/logout")
async def logout(request: Request, response: Response):
    raw = request.cookies.get(SESSION_COOKIE)
    if raw:
        async with request.app.state.db.sessions.begin() as s:
            await s.execute(
                update(ops_sessions)
                .where(ops_sessions.c.token_hash == token_digest(raw))
                .values(revoked_at=func.now())
            )
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"status": "logged_out"}


@router.get("/auth/me")
async def me(op: OperatorContext = Depends(get_operator)):
    return {"operator": op.model_dump(mode="json")}


@router.post("/tenants/onboard")
async def onboard_tenant(body: OnboardTenantInput, request: Request):
    if not request.app.state.settings.ops_onboarding_enabled:
        raise HTTPException(404)
    secret = os.environ.get("OPS_ONBOARD_SECRET")
    provided = request.headers.get("X-Onboard-Secret", "")
    authorized = bool(secret and hmac.compare_digest(provided, secret))
    if not authorized:
        op = await get_operator(request)
        if op.role != "admin":
            raise HTTPException(403)
    tms_key = body.tms_api_key.get_secret_value()
    tenant_id = UUID(bytes=hashlib.sha256(tms_key.encode()).digest()[:16])
    store = Store(request.app.state.db.sessions, tenant_id)
    operator_id = uuid4()
    async with request.app.state.db.sessions.begin() as s:
        await s.execute(
            insert(tenants)
            .values(tenant_id=tenant_id, credential=store.seal(tms_key))
            .on_conflict_do_nothing()
        )
        await s.execute(
            insert(ops_operators)
            .values(
                operator_id=operator_id,
                tenant_id=tenant_id,
                username=body.username,
                display_name=body.display_name,
                role=body.role,
                password_hash=hash_password(body.password),
                active=True,
            )
            .on_conflict_do_nothing()
        )
    return {"tenant_id": str(tenant_id), "username": body.username}


@router.get("/conversations")
async def list_conversations(
    request: Request,
    status: str | None = Query(default=None),
    reason: str | None = Query(default=None),
    language: str | None = Query(default=None),
    awb: str | None = Query(default=None, max_length=128),
    owner: str | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    op: OperatorContext = Depends(get_operator),
):
    last_msg_sq = (
        select(
            messages.c.conversation_id,
            func.max(messages.c.created_at).label("last_msg_at"),
        )
        .where(messages.c.tenant_id == op.tenant_id)
        .group_by(messages.c.conversation_id)
        .subquery()
    )
    latest_action_sq = (
        select(
            actions.c.ndr_id,
            actions.c.kind,
            actions.c.status,
            func.row_number()
            .over(
                partition_by=actions.c.ndr_id,
                order_by=(desc(actions.c.updated_at), desc(actions.c.revision)),
            )
            .label("rn"),
        )
        .where(actions.c.tenant_id == op.tenant_id)
        .subquery()
    )

    filters = [conversations.c.tenant_id == op.tenant_id]
    if status:
        filters.append(conversations.c.state == status)
    if reason:
        filters.append(episodes.c.reason_code == reason)
    if language:
        filters.append(episodes.c.language == language)
    if awb:
        filters.append(episodes.c.awb.ilike(f"%{awb.strip()}%"))
    if owner == "me":
        filters.append(conversations.c.owner == op.username)
    elif owner == "unassigned":
        filters.append(conversations.c.owner.is_(None))
    elif owner:
        filters.append(conversations.c.owner == owner)

    base_join = (
        conversations.join(
            episodes,
            and_(
                conversations.c.tenant_id == episodes.c.tenant_id,
                conversations.c.ndr_id == episodes.c.ndr_id,
            ),
        )
        .outerjoin(
            last_msg_sq,
            conversations.c.conversation_id == last_msg_sq.c.conversation_id,
        )
        .outerjoin(
            latest_action_sq,
            and_(
                episodes.c.ndr_id == latest_action_sq.c.ndr_id,
                latest_action_sq.c.rn == 1,
            ),
        )
    )

    activity_expr = func.coalesce(
        last_msg_sq.c.last_msg_at, episodes.c.updated_at, conversations.c.created_at
    )

    async with request.app.state.db.sessions() as s:
        total = await s.scalar(
            select(func.count()).select_from(base_join).where(*filters)
        )
        rows = (
            await s.execute(
                select(
                    conversations.c.conversation_id,
                    conversations.c.ndr_id,
                    episodes.c.awb,
                    episodes.c.reason_code,
                    episodes.c.brand,
                    episodes.c.city,
                    episodes.c.language,
                    episodes.c.attempt_no,
                    episodes.c.cod_amount,
                    conversations.c.state,
                    conversations.c.owner,
                    conversations.c.version,
                    conversations.c.reminder_count,
                    conversations.c.created_at,
                    activity_expr.label("latest_activity_at"),
                    latest_action_sq.c.kind.label("action_kind"),
                    latest_action_sq.c.status.label("action_status"),
                )
                .select_from(base_join)
                .where(*filters)
                .order_by(desc(activity_expr), conversations.c.conversation_id)
                .offset(offset)
                .limit(limit)
            )
        ).all()

    return {
        "total": int(total or 0),
        "offset": offset,
        "limit": limit,
        "items": [
            {
                "conversation_id": str(r.conversation_id),
                "ndr_id": r.ndr_id,
                "awb": r.awb,
                "reason_code": r.reason_code,
                "brand": r.brand,
                "city": r.city,
                "language": r.language or "en",
                "attempt_no": r.attempt_no,
                "cod_amount": r.cod_amount,
                "state": r.state,
                "owner": r.owner,
                "version": r.version,
                "reminder_count": r.reminder_count,
                "action_kind": r.action_kind,
                "action_status": r.action_status,
                "created_at": r.created_at.isoformat(),
                "latest_activity_at": r.latest_activity_at.isoformat(),
            }
            for r in rows
        ],
    }


@router.get("/conversations/{conversation_id}")
async def get_conversation_detail(
    conversation_id: UUID,
    request: Request,
    op: OperatorContext = Depends(get_operator),
):
    store = Store(request.app.state.db.sessions, op.tenant_id)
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
                    conversations.c.tenant_id == op.tenant_id,
                    conversations.c.conversation_id == conversation_id,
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
                    messages.c.tenant_id == op.tenant_id,
                    messages.c.conversation_id == conversation_id,
                )
                .order_by(messages.c.created_at, messages.c.message_id)
            )
        ).all()

        action_rows = (
            await s.execute(
                select(
                    actions.c.action_key,
                    actions.c.kind,
                    actions.c.revision,
                    actions.c.status,
                    actions.c.payload,
                    actions.c.created_at,
                    actions.c.updated_at,
                )
                .where(
                    actions.c.tenant_id == op.tenant_id,
                    actions.c.ndr_id == row.ndr_id,
                )
                .order_by(actions.c.created_at, actions.c.revision)
            )
        ).all()

        audit_rows = (
            await s.execute(
                select(
                    audit.c.event_id,
                    audit.c.operator_id,
                    audit.c.operation,
                    audit.c.created_at,
                )
                .where(
                    audit.c.tenant_id == op.tenant_id,
                    audit.c.conversation_id == conversation_id,
                )
                .order_by(audit.c.created_at)
            )
        ).all()

        suppressed = bool(
            await s.scalar(
                select(suppressions.c.phone_ref).where(
                    suppressions.c.tenant_id == op.tenant_id,
                    suppressions.c.phone_ref == row.phone_ref,
                )
            )
        )

    decrypted_slots = store.open(row.slots) if row.slots else {}
    masked_actions = []
    for a in action_rows:
        payload = store.open(a.payload) if a.payload else {}
        masked_payload = {}
        if a.kind == "reattempt":
            masked_payload = {"date": payload.get("date"), "slot": payload.get("slot")}
        elif a.kind == "address":
            masked_payload = {
                "city": payload.get("city"),
                "pincode": payload.get("pincode"),
                "line1_masked": mask_text(payload.get("line1")),
                "landmark_masked": mask_text(payload.get("landmark")),
            }
        elif a.kind == "rto":
            masked_payload = {"reason": payload.get("reason")}
        masked_actions.append(
            {
                "action_key": str(a.action_key),
                "kind": a.kind,
                "revision": a.revision,
                "status": a.status,
                "details": masked_payload,
                "created_at": a.created_at.isoformat(),
                "updated_at": a.updated_at.isoformat(),
            }
        )

    return {
        "episode": {
            "ndr_id": row.ndr_id,
            "awb": row.awb,
            "reason_code": row.reason_code,
            "brand": row.brand,
            "city": row.city,
            "attempt_no": row.attempt_no,
            "cod_amount": row.cod_amount,
            "language": row.language or decrypted_slots.get("lang") or "en",
            "suppressed": suppressed,
            "created_at": row.created_at.isoformat(),
        },
        "conversation": {
            "conversation_id": str(row.conversation_id),
            "state": row.state,
            "owner": row.owner,
            "version": row.version,
            "reminder_count": row.reminder_count,
            "reminded_at": row.reminded_at.isoformat() if row.reminded_at else None,
            "created_at": row.created_at.isoformat(),
        },
        "collected_details": mask_slots(decrypted_slots),
        "messages": [
            {
                "message_id": str(m.message_id),
                "role": m.role,
                "text": store.open(m.body),
                "created_at": m.created_at.isoformat(),
            }
            for m in msg_rows
        ],
        "actions": masked_actions,
        "audit": [
            {
                "event_id": str(ev.event_id),
                "operator_id": ev.operator_id,
                "operation": ev.operation,
                "created_at": ev.created_at.isoformat(),
            }
            for ev in audit_rows
        ],
    }


@router.post("/conversations/{conversation_id}/claim")
async def claim_conversation(
    conversation_id: UUID,
    body: OwnershipInput,
    request: Request,
    op: OperatorContext = Depends(get_operator),
):
    store = Store(request.app.state.db.sessions, op.tenant_id)
    conv = await store.conversation(conversation_id)
    if not conv:
        raise HTTPException(404)
    ok = await store.ownership(conversation_id, body.version, op.username, claim=True)
    if not ok:
        raise HTTPException(409)
    updated = await store.conversation(conversation_id)
    return {
        "conversation_id": str(conversation_id),
        "state": updated.state,
        "owner": updated.owner,
        "version": updated.version,
    }


@router.post("/conversations/{conversation_id}/release")
async def release_conversation(
    conversation_id: UUID,
    body: OwnershipInput,
    request: Request,
    op: OperatorContext = Depends(get_operator),
):
    store = Store(request.app.state.db.sessions, op.tenant_id)
    conv = await store.conversation(conversation_id)
    if not conv:
        raise HTTPException(404)
    ok = await store.ownership(conversation_id, body.version, op.username, claim=False)
    if not ok:
        raise HTTPException(409)
    updated = await store.conversation(conversation_id)
    return {
        "conversation_id": str(conversation_id),
        "state": updated.state,
        "owner": updated.owner,
        "version": updated.version,
    }


@router.post("/conversations/{conversation_id}/messages")
async def post_operator_message(
    conversation_id: UUID,
    body: OperatorMessageInput,
    request: Request,
    op: OperatorContext = Depends(get_operator),
):
    store = Store(request.app.state.db.sessions, op.tenant_id)
    conv = await store.conversation(conversation_id)
    if not conv:
        raise HTTPException(404)
    if conv.owner != op.username or conv.state != "claimed":
        raise HTTPException(409)
    ep = await store.episode(conv.ndr_id)
    async with request.app.state.db.sessions() as s:
        is_suppressed = bool(
            await s.scalar(
                select(suppressions.c.phone_ref).where(
                    suppressions.c.tenant_id == op.tenant_id,
                    suppressions.c.phone_ref == ep.phone_ref,
                )
            )
        )
    if is_suppressed:
        raise HTTPException(409)
    await store.message(conversation_id, "operator", body.text.strip())
    return {"status": "sent", "role": "operator", "text": body.text.strip()}


@router.post("/conversations/{conversation_id}/chat-link")
async def create_or_get_chat_link(
    conversation_id: UUID,
    request: Request,
    op: OperatorContext = Depends(get_operator),
):
    store = Store(request.app.state.db.sessions, op.tenant_id)
    conv = await store.conversation(conversation_id)
    if not conv:
        raise HTTPException(404)
    async with request.app.state.db.sessions.begin() as s:
        existing = await s.scalar(
            select(chat_links.c.token_encrypted).where(
                chat_links.c.tenant_id == op.tenant_id,
                chat_links.c.conversation_id == conversation_id,
            )
        )
        if existing:
            raw_token = store.open(existing)
        else:
            raw_token = secrets.token_urlsafe(32)
            await s.execute(
                insert(chat_links).values(
                    tenant_id=op.tenant_id,
                    conversation_id=conversation_id,
                    token_hash=token_digest(raw_token),
                    token_encrypted=store.seal(raw_token),
                )
            )
    return {"chat_path": f"/chat/{raw_token}"}


@router.get("/metrics")
async def get_metrics(
    request: Request,
    op: OperatorContext = Depends(get_operator),
):
    async with request.app.state.db.sessions() as s:
        state_rows = (
            await s.execute(
                select(conversations.c.state, func.count())
                .where(conversations.c.tenant_id == op.tenant_id)
                .group_by(conversations.c.state)
            )
        ).all()
        reason_rows = (
            await s.execute(
                select(episodes.c.reason_code, func.count())
                .where(episodes.c.tenant_id == op.tenant_id)
                .group_by(episodes.c.reason_code)
            )
        ).all()
        lang_rows = (
            await s.execute(
                select(episodes.c.language, func.count())
                .where(episodes.c.tenant_id == op.tenant_id)
                .group_by(episodes.c.language)
            )
        ).all()
        action_rows = (
            await s.execute(
                select(actions.c.kind, actions.c.status, func.count())
                .where(actions.c.tenant_id == op.tenant_id)
                .group_by(actions.c.kind, actions.c.status)
            )
        ).all()

        contacted_cases = await s.scalar(
            select(func.count(func.distinct(messages.c.conversation_id))).where(
                messages.c.tenant_id == op.tenant_id,
                messages.c.role.in_(["assistant", "operator"]),
            )
        )
        total_episodes = await s.scalar(
            select(func.count()).where(episodes.c.tenant_id == op.tenant_id)
        )
        resolved_durations = (
            await s.execute(
                select(
                    episodes.c.created_at.label("start_at"),
                    func.max(actions.c.updated_at).label("end_at"),
                )
                .select_from(
                    episodes.join(
                        actions,
                        and_(
                            episodes.c.tenant_id == actions.c.tenant_id,
                            episodes.c.ndr_id == actions.c.ndr_id,
                        ),
                    )
                )
                .where(
                    episodes.c.tenant_id == op.tenant_id,
                    actions.c.status == "confirmed",
                    actions.c.kind != "opt-out",
                )
                .group_by(episodes.c.ndr_id, episodes.c.created_at)
            )
        ).all()

    state_counts = {str(st): int(cnt) for st, cnt in state_rows}
    total = int(total_episodes or 0)
    resolved = state_counts.get("resolved", 0)
    escalated = state_counts.get("escalated", 0)
    pending_state = state_counts.get("pending", 0)
    claimed = state_counts.get("claimed", 0)
    suppressed = state_counts.get("suppressed", 0)
    closed = state_counts.get("closed", 0)
    open_cases = (
        state_counts.get("waiting", 0)
        + state_counts.get("collecting", 0)
        + state_counts.get("authorization", 0)
        + pending_state
        + escalated
        + claimed
    )

    reattempts_requested = 0
    pending_actions = 0
    confirmed_tms_writes = 0
    action_kind_counts: dict[str, int] = {}
    for kind, status, cnt in action_rows:
        cnt_i = int(cnt)
        action_kind_counts[kind] = action_kind_counts.get(kind, 0) + cnt_i
        if kind == "reattempt" and status in {
            "authorized",
            "dispatching",
            "uncertain",
            "confirmed",
        }:
            reattempts_requested += cnt_i
        if status in {"authorized", "dispatching", "uncertain"}:
            pending_actions += cnt_i
        if status == "confirmed":
            confirmed_tms_writes += cnt_i

    pending_write_back = max(pending_state, pending_actions)
    durations_sec = [
        max(0.0, (r.end_at - r.start_at).total_seconds())
        for r in resolved_durations
        if r.end_at and r.start_at
    ]
    median_sec = round(statistics.median(durations_sec), 1) if durations_sec else None
    avg_sec = (
        round(sum(durations_sec) / len(durations_sec), 1) if durations_sec else None
    )
    rescue_pct = round((resolved / total) * 100, 1) if total > 0 else 0.0
    estimated_avoidance_inr = resolved * RTO_COST_MIDPOINT_INR

    return {
        "summary": {
            "total_episodes": total,
            "open_cases": open_cases,
            "contacted_cases": int(contacted_cases or 0),
            "resolved_cases": resolved,
            "reattempts_requested": reattempts_requested,
            "confirmed_tms_writes": confirmed_tms_writes,
            "escalated_cases": escalated,
            "claimed_cases": claimed,
            "suppressed_cases": suppressed,
            "closed_cases": closed,
            "pending_write_back": pending_write_back,
            "rescue_percentage": rescue_pct,
            "median_resolution_seconds": median_sec,
            "avg_resolution_seconds": avg_sec,
            "estimated_rto_avoidance_inr": estimated_avoidance_inr,
            "realized_rto_savings_inr": None,
        },
        "definitions": {
            "rescue_percentage": (
                "TMS-confirmed conversation resolutions divided by total NDR episodes. "
                "Does not represent confirmed field delivery."
            ),
            "reattempts_requested": (
                "Reattempt actions authorized, dispatching, uncertain, or confirmed in TMS. "
                "Distinct from confirmed delivery."
            ),
            "estimated_rto_avoidance_inr": (
                f"Estimated at INR {RTO_COST_MIDPOINT_INR}/case (midpoint of INR 150-200 two-way freight) "
                "for TMS-confirmed resolutions. Realized savings require field delivery confirmation."
            ),
        },
        "distributions": {
            "by_state": state_counts,
            "by_action_kind": action_kind_counts,
            "by_language": {
                str(lang or "unknown"): int(cnt) for lang, cnt in lang_rows
            },
            "by_reason": {str(rsn or "unknown"): int(cnt) for rsn, cnt in reason_rows},
        },
    }


@router.post("/demo/seed")
async def seed_synthetic_demo(
    request: Request,
    op: OperatorContext = Depends(get_operator),
):
    """Seed clearly labelled synthetic demo NDR episodes for the current tenant."""
    store = Store(request.app.state.db.sessions, op.tenant_id)
    now = datetime.now(UTC)
    samples = [
        {
            "ndr_id": "DEMO-NDR-101",
            "awb": "DEMO-AWB-1001",
            "phone": "+919000000101",
            "reason_code": "CUSTOMER_NOT_REACHABLE",
            "brand": "DemoStyle Co",
            "city": "Bengaluru",
            "attempt_no": 1,
            "cod_amount": 799,
            "language": "en",
            "state": "waiting",
            "flow": "reattempt",
            "turns": [("assistant", reply("unavailable", "en"))],
        },
        {
            "ndr_id": "DEMO-NDR-102",
            "awb": "DEMO-AWB-1002",
            "phone": "+919000000102",
            "reason_code": "ADDRESS_ISSUE",
            "brand": "DemoKart",
            "city": "Mumbai",
            "attempt_no": 1,
            "cod_amount": 1249,
            "language": "hinglish",
            "state": "escalated",
            "flow": "address",
            "turns": [
                ("assistant", reply("address", "hinglish")),
                ("assistant", reply("reminder", "hinglish")),
            ],
        },
        {
            "ndr_id": "DEMO-NDR-103",
            "awb": "DEMO-AWB-1003",
            "phone": "+919000000103",
            "reason_code": "FUTURE_DELIVERY_REQUESTED",
            "brand": "DemoWear",
            "city": "Chennai",
            "attempt_no": 1,
            "cod_amount": 549,
            "language": "ta",
            "state": "resolved",
            "flow": "reattempt",
            "turns": [
                ("assistant", reply("future", "ta")),
                ("customer", "நாளை மதியம் டெலிவரி செய்யவும்"),
                ("assistant", reply("booked", "ta")),
            ],
            "action": (
                "reattempt",
                "confirmed",
                {
                    "date": (now + timedelta(days=1)).date().isoformat(),
                    "slot": "afternoon",
                },
            ),
        },
        {
            "ndr_id": "DEMO-NDR-104",
            "awb": "DEMO-AWB-1004",
            "phone": "+919000000104",
            "reason_code": "COD_NOT_READY",
            "brand": "DemoHome",
            "city": "Lucknow",
            "attempt_no": 2,
            "cod_amount": 999,
            "language": "hi",
            "state": "pending",
            "flow": "prepaid",
            "turns": [
                ("assistant", reply("prepaid", "hi")),
                ("customer", "हाँ, ऑनलाइन लिंक भेज दीजिए"),
            ],
            "action": ("payment-mode", "uncertain", {"mode": "prepaid"}),
        },
        {
            "ndr_id": "DEMO-NDR-105",
            "awb": "DEMO-AWB-1005",
            "phone": "+919000000105",
            "reason_code": "CUSTOMER_REFUSED",
            "brand": "DemoStyle Co",
            "city": "Delhi",
            "attempt_no": 1,
            "cod_amount": 1499,
            "language": "en",
            "state": "suppressed",
            "flow": "rto",
            "turns": [
                ("assistant", reply("rto", "en")),
                ("customer", "STOP"),
                ("assistant", reply("stop", "en")),
            ],
            "action": ("opt-out", "confirmed", {}),
            "suppress": True,
        },
    ]

    seeded = 0
    for item in samples:
        ep = await store.upsert_episode(item["ndr_id"], item["awb"], item["phone"])
        await store.set_episode_metadata(
            ep.ndr_id,
            reason_code=item["reason_code"],
            brand=item["brand"],
            city=item["city"],
            attempt_no=item["attempt_no"],
            cod_amount=item["cod_amount"],
            language=item["language"],
        )
        cid = await store.create_conversation(ep.ndr_id)
        existing_msgs = await store.history(cid)
        if existing_msgs:
            continue
        seeded += 1
        slots = {
            "lang": item["language"],
            "flow": item["flow"],
            "prompted": item["flow"],
            "address": {"city": item["city"]},
            "last": now.isoformat(),
            "pending_review": item["state"] == "pending",
            "silence": item["state"] == "escalated",
        }
        async with request.app.state.db.sessions.begin() as s:
            await s.execute(
                update(conversations)
                .where(
                    conversations.c.tenant_id == op.tenant_id,
                    conversations.c.conversation_id == cid,
                )
                .values(
                    state=item["state"],
                    slots=store.seal(slots),
                    reminder_count=1 if item["state"] == "escalated" else 0,
                )
            )
        for role, text in item["turns"]:
            await store.message(cid, role, text)
        if "action" in item:
            kind, status, payload = item["action"]
            async with request.app.state.db.sessions.begin() as s:
                await s.execute(
                    insert(actions)
                    .values(
                        tenant_id=op.tenant_id,
                        action_key=uuid4(),
                        ndr_id=ep.ndr_id,
                        kind=kind,
                        revision=1,
                        payload=store.seal(payload),
                        status=status,
                    )
                    .on_conflict_do_nothing()
                )
        if item.get("suppress"):
            await store.suppress(item["phone"])

    return {"seeded": seeded, "total_demo_cases": len(samples)}
