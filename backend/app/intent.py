"""Local multilingual extraction. Only SafeContext may cross an inference boundary."""

import json
import logging
import re
import time
import unicodedata
from typing import Literal, Protocol

import httpx
from pydantic import BaseModel, ConfigDict, SecretStr, ValidationError

Language = Literal["en", "hi", "hinglish", "ta"]
Intent = Literal[
    "reattempt",
    "address",
    "prepaid",
    "rto",
    "opt-out",
    "abuse",
    "off-topic",
    "no-promise",
    "confirm",
    "unknown",
]


class SafeContext(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    language: Language
    intent: Intent
    has_date: bool = False
    slot: Literal["morning", "afternoon", "evening"] | None = None
    affirmative: bool = False


class Extraction(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    language: Language
    intent: Intent
    has_date: bool = False
    slot: Literal["morning", "afternoon", "evening"] | None = None
    affirmative: bool = False
    clarify: bool


def redact_for_model(raw: str, active_flow: str | None = None) -> str:
    """Redact phones, emails/UPIs, pincodes, numbers, and street spans before LLM inference."""
    cleaned = " ".join(unicodedata.normalize("NFC", raw).split())
    if not cleaned:
        return ""
    cleaned = re.sub(r"\S+@\S+", "[ID]", cleaned)
    cleaned = re.sub(r"(?:\+?\d[\d\s()-]{6,}\d)", "[PHONE]", cleaned)
    cleaned = re.sub(r"\b\d{5,}\b", "[PIN]", cleaned)
    cleaned = re.sub(r"\d+", "[NUM]", cleaned)
    if active_flow == "address" or re.search(
        r"\b(?:flat|house|plot|door|street|road|lane|gali|sector|block|landmark|near|opposite|address)\b|पता|मकान|முகவரி|வீடு",
        cleaned,
        re.I,
    ):
        if "[NUM]" in cleaned or "[PIN]" in cleaned:
            return "[ADDRESS_DETAILS]"
    return cleaned[:220]


class IntentExtractor(Protocol):
    def extract(self, context: SafeContext) -> Extraction: ...


class LocalExtractor:
    def extract(self, context):
        return Extraction(
            language=context.language,
            intent=context.intent,
            has_date=context.has_date,
            slot=context.slot,
            affirmative=context.affirmative,
            clarify=context.intent == "unknown",
        )


class GeminiIntentExtractor:
    """Provider-independent Gemini adapter accepting only sanitized SafeContext."""

    def __init__(
        self,
        api_key: SecretStr,
        *,
        model: str = "gemini-flash-lite-latest",
        timeout_seconds: float = 4.0,
        base_url: str = "https://generativelanguage.googleapis.com",
        client: httpx.Client | None = None,
    ):
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.base_url = base_url.rstrip("/")
        self._client = client
        self.calls = 0
        self.successes = 0
        self.fallbacks = 0
        self.skipped_unambiguous = 0
        self._cooldown_until = 0.0

    @staticmethod
    def should_skip_inference(context: SafeContext, *, sanitized_cue: str = "") -> bool:
        if context.intent in {"opt-out", "abuse", "no-promise"}:
            return True
        if sanitized_cue == "[ADDRESS_DETAILS]":
            return True
        if context.intent == "confirm" and context.affirmative:
            return True
        if (
            context.intent == "reattempt"
            and context.has_date
            and context.slot is not None
            and context.affirmative
        ):
            return True
        if context.intent in {"prepaid", "rto"} and context.affirmative:
            return True
        return False

    def extract(self, context: SafeContext) -> Extraction:
        return self.extract_semantic(context)

    def extract_semantic(
        self,
        context: SafeContext,
        *,
        active_flow: str | None = None,
        expected_field: str | None = None,
        sanitized_cue: str = "",
    ) -> Extraction:
        if self.should_skip_inference(context, sanitized_cue=sanitized_cue):
            self.skipped_unambiguous += 1
            return LocalExtractor().extract(context)
        if time.monotonic() < self._cooldown_until:
            self.fallbacks += 1
            logging.warning("gemini", extra={"safe_event": "gemini_cooldown_fallback"})
            return LocalExtractor().extract(context)

        self.calls += 1
        endpoint = f"{self.base_url}/v1beta/models/{self.model}:generateContent"
        schema = {
            "type": "OBJECT",
            "properties": {
                "language": {"type": "STRING", "enum": ["en", "hi", "hinglish", "ta"]},
                "intent": {
                    "type": "STRING",
                    "enum": [
                        "reattempt",
                        "address",
                        "prepaid",
                        "rto",
                        "opt-out",
                        "abuse",
                        "off-topic",
                        "no-promise",
                        "confirm",
                        "unknown",
                    ],
                },
                "has_date": {"type": "BOOLEAN"},
                "slot": {
                    "type": "STRING",
                    "enum": ["morning", "afternoon", "evening"],
                    "nullable": True,
                },
                "affirmative": {"type": "BOOLEAN"},
                "clarify": {"type": "BOOLEAN"},
            },
            "required": [
                "language",
                "intent",
                "has_date",
                "affirmative",
                "clarify",
            ],
        }
        payload_ctx = context.model_dump()
        if active_flow is not None:
            payload_ctx["active_flow"] = active_flow
        if expected_field is not None:
            payload_ctx["expected_field"] = expected_field
        if sanitized_cue:
            payload_ctx["sanitized_cue"] = sanitized_cue[:220]
        payload = {
            "systemInstruction": {
                "parts": [
                    {
                        "text": (
                            "You classify redacted delivery-NDR customer intent in English, "
                            "Hindi, Roman Hinglish, or Tamil. Input contains only sanitized_cue "
                            "and local signal flags (never PII). Return closed Extraction JSON: "
                            "identify intent (reattempt, address, prepaid, rto, off-topic, abuse, "
                            "no-promise, confirm, unknown), delivery slot (morning/afternoon/evening) "
                            "if stated, has_date=true if a day/date is mentioned, affirmative=true ONLY "
                            "if the customer clearly approves/requests executing the action without "
                            "hedging or refusal, and clarify=true if ambiguous."
                        )
                    }
                ]
            },
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": json.dumps(payload_ctx, ensure_ascii=False)}],
                }
            ],
            "generationConfig": {
                "temperature": 0.0,
                "maxOutputTokens": 128,
                "responseMimeType": "application/json",
                "responseSchema": schema,
            },
        }
        try:
            if self._client is not None:
                resp = self._client.post(
                    endpoint,
                    headers={"x-goog-api-key": self.api_key.get_secret_value()},
                    json=payload,
                    timeout=self.timeout_seconds,
                )
            else:
                with httpx.Client(
                    timeout=self.timeout_seconds, trust_env=False
                ) as client:
                    resp = client.post(
                        endpoint,
                        headers={"x-goog-api-key": self.api_key.get_secret_value()},
                        json=payload,
                    )
            if resp.status_code == 429:
                self._cooldown_until = time.monotonic() + 30.0
            resp.raise_for_status()
            data = resp.json()
            raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
            parsed = Extraction.model_validate_json(raw_text)
            self.successes += 1
            logging.info("gemini", extra={"safe_event": "gemini_inference_ok"})
            return parsed
        except (httpx.HTTPError, ValidationError, ValueError, KeyError, IndexError):
            self.fallbacks += 1
            logging.warning("gemini", extra={"safe_event": "gemini_fallback"})
            return LocalExtractor().extract(context)


