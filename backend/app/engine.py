"""Single-worker conversation service. Chat content and action payloads remain local."""

import asyncio
import hashlib
import re
from contextlib import suppress
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

from pydantic import SecretStr
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

from .intent import LocalExtractor, language, normalized, stop
from .policy import REASONS, available_slot, decide
from .replies import reply
from .repository import Store
from .schema import actions, conversations, messages, suppressions, tenants
from .tms import Address, Reattempt, Rejected, TmsError, dispatch_guard

RECEIPTS = {
    "reattempt": "booked",
    "prepaid": "paid",
    "rto": "returned",
    "address": "corrected",
}


class MissingConversation(Exception):
    pass


class Pending(TmsError):
    pass


def matches_result(kind, data, awb, payload):
    if not isinstance(data, dict) or data.get("awb") != awb:
        return False
    if kind == "opt-out":
        return data.get("opted_out") is True
    if kind == "rto":
        return data.get("status") == "RTO_CONFIRMED"
    if kind == "prepaid":
        return str(data.get("payment_mode")).lower() in {
            "prepaid",
            "prepaid_pending",
        } and bool(data.get("payment_link"))
    if kind == "address":
        address = data.get("address")
        return isinstance(address, dict) and all(
            address.get(k) == v for k, v in payload.items()
        )
    attempt = data.get("next_attempt") or {}
    return (
        isinstance(attempt, dict)
        and data.get("status") == "REATTEMPT_SCHEDULED"
        and all(attempt.get(k) == payload[k] for k in ("date", "slot"))
    )


class ActionExecutor:
    def __init__(self, tms):
        self.tms = tms

    async def execute(self, store, episode, kind, payload, revision, guard=None):
        action_kind = "payment-mode" if kind == "prepaid" else kind
        key = await store.propose(episode.ndr_id, action_kind, revision, payload)
        await store.authorize(key)
        claimed = await store.claim(key)
        if not claimed:
            async with store.sessions() as s:
                status = await s.scalar(
                    select(actions.c.status).where(
                        store.scope(actions), actions.c.action_key == key
                    )
                )
            if status == "confirmed":
                return
            raise Pending("Action pending")
        token, body = claimed
        credential = SecretStr(await store.credential())
        args = (credential, episode.awb)
        guard_token = dispatch_guard.set(guard)
        try:
            if kind == "reattempt":
                result = await self.tms.reattempt(
                    *args, Reattempt(**{**body, "note": str(key)}), str(key)
                )
            elif kind == "address":
                result = await self.tms.address(*args, Address(**body), str(key))
            elif kind == "prepaid":
                result = await self.tms.prepaid(*args, str(key))
            elif kind == "rto":
                result = await self.tms.rto(
                    *args, f"{body['reason']} ({key})", str(key)
                )
            else:
                result = await self.tms.opt_out(*args, str(key))
            ok = matches_result(kind, result, episode.awb, body)
        except Rejected:
            await store.finish(key, token, "failed")
            raise
        except TmsError:
            await store.finish(key, token, "uncertain")
            raise Pending("Awaiting write verification") from None
        finally:
            dispatch_guard.reset(guard_token)
        if (
            not await store.finish(key, token, "confirmed" if ok else "uncertain")
            or not ok
        ):
            raise Pending("Awaiting write verification")


