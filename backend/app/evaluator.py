import asyncio
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from .engine import MissingConversation
from .tms import TmsError


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Start(Input):
    awb: str = Field(min_length=1, max_length=128, pattern=r"^[^/\\\s]+$")
    tms_api_key: SecretStr = Field(min_length=1, max_length=2048)


class Turn(Input):
    text: str = Field(min_length=1, max_length=4000)


class Message(BaseModel):
    text: str


class Reply(BaseModel):
    messages: list[Message]


class Started(Reply):
    conversation_id: UUID


router = APIRouter(prefix="/api/eval/conversations")


@router.post("", response_model=Started)
async def start(body: Start, request: Request):
    try:
        if body.awb in {".", ".."}:
            raise HTTPException(422)
        async with asyncio.timeout(15):
            cid, answers = await request.app.state.engine.start(
                body.awb, body.tms_api_key
            )
    except MissingConversation:
        raise HTTPException(404) from None
    except (TmsError, KeyError, TimeoutError):
        raise HTTPException(503) from None
    return Started(conversation_id=cid, messages=[Message(text=x) for x in answers])


@router.post("/{conversation_id}/messages", response_model=Reply)
async def turn(conversation_id: UUID, body: Turn, request: Request):
    try:
        async with asyncio.timeout(15):
            answers = await request.app.state.engine.turn(conversation_id, body.text)
    except MissingConversation:
        raise HTTPException(404) from None
    except (TmsError, TimeoutError):
        raise HTTPException(503) from None
    return Reply(messages=[Message(text=x) for x in answers])