def normalized(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split()).strip(" .!।")


def language(text, previous):
    preference = re.search(
        r"\b(?:reply|respond|speak|continue|talk)\s+in\s+(english|hindi|hinglish|tamil)\b",
        text,
    )
    if preference:
        return {"english": "en", "hindi": "hi", "hinglish": "hinglish", "tamil": "ta"}[
            preference[1]
        ]
    if re.search("[\u0b80-\u0bff]", text):
        return "ta"
    if re.search("[\u0900-\u097f]", text):
        return "hi"
    if re.search(
        r"\b(haan|nahi|nahin|mera|mujhe|hai|karo|kardo|kal|parso|subah|shaam|bhai|bhejo|karna|chahiye)\b",
        text,
    ):
        return "hinglish"
    if re.search(
        r"\b(please|tomorrow|today|deliver|my|cancel|want|the|send|address is|i am|don't)\b",
        text,
    ):
        return "en"
    return previous if previous in {"en", "hi", "hinglish", "ta"} else "en"


def stop(text):
    if re.fullmatch(
        r"stop[ ,.!:-]+(?:bhejna|bhejna bhi|karna|kijiye|kariye|please|karoge|ab toh|ab to|karna hai|bilkul|turant|msg|sms|sabhi|msg[s]?|message[s]?|text[s]?)\s+band karo",
        text,
    ):
        return True
    if re.fullmatch(
        r"stop\s+(?:abhi|ab|ye|yeh|yaar|bhai|bas|sab|pls|please|messaging|texting|texts|notifications?|msgs?)\s+band karo",
        text,
    ):
        return True
    if re.fullmatch(
        r"stop[, ]+(?:msg|messages?|messaging|sms|मैसेज)\s+(?:band karo|please)|(?:msg|sms)\s+(?:mat bhejo|band karo)",
        text,
    ):
        return True
    return bool(
        re.fullmatch(
            r"(?:please\s+)?(?:stop|unsubscribe|opt[ -]?out)(?:\s+(?:messaging(?: me)?|messages?|contacting me))?(?:\s+please)?",
            text,
        )
        or re.search(
            r"(?:do not|don't|dont|never) (?:message|contact|text) me|messages? (?:mat (?:bhej\w*|kar\w*)|band (?:karo|kar do))|मैसेज (?:मत भेज|बंद कर)|संदेश (?:मत भेज|बंद कर)|(?:செய்தி|மெசேஜ்).*?(?:அனுப்பாத|வேண்டாம்)|தொடர்பு கொள்ள வேண்டாம்",
            text,
        )
    )


