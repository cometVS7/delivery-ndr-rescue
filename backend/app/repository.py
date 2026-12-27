"""Short committed transactions. No network I/O runs inside these methods."""

import base64
import hashlib
import hmac
import json
import os
import re
from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

from cryptography.fernet import Fernet
from sqlalchemy import exists, func, select, update
from sqlalchemy.dialects.postgresql import insert

from .schema import (
    actions,
    audit,
    conversations,
    episodes,
    messages,
    suppressions,
    tenants,
)


def ist_date(instant: datetime):
    if instant.utcoffset() is None:
        raise ValueError("Expected timezone-aware instant")
    return instant.astimezone(ZoneInfo("Asia/Kolkata")).date()


class Store:
    def __init__(self, sessions, tenant_id):
        self.sessions = sessions
        self.tenant = tenant_id
        self.cipher = Fernet(os.environ["NDR_ENCRYPTION_KEY"])
        self.phone_key = base64.urlsafe_b64decode(os.environ["NDR_SUPPRESSION_KEY"])
        if len(self.phone_key) < 32:
            raise ValueError("Suppression key requires at least 32 bytes")

    def phone_ref(self, phone):
        digits = re.sub(r"[\s()+-]", "", phone)
        if re.fullmatch("[0-9]{10}", digits):
            digits = "91" + digits
        if not re.fullmatch("[1-9][0-9]{7,14}", digits):
            raise ValueError("Invalid international phone number")
        return hmac.new(
            self.phone_key, f"{self.tenant}:{digits}".encode(), hashlib.sha256
        ).hexdigest()

    def seal(self, value):
        return self.cipher.encrypt(json.dumps(value, ensure_ascii=False).encode())

    def open(self, value):
        return json.loads(self.cipher.decrypt(value))

    def scope(self, table):
        return table.c.tenant_id == self.tenant

    async def create_tenant(self, credential):
        async with self.sessions.begin() as s:
            await s.execute(
                insert(tenants).values(
                    tenant_id=self.tenant, credential=self.seal(credential)
                )
            )

    async def credential(self):
        async with self.sessions() as s:
            encrypted = (
                await s.execute(select(tenants.c.credential).where(self.scope(tenants)))
            ).scalar_one()
            return self.open(encrypted)

    async def upsert_episode(self, ndr_id, awb, phone):
        async with self.sessions.begin() as s:
            await s.execute(
                insert(episodes)
                .values(
                    tenant_id=self.tenant,
                    ndr_id=ndr_id,
                    awb=awb,
                    phone_ref=self.phone_ref(phone),
                )
                .on_conflict_do_nothing()
            )
            row = (
                await s.execute(
                    select(episodes).where(
                        self.scope(episodes), episodes.c.ndr_id == ndr_id
                    )
                )
            ).one()
            if (row.awb, row.phone_ref) != (awb, self.phone_ref(phone)):
                raise ValueError("Conflicting NDR identity")
            return row

    async def set_episode_metadata(
        self,
        ndr_id,
        *,
        reason_code=None,
        brand=None,
        city=None,
        attempt_no=None,
        cod_amount=None,
        language=None,
    ):
        values = {"updated_at": func.now()}
        if reason_code is not None:
            values["reason_code"] = str(reason_code)
        if brand is not None:
            values["brand"] = str(brand)
        if city is not None:
            values["city"] = str(city)
        if attempt_no is not None:
            values["attempt_no"] = int(attempt_no)
        if cod_amount is not None:
            values["cod_amount"] = int(cod_amount)
        if language is not None:
            values["language"] = str(language)
        async with self.sessions.begin() as s:
            await s.execute(
                update(episodes)
                .where(self.scope(episodes), episodes.c.ndr_id == ndr_id)
                .values(**values)
            )

    async def episode(self, ndr_id):
        async with self.sessions() as s:
            return (
                await s.execute(
                    select(episodes).where(
                        self.scope(episodes), episodes.c.ndr_id == ndr_id
                    )
                )
            ).one_or_none()

    async def create_conversation(self, ndr_id):
        async with self.sessions.begin() as s:
            await s.execute(
                insert(conversations)
                .values(tenant_id=self.tenant, conversation_id=uuid4(), ndr_id=ndr_id)
                .on_conflict_do_nothing()
            )
            return await s.scalar(
                select(conversations.c.conversation_id).where(
                    self.scope(conversations), conversations.c.ndr_id == ndr_id
                )
            )

    async def conversation(self, cid):
        async with self.sessions() as s:
            return (
                await s.execute(
                    select(conversations).where(
                        self.scope(conversations),
                        conversations.c.conversation_id == cid,
                    )
                )
            ).one_or_none()

    async def message(self, cid, role, text):
        if role not in {"customer", "assistant", "operator"}:
            raise ValueError("Invalid message role")
        async with self.sessions.begin() as s:
            await s.execute(
                insert(messages).values(
                    tenant_id=self.tenant,
                    message_id=uuid4(),
                    conversation_id=cid,
                    role=role,
                    body=self.seal(text),
                )
            )

    async def transition(self, cid, version, state, slots=None, remind=False):
        if state not in {
            "waiting",
            "pending",
            "escalated",
            "resolved",
            "closed",
            "suppressed",
        }:
            raise ValueError("Invalid transition target")
        stmt = update(conversations).where(
            self.scope(conversations),
            conversations.c.conversation_id == cid,
            conversations.c.version == version,
            conversations.c.owner.is_(None),
        )
        changes = dict(state=state, version=version + 1)
        if slots is not None:
            changes["slots"] = self.seal(slots)
        if remind:
            stmt = stmt.where(conversations.c.reminder_count == 0)
            changes.update(reminder_count=1, reminded_at=func.now())
        async with self.sessions.begin() as s:
            return (await s.execute(stmt.values(**changes))).rowcount == 1

    async def ownership(self, cid, version, operator, claim):
        stmt = update(conversations).where(
            self.scope(conversations),
            conversations.c.conversation_id == cid,
            conversations.c.version == version,
        )
        stmt = stmt.where(
            conversations.c.owner.is_(None)
            if claim
            else conversations.c.owner == operator
        )
        async with self.sessions.begin() as s:
            prior = (
                await s.execute(
                    select(conversations.c.state, conversations.c.slots)
                    .where(
                        self.scope(conversations),
                        conversations.c.conversation_id == cid,
                        conversations.c.version == version,
                    )
                    .with_for_update()
                )
            ).first()
            if not prior:
                return False
            slots = self.open(prior.slots) if prior.slots else {}
            if claim:
                slots["before_takeover"] = prior.state
                state = "claimed"
            else:
                state = slots.pop("before_takeover", "waiting")
                if state in {"open", "escalated"} and not slots.get("pending_review"):
                    state = "waiting"
            result = await s.execute(
                stmt.values(
                    owner=operator if claim else None,
                    state=state,
                    slots=self.seal(slots) if slots else None,
                    version=version + 1,
                )
            )
            if not result.rowcount:
                return False
            await s.execute(
                insert(audit).values(
                    tenant_id=self.tenant,
                    event_id=uuid4(),
                    conversation_id=cid,
                    operator_id=operator,
                    operation="claim" if claim else "release",
                )
            )
            return True

    async def propose(self, ndr_id, kind, revision, payload):
        if kind not in {"reattempt", "address", "payment-mode", "rto", "opt-out"}:
            raise ValueError("Invalid action")
        async with self.sessions.begin() as s:
            await s.execute(
                insert(actions)
                .values(
                    tenant_id=self.tenant,
                    action_key=uuid4(),
                    ndr_id=ndr_id,
                    kind=kind,
                    revision=revision,
                    payload=self.seal(payload),
                )
                .on_conflict_do_nothing()
            )
            row = (
                await s.execute(
                    select(actions.c.action_key, actions.c.payload).where(
                        self.scope(actions),
                        actions.c.ndr_id == ndr_id,
                        actions.c.kind == kind,
                        actions.c.revision == revision,
                    )
                )
            ).one()
            if self.open(row.payload) != payload:
                raise ValueError("Immutable proposal differs")
            return row.action_key

    async def authorize(self, key):
        async with self.sessions.begin() as s:
            return (
                await s.execute(
                    update(actions)
                    .where(
                        self.scope(actions),
                        actions.c.action_key == key,
                        actions.c.status == "proposed",
                    )
                    .values(status="authorized", updated_at=func.now())
                )
            ).rowcount == 1

    async def claim(self, key):
        token = uuid4()
        human_owned = exists().where(
            self.scope(conversations),
            conversations.c.ndr_id == actions.c.ndr_id,
            conversations.c.owner.is_not(None),
        )
        suppressed = exists(
            select(1)
            .select_from(
                episodes.join(
                    suppressions,
                    (episodes.c.tenant_id == suppressions.c.tenant_id)
                    & (episodes.c.phone_ref == suppressions.c.phone_ref),
                )
            )
            .where(self.scope(episodes), episodes.c.ndr_id == actions.c.ndr_id)
        )
        async with self.sessions.begin() as s:
            row = (
                await s.execute(
                    update(actions)
                    .where(
                        self.scope(actions),
                        actions.c.action_key == key,
                        actions.c.status == "authorized",
                        (actions.c.kind == "opt-out") | (~suppressed & ~human_owned),
                    )
                    .values(
                        status="dispatching", claim_token=token, updated_at=func.now()
                    )
                    .returning(actions.c.payload)
                )
            ).scalar_one_or_none()
        return (token, self.open(row)) if row else None

    async def finish(self, key, token, status):
        if status not in {"confirmed", "uncertain", "failed"}:
            raise ValueError("Invalid execution result")
        async with self.sessions.begin() as s:
            return (
                await s.execute(
                    update(actions)
                    .where(
                        self.scope(actions),
                        actions.c.action_key == key,
                        actions.c.claim_token == token,
                        actions.c.status.in_(["dispatching", "uncertain"]),
                    )
                    .values(status=status, updated_at=func.now())
                )
            ).rowcount == 1

    async def suppress(self, phone):
        async with self.sessions.begin() as s:
            await s.execute(
                insert(suppressions)
                .values(tenant_id=self.tenant, phone_ref=self.phone_ref(phone))
                .on_conflict_do_nothing()
            )

    async def suppressed(self, phone):
        async with self.sessions() as s:
            return bool(
                await s.scalar(
                    select(
                        exists().where(
                            self.scope(suppressions),
                            suppressions.c.phone_ref == self.phone_ref(phone),
                        )
                    )
                )
            )

    async def reconciliation(self, stale_before):
        """Fence abandoned dispatches before reading them back from the TMS."""
        if stale_before.utcoffset() is None:
            raise ValueError("Expected timezone-aware cutoff")
        async with self.sessions.begin() as s:
            await s.execute(
                update(actions)
                .where(
                    self.scope(actions),
                    actions.c.status == "dispatching",
                    actions.c.updated_at < stale_before,
                )
                .values(
                    status="uncertain",
                    claim_token=func.gen_random_uuid(),
                    updated_at=func.now(),
                )
            )
            return (
                await s.execute(
                    select(
                        actions.c.action_key,
                        actions.c.ndr_id,
                        actions.c.kind,
                        actions.c.claim_token,
                    ).where(self.scope(actions), actions.c.status == "uncertain")
                )
            ).all()

    async def history(self, cid):
        async with self.sessions() as s:
            rows = (
                await s.execute(
                    select(messages.c.role, messages.c.body)
                    .where(self.scope(messages), messages.c.conversation_id == cid)
                    .order_by(messages.c.created_at, messages.c.message_id)
                )
            ).all()
        return [(role, self.open(body)) for role, body in rows]