class ConversationEngine:
    def __init__(self, db, tms, clock=lambda: datetime.now(UTC), extractor=None):
        self.db = db
        self.tms = tms
        self.clock = clock
        self.extractor = extractor or LocalExtractor()
        self.executor = ActionExecutor(tms)
        self.poll_pages = {}
        self.locks = [asyncio.Lock() for _ in range(127)]

    async def store_for(self, cid):
        async with self.db.sessions() as s:
            tenant = await s.scalar(
                select(conversations.c.tenant_id).where(
                    conversations.c.conversation_id == cid
                )
            )
        if tenant is None:
            raise MissingConversation
        return Store(self.db.sessions, tenant)

    async def register(self, key):
        tenant = UUID(
            bytes=hashlib.sha256(key.get_secret_value().encode()).digest()[:16]
        )
        store = Store(self.db.sessions, tenant)
        async with self.db.sessions.begin() as s:
            await s.execute(
                insert(tenants)
                .values(tenant_id=tenant, credential=store.seal(key.get_secret_value()))
                .on_conflict_do_nothing()
            )
        return store

    async def start(self, awb, key):
        shipment = await self.tms.shipment(key, awb)
        if shipment.get("awb") != awb:
            raise MissingConversation
        async for page in self.tms.ndr_pages(key, awb=awb):
            for event in page["data"]:
                if event["awb"] == awb:
                    return await self.outreach(await self.register(key), event)
        raise MissingConversation

    async def muted(self, store, ref):
        async with self.db.sessions() as s:
            return bool(
                await s.scalar(
                    select(suppressions.c.phone_ref).where(
                        store.scope(suppressions), suppressions.c.phone_ref == ref
                    )
                )
            )

    async def advance(
        self,
        store,
        row,
        episode,
        state,
        slots,
        answer=None,
        *,
        stop_ack=False,
        remind=False,
        replay=False,
    ):
        async with self.db.sessions.begin() as s:
            stmt = update(conversations).where(
                store.scope(conversations),
                conversations.c.conversation_id == row.conversation_id,
                conversations.c.version == row.version,
                conversations.c.owner.is_(None),
            )
            if not stop_ack:
                stmt = stmt.where(
                    ~select(suppressions.c.phone_ref)
                    .where(
                        store.scope(suppressions),
                        suppressions.c.phone_ref == episode.phone_ref,
                    )
                    .exists()
                )
            values = dict(state=state, slots=store.seal(slots), version=row.version + 1)
            if remind:
                stmt = stmt.where(conversations.c.reminder_count == 0)
                values.update(reminder_count=1, reminded_at=self.clock())
            if not (await s.execute(stmt.values(**values))).rowcount:
                return []
            if answer and not replay:
                await s.execute(
                    insert(messages).values(
                        tenant_id=store.tenant,
                        message_id=uuid4(),
                        conversation_id=row.conversation_id,
                        role="assistant",
                        body=store.seal(answer),
                    )
                )
        return [answer] if answer else []

    async def outreach(self, store, event):
        customer = event.get("customer")
        if (
            not isinstance(customer, dict)
            or not isinstance(customer.get("phone"), str)
            or not customer["phone"].strip()
        ):
            raise TmsError("Missing customer contact")
        try:
            ep = await store.upsert_episode(
                event["ndr_id"], event["awb"], customer["phone"]
            )
        except ValueError:
            raise TmsError("Invalid episode identity") from None
        cid = await store.create_conversation(ep.ndr_id)
        lang = customer.get("preferred_language")
        if lang not in {"en", "hi", "hinglish", "ta"}:
            lang = "en"
        await store.set_episode_metadata(
            ep.ndr_id,
            reason_code=event.get("reason_code"),
            brand=event.get("brand"),
            city=(event.get("address") or {}).get("city"),
            attempt_no=event.get("attempt_no"),
            cod_amount=event.get("cod_amount"),
            language=lang,
        )
        async with self.locks[cid.int % 127]:
            row = await store.conversation(cid)
            if row.slots or row.owner or await self.muted(store, ep.phone_ref):
                return cid, []
            flow, prompt = REASONS.get(
                event.get("reason_code"), ("unknown", "off-topic")
            )
            slots = {
                "lang": lang,
                "flow": flow,
                "prompted": flow,
                "address": {"city": (event.get("address") or {}).get("city", "")},
                "last": self.clock().isoformat(),
            }
            return cid, await self.advance(
                store, row, ep, "waiting", slots, reply(prompt, lang)
            )

    async def turn(self, cid, text):
        store = await self.store_for(cid)
        row = await store.conversation(cid)
        ep = await store.episode(row.ndr_id)
        sensitive = re.search(
            r"\b(?:otp|cvv|upi\s*pin|card\s*(?:number|pin))\b|(?<!\d)(?:[0-9][ -]?){13,19}(?!\d)",
            text,
            re.I,
        )
        await store.message(
            cid, "customer", "[payment details withheld]" if sensitive else text
        )
        if sensitive and not stop(normalized(text)):
            if (
                row.owner
                or await self.muted(store, ep.phone_ref)
                or row.state in {"closed", "resolved", "pending"}
            ):
                return []
            slots = store.open(row.slots)
            return await self.advance(
                store, row, ep, row.state, slots, reply("private", slots["lang"])
            )
        if stop(normalized(text)):
            # Suppress immediately, even when another turn awaits a remote write.
            async with self.db.sessions.begin() as s:
                new = await s.scalar(
                    insert(suppressions)
                    .values(tenant_id=store.tenant, phone_ref=ep.phone_ref)
                    .on_conflict_do_nothing()
                    .returning(suppressions.c.phone_ref)
                )
                if new:
                    await s.execute(
                        insert(actions).values(
                            tenant_id=store.tenant,
                            action_key=uuid4(),
                            ndr_id=ep.ndr_id,
                            kind="opt-out",
                            revision=0,
                            payload=store.seal({}),
                            status="authorized",
                        )
                    )
            if not new:
                return []
            await self.executor.execute(store, ep, "opt-out", {}, 0)
            return await self.stop_receipt(store, cid, ep, text)
        async with self.locks[cid.int % 127]:
            row = await store.conversation(cid)
            if (
                row.owner
                or await self.muted(store, ep.phone_ref)
                or row.state in {"closed", "suppressed"}
            ):
                return []
            slots = store.open(row.slots)
            if row.state == "resolved":
                if receipt := slots.pop("receipt_due", None):
                    return await self.advance(
                        store,
                        row,
                        ep,
                        "resolved",
                        slots,
                        reply(receipt, slots["lang"]),
                        replay=True,
                    )
                return []
            if row.state == "pending" or slots.get("pending_review"):
                raise Pending("Awaiting action outcome")
            if row.state == "escalated" and not slots.get("silence"):
                return []
            slots.pop("silence", None)
            slots["last"] = self.clock().isoformat()
            result, payload = decide(slots, text, self.extractor, self.clock())
            if result == "execute":
                kind = slots["flow"]
                if kind == "address":
                    evidence = await self.tms.pincode(
                        SecretStr(await store.credential()), payload["pincode"]
                    )
                    if not evidence["valid"] or not evidence["serviceable"]:
                        slots["address"].pop("pincode")
                        slots["expected"] = "pin"
                        return await self.advance(
                            store,
                            row,
                            ep,
                            "collecting",
                            slots,
                            reply("pin", slots["lang"]),
                        )
                revision = row.version
                slots["revision"] = revision
                await self.advance(store, row, ep, "pending", slots)
                pending = await store.conversation(cid)
                if pending.version != revision + 1 or pending.state != "pending":
                    return []

                async def still_authorized():
                    current = await store.conversation(cid)
                    return (
                        current.version == pending.version
                        and not current.owner
                        and not await self.muted(store, ep.phone_ref)
                    )

                async def before_dispatch():
                    return await still_authorized() and (
                        kind != "reattempt"
                        or available_slot(
                            date.fromisoformat(payload["date"]),
                            payload["slot"],
                            self.clock(),
                        )
                    )

                try:
                    await self.executor.execute(
                        store, ep, kind, payload, revision, before_dispatch
                    )
                except Rejected:
                    if not await still_authorized():
                        return []
                    await self.advance(store, pending, ep, "escalated", slots)
                    raise
                return await self.advance(
                    store,
                    pending,
                    ep,
                    "resolved",
                    slots,
                    reply(RECEIPTS[kind], slots["lang"]),
                )
            slots["prompted"] = (
                slots["flow"]
                if result not in {"off-topic", "no-promise", "abuse"}
                else None
            )
            slots["expected"] = result
            state = (
                "closed"
                if result == "abuse"
                else "authorization"
                if result in {"confirm", "prepaid", "rto"}
                else "collecting"
            )
            return await self.advance(
                store, row, ep, state, slots, reply(result, slots["lang"])
            )

    async def idle(self, cid, seconds):
        store = await self.store_for(cid)
        async with self.locks[cid.int % 127]:
            row = await store.conversation(cid)
            if (
                row.owner
                or row.state not in {"waiting", "collecting", "authorization"}
                or not row.slots
            ):
                return []
            slots = store.open(row.slots)
            last = datetime.fromisoformat(slots["last"])
            if row.reminded_at:
                last = max(last, row.reminded_at)
            if (self.clock() - last).total_seconds() < seconds:
                return []
            ep = await store.episode(row.ndr_id)
            if row.reminder_count:
                slots["silence"] = True
                return await self.advance(store, row, ep, "escalated", slots)
            return await self.advance(
                store,
                row,
                ep,
                row.state,
                slots,
                reply("reminder", slots["lang"]),
                remind=True,
            )

    async def reconcile(self, store):
        # A crash can occur after the suppression and its action commit together.
        async with self.db.sessions() as s:
            stops = (
                await s.execute(
                    select(
                        actions.c.status,
                        conversations.c.conversation_id,
                        actions.c.ndr_id,
                    )
                    .join(
                        conversations,
                        (conversations.c.tenant_id == actions.c.tenant_id)
                        & (conversations.c.ndr_id == actions.c.ndr_id),
                    )
                    .where(
                        store.scope(actions),
                        actions.c.kind == "opt-out",
                        actions.c.status.in_(
                            ["authorized", "confirmed", "uncertain", "failed"]
                        ),
                        actions.c.updated_at < func.now() - timedelta(minutes=2),
                        conversations.c.owner.is_(None),
                        conversations.c.state != "suppressed",
                    )
                )
            ).all()
        for action in stops:
            ep = await store.episode(action.ndr_id)
            if action.status in {"uncertain", "failed"}:
                row = await store.conversation(action.conversation_id)
                slots = store.open(row.slots) if row.slots else {}
                if not slots.get("opt_out_review"):
                    slots["opt_out_review"] = True
                    await self.advance(
                        store, row, ep, "escalated", slots, stop_ack=True
                    )
                continue
            if action.status == "authorized":
                try:
                    await self.executor.execute(store, ep, "opt-out", {}, 0)
                except TmsError:
                    continue
            await self.stop_receipt(store, action.conversation_id, ep)
        for item in await store.reconciliation(self.clock() - timedelta(minutes=2)):
            expected = {"reattempt": "REATTEMPT_SCHEDULED", "rto": "RTO_CONFIRMED"}.get(
                item.kind
            )
            if not expected:
                continue
            ep = await store.episode(item.ndr_id)
            try:
                data = await self.tms.shipment(
                    SecretStr(await store.credential()), ep.awb, background=True
                )
            except TmsError:
                continue
            if data.get("awb") == ep.awb and any(
                e["event"] == expected
                and str(item.action_key) in (e.get("detail") or "")
                for e in data["timeline"]
            ):
                await store.finish(item.action_key, item.claim_token, "confirmed")
        async with self.db.sessions() as s:
            pending = (
                await s.execute(
                    select(conversations).where(
                        store.scope(conversations),
                        conversations.c.state.in_(["pending", "escalated"]),
                    )
                )
            ).all()
        for row in pending:
            if not row.slots:
                continue
            slots = store.open(row.slots)
            if row.state == "escalated" and not slots.get("pending_review"):
                continue
            async with self.db.sessions() as s:
                action = (
                    await s.execute(
                        select(actions).where(
                            store.scope(actions),
                            actions.c.ndr_id == row.ndr_id,
                            actions.c.revision == slots["revision"],
                        )
                    )
                ).first()
            if action and action.status == "confirmed":
                slots.pop("pending_review", None)
                receipt = slots["receipt_due"] = RECEIPTS[slots["flow"]]
                await self.advance(
                    store,
                    row,
                    await store.episode(row.ndr_id),
                    "resolved",
                    slots,
                    reply(
                        receipt,
                        slots["lang"],
                    ),
                )
            elif row.state == "pending" and self.clock() - datetime.fromisoformat(
                slots["last"]
            ) >= timedelta(minutes=2):
                slots["pending_review"] = True
                await self.advance(
                    store, row, await store.episode(row.ndr_id), "escalated", slots
                )

    async def stop_receipt(self, store, cid, ep, text=""):
        row = await store.conversation(cid)
        if row.state == "suppressed" or row.owner:
            return []
        slots = store.open(row.slots) if row.slots else {}
        return await self.advance(
            store,
            row,
            ep,
            "suppressed",
            slots,
            reply("stop", language(text, slots.get("lang"))),
            stop_ack=True,
        )

    async def cycle(self, idle_seconds):
        async with self.db.sessions() as s:
            ids = (await s.scalars(select(tenants.c.tenant_id))).all()
            cids = (
                await s.scalars(
                    select(conversations.c.conversation_id).where(
                        conversations.c.state.in_(
                            ["waiting", "collecting", "authorization"]
                        )
                    )
                )
            ).all()
        for cid in cids:
            await self.idle(cid, idle_seconds)
        for tid in ids:
            store = Store(self.db.sessions, tid)
            with suppress(TmsError):
                await self.reconcile(store)
            with suppress(TmsError):
                await self.poll(store)

    async def poll(self, store):
        async for page in self.tms.ndr_pages(
            SecretStr(await store.credential()),
            start_page=self.poll_pages.get(store.tenant, 1),
        ):
            for event in page["data"]:
                with suppress(TmsError):
                    await self.outreach(store, event)
            self.poll_pages[store.tenant] = page["next_page"] or 1
            break