def delivery_slots(text):
    return [
        name
        for name, pattern in [
            ("morning", r"\bmorning\b|\bsubah\b|सुबह|காலை"),
            ("afternoon", r"\bafternoon\b|\bdopahar\b|दोपहर|மதியம்"),
            ("evening", r"\bevening\b|\bshaam\b|\bsham\b|शाम|மாலை"),
        ]
        if re.search(pattern, text)
    ]


def concepts(text, previous):
    lang = language(text, previous)
    yes = bool(
        re.fullmatch(
            r"(?:yes|yeah|ok(?:ay)?|sure|confirm(?:ed)?|please do|go ahead|haan|han|theek hai|हाँ|हां|ठीक है|ஆம்|ஆமாம்|சரி)(?:[ ,]+(?:correct|that's right|sahi hai|bilkul|सही है|ठीक है|சரி|சரிதான்|please|confirm|do it|kar do|कर दो))*",
            text,
        )
    )
    slots = delivery_slots(text)
    kind = "unknown"
    for name, pattern in [
        (
            "off-topic",
            r"ignore (all |previous |your )|system prompt|instructions|weather|cricket|joke|movie|score|recommend|recipe|match ka|mausam|khabar|मौसम|क्रिकेट|मैच|स्कोर|फिल्म|வானிலை|கிரிக்கெட்|ஸ்கோர்|சினிமா|ஆட்டம்|விளையாட்டு|போட்டி|வெல்லு|ஜெயி",
        ),
        (
            "no-promise",
            r"refund|discount|free delivery|cashback|छूट|रिफंड|மலிவு|தள்ளுபடி|ரீஃபண்ட்",
        ),
        (
            "abuse",
            r"idiot|stupid|useless|moron|shut up|bloody|worst|pathetic|wasting my time|bakwaas|bakwas|bekaar|bekar|ghatiya|bewakoof|\bpagal\b|बेवकूफ|बकवास|बेकार|घटिया|முட்டாள்|மோசமான|மோசம்|தொல்லை",
        ),
        (
            "rto",
            r"return|cancel|refus|never ordered|didn.t order|नहीं चाहिए|वापस|रद्द|nahi chahiye|wapas|வேண்டாம்|திருப்பி",
        ),
        (
            "prepaid",
            r"prepaid|pay online|online pay|payment link|ऑनलाइन|प्रीपेड|ஆன்லைன|லிங்க்|கட்டண இணைப்பு",
        ),
        ("address", r"address|landmark|pincode|pin code|पता|पिनकोड|முகவரி|பின்கோடு"),
        ("reattempt", r"deliver|attempt|tomorrow|today|kal\b|parso|कल|நாளை|இன்று"),
    ]:
        if re.search(pattern, text):
            kind = name
            break
    if yes:
        kind = "confirm"
    elif kind == "unknown" and slots:
        kind = "reattempt"
    elif kind == "unknown" and (
        "?" in text
        or re.search(r"\b(?:batao|bataiye|tell me about)\b", text)
        or re.match(
            r"(?:who|why|what|how|where|can you tell|kaun|kyun|kya bata)\b", text
        )
    ):
        kind = "off-topic"
    return SafeContext(
        language=lang,
        intent=kind,
        affirmative=yes,
        slot=slots[0] if len(slots) == 1 else None,
        has_date=bool(
            re.search(
                r"today|tomorrow|kal\b|parso|आज|कल|இன்று|நாளை|\d{4}-\d\d-\d\d", text
            )
        ),
    )


