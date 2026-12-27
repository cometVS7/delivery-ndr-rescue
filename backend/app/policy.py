import re
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from .intent import (
    Extraction,
    LocalExtractor,
    ambiguous_request,
    authorization,
    concepts,
    delivery_slots,
    normalized,
    redact_for_model,
)
from .tms import Address, Reattempt

REASONS = {
    "CUSTOMER_NOT_REACHABLE": ("reattempt", "unavailable"),
    "FUTURE_DELIVERY_REQUESTED": ("reattempt", "future"),
    "ADDRESS_ISSUE": ("address", "address"),
    "CUSTOMER_REFUSED": ("rto", "rto"),
    "COD_NOT_READY": ("prepaid", "prepaid"),
}
IST = ZoneInfo("Asia/Kolkata")


def requested_date(text, today):
    dates = []
    for offset, pattern in [
        (2, r"day after tomorrow|परसों|परसो|parso[n]?|நாளை மறுநாள்|நாளைமறுநாள்"),
        (1, r"tomorrow|\bkal\b|कल|நாளை"),
        (0, r"today|\baaj\b|आज|இன்று"),
    ]:
        if re.search(pattern, text):
            dates.append(today + timedelta(days=offset))
            text = re.sub(pattern, " ", text)
    for iso in re.findall(r"\b[0-9]{4}-[0-9]{2}-[0-9]{2}\b", text):
        try:
            dates.append(date.fromisoformat(iso))
        except ValueError:
            return ""
    for weekday, name in enumerate(
        ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
    ):
        if re.search(rf"\b{name}\b", text):
            dates.append(today + timedelta(days=(weekday - today.weekday()) % 7))
    if len(set(dates)) > 1:
        return ""
    return dates[0].isoformat() if dates else None


def address_fields(text, expected):
    labels = {
        "line1": r"address|line1|पता|முகவரி",
        "landmark": r"landmark|near|opposite|पास|नज़दीक|அருகில்|அடையாளம்",
        "city": r"city|शहर|நகரம்",
        "pincode": r"pin(?:\s*code)?|पिन(?:कोड)?|அஞ்சல் குறியீடு",
    }
    fields = {}
    pattern = "|".join(f"(?P<{k}>{v})" for k, v in labels.items())
    matches = list(
        re.finditer(
            r"(?<!\w)(?:" + pattern + r")(?!\w)\s*(?:is\s+)?[:=,-]?\s*", text, re.I
        )
    )
    for i, m in enumerate(matches):
        value = text[
            m.end() : matches[i + 1].start() if i + 1 < len(matches) else None
        ].strip(" ,.:;-")
        value = (
            re.split(r"[,;]?\s*(?<!\d)\d{6}(?!\d)", value)[0].strip(" ,;")
            if m.lastgroup != "pincode"
            else value
        )
        if value:
            fields[m.lastgroup] = value
    pins = re.findall(r"(?<!\w)\d{5,}(?!\w)", text)
    # Spoken Indian addresses commonly put the landmark after the street
    # and express proximity as a postposition in Hindi and Tamil.
    parts = [part.strip() for part in text.rsplit(",", 2)]
    if len(parts) >= 3 and pins:
        first = re.split(r"[।:]|\.\s+", parts[0])[-1].strip()
        house = re.search(
            r"(?i)\b(?:flat|plot|house|door|shop|block|unit)\s+(?=[\w#/-]*\d)|(?<!\w)[A-Z]{0,3}[-/]?[0-9][\w/-]*",
            first,
        )
        if house:
            fields["line1"] = first[house.start() :].strip()
        landmark = re.sub(
            r"(?i)^(?:near(?:by)?|opposite|landmark(?: is)?|नज़दीक|पास|அடையாளம்)\s*[:=-]?\s*",
            "",
            parts[1],
        )
        landmark = re.sub(
            r"(?i)\s+(?:ke paas|ke pass|के पास|के नज़दीक|அருகில்|அருகே|பக்கத்தில்)\s*$",
            "",
            landmark,
        )
        if landmark and not re.search(r"[0-9]{6}|^city\b", landmark, re.I):
            fields["landmark"] = landmark.strip()
        if "city" not in fields:
            city = re.fullmatch(
                r"([^\W\d_][^\d,:;]{0,59}?)\s*[- ]\s*(?:pin(?:code)?\s*[: -]?\s*)?[0-9]{6}[.!।]?",
                parts[-1],
                re.I,
            )
            if city and not re.search(
                r"\bpin|पिन|குறியீடு|அஞ்சல்|பின்|கோடு", city[1], re.I
            ):
                fields["city"] = city[1].strip()
    if pins:
        fields["pincode"] = pins[0] if len(pins) == 1 else ""
    if (
        "line1" not in fields
        and re.match(r"(?:flat|house|plot|door|no\.?|घर|வீடு)?\s*[#\d]", text, re.I)
        and (not pins or text != pins[0])
    ):
        fields["line1"] = (
            text[: matches[0].start() if matches else None].split(",")[0].strip()
        )
    if not fields and expected in {"city", "landmark", "line1", "pin"}:
        fields["pincode" if expected == "pin" else expected] = text
    return fields


def available_slot(day, slot, now):
    local_now = now.astimezone(IST)
    return (
        local_now.date() <= day <= local_now.date() + timedelta(days=3)
        and day.weekday() != 6
        and slot in {"morning", "afternoon", "evening"}
        and (
            day != local_now.date()
            or local_now.hour < {"morning": 12, "afternoon": 17, "evening": 21}[slot]
        )
    )


def decide(slots, raw, extractor, now):
    text = normalized(raw)
    local = concepts(text, slots["lang"])
    if local.intent in {"abuse", "off-topic", "no-promise"}:
        slots["lang"] = local.language
        return local.intent, None
    if re.search(
        r"(?:upi|card|otp|pin)\s*(?:password|number|pin|cvv)|\b(?:otp|cvv)\b", text
    ):
        slots["lang"] = local.language
        return "off-topic", None
    cue = redact_for_model(raw, slots.get("flow"))
    try:
        raw_out = (
            extractor.extract_semantic(
                local,
                active_flow=slots.get("flow"),
                expected_field=slots.get("expected"),
                sanitized_cue=cue,
            )
            if hasattr(extractor, "extract_semantic")
            else extractor.extract(local)
        )
        inferred = Extraction.model_validate(raw_out)
    except (ValidationError, TimeoutError, ConnectionError, ValueError):
        inferred = LocalExtractor().extract(local)
    slots["lang"] = (
        inferred.language
        if local.intent == "unknown"
        and inferred.language in {"en", "hi", "hinglish", "ta"}
        else local.language
    )
    if local.intent == "unknown" and inferred.intent in {
        "abuse",
        "off-topic",
        "no-promise",
    }:
        return inferred.intent, None
    flow = slots["flow"]
    target_intent = (
        inferred.intent
        if (local.intent == "unknown" or local.intent == inferred.intent)
        else local.intent
    )
    if (
        target_intent in {"reattempt", "address", "prepaid", "rto"}
        and flow != target_intent
    ):
        flow = slots["flow"] = target_intent
        slots.pop("authorized", None)
    prompted = slots.get("prompted")
    allowed = authorization(text, flow, local, prompted)
    has_negative = bool(
        re.search(
            r"\b(?:no|not|never|don't|dont|cannot|can't|nahi|nahin)\b|नहीं|வேண்டாம்",
            text,
        )
    )
    if (
        not allowed
        and not ambiguous_request(text)
        and (not has_negative or flow == "rto")
        and not re.search(
            r"\bstop\b.{0,24}\b(?:deliver|booking|attempt|return|payment)", text
        )
        and inferred.affirmative
        and not inferred.clarify
        and inferred.intent in {flow, "confirm"}
        and cue
    ):
        allowed = True
    if flow == "reattempt":
        today = now.astimezone(IST).date()
        if re.search(
            r"\b(?:next (?:week|month)|yesterday|last week|in \d+ days)\b|(?<![\d-])\b\d{1,2}[/.-]\d{1,2}(?:[/.-]\d{2,4})?\b",
            text,
        ):
            slots.pop("date", None)
            return "date", None
        if re.search(r"\b(?:night|midnight|overnight)\b", text):
            slots.pop("slot", None)
            return "slot", None
        day = requested_date(text, today)
        if day is not None:
            slots["date"] = day
        if len(delivery_slots(text)) > 1:
            slots.pop("slot", None)
            return "slot", None
        if local.slot:
            slots["slot"] = local.slot
        elif inferred.slot in {
            "morning",
            "afternoon",
            "evening",
        } and not ambiguous_request(text):
            slots["slot"] = inferred.slot
        if not slots.get("date"):
            return "date", None
        when = date.fromisoformat(slots["date"])
        if when < today or when > today + timedelta(days=3) or when.weekday() == 6:
            slots.pop("date")
            return "date", None
        slot = slots.get("slot")
        if not available_slot(when, slot, now):
            slots.pop("slot", None)
            return "slot", None
        payload = Reattempt(
            date=when, slot=slot, note="Customer requested delivery"
        ).model_dump(mode="json")
    elif flow == "address":
        fields = slots.setdefault("address", {})
        if local.intent != "confirm":
            changes = address_fields(raw.strip(), slots.get("expected"))
            address_request = re.sub(r"\bno[.]?\s*(?=[#]?\d)", "number ", text)
            address_request = re.sub(
                r"\b(house|flat|plot|door|shop|unit)\s+no\b[.]?",
                r"\1 number",
                address_request,
            )
            question = ambiguous_request(address_request) or re.search(
                r"\b(?:not|no|never|don't|nahi)\b|मत करो|வேண்டாம்", address_request
            )
            if question:
                slots.pop("authorized", None)
                return "address", None
            if any(k in fields and fields[k] != v for k, v in changes.items()):
                slots.pop("authorized", None)
            if not changes:
                return "address", None
            allowed = authorization(address_request, flow, local, prompted)
            if allowed:
                slots["authorized"] = True
            elif slots.get("expected") in {"line1", "city", "landmark", "pin"}:
                allowed = slots.get("authorized", False)
            fields.update(changes)
        if "pincode" in fields and not re.fullmatch("[0-9]{6}", fields["pincode"]):
            fields.pop("pincode")
            return "pin", None
        for field in ("line1", "landmark", "city", "pincode"):
            if not fields.get(field):
                return ("pin" if field == "pincode" else field), None
        payload = Address(**fields).model_dump()
    elif flow == "prepaid":
        payload = {"mode": "prepaid"}
    elif flow == "rto":
        payload = {"reason": "Customer authorized return"}
    else:
        return "off-topic", None
    return (
        ("execute", payload)
        if allowed
        else (flow if flow in {"prepaid", "rto"} else "confirm", None)
    )