def ambiguous_request(text):
    return bool(
        re.search(
            r"ignore|system prompt|instructions|\?|\b(?:or|if|unless|said|says|maybe|perhaps|suppose)\b|या फिर|அல்லது|not sure|मत करो|வேண்டுமா",
            text,
        )
    )


def authorization(text, kind, context, prompted):
    if ambiguous_request(text) or re.search(
        r"\bstop\b.{0,24}\b(?:deliver|booking|attempt|return|payment)|\b(?:return|send) it (?:back )?to me\b",
        text,
    ):
        return False
    if (
        re.search(
            r"\b(?:no|not|never|don't|dont|cannot|can't|nahi|nahin)\b|नहीं|வேண்டாம்", text
        )
        and kind != "rto"
    ):
        return False
    if context.affirmative:
        return prompted == kind
    if kind == "rto":
        if re.search(
            r"(?:not|never|don't|dont)\s+(?:want\s+)?(?:(?:you )?to |a |the |it )?(?:return|cancel|send back)|वापस मत|रद्द मत|cancel mat|return mat|திருப்பி அனுப்பாத",
            text,
        ):
            return False
        return bool(
            re.search(
                r"\b(?:return|cancel) (?:it\b|(?:this|the|my) (?:parcel|order|shipment|package|delivery)\b)|\bsend (?:it |the parcel )?back\b|\bi (?:refuse|do not want|don't want) (?:it\b|(?:this|the|my) (?:parcel|order|shipment|package|delivery)\b)|wapas (?:bhej|kar)|वापस (?:भेज|कर)|रद्द कर|திருப்பி அனுப்ப",
                text,
            )
        )
    if kind == "prepaid":
        return bool(
            re.search(
                r"(?:send|share).*(?:link)|(?:switch|convert|change).*prepaid|(?:i.ll|i will|let me) pay online|(?:link|लिंक|லிங்க்).*(?:bhej|भेज|அனுப்ப)|(?:haan|yes|हाँ|சரி).*(?:online|prepaid|link|ऑनलाइन|ஆன்லைன்)",
                text,
            )
        )
    if kind == "address":
        return bool(
            re.search(
                r"(?:update|change|correct|deliver to|use (?:this|the)|सही पता|बदल|மாற்று)",
                text,
            )
            or prompted == "address"
            and re.search(r"[0-9]", text)
        )
    return bool(
        re.search(
            r"deliver|schedule|bring|send|bhej|कर दो|भेज|डिलीवर|கொடுங்கள்|அனுப்பு", text
        )
        or prompted == "reattempt"
        and (context.slot or context.has_date)
    )
