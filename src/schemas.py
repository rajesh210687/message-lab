from typing import Literal, Optional
from pydantic import BaseModel, Field


class Brief(BaseModel):
    id: str
    objective: str            # e.g. "Drive trial among GPs"
    audience: str             # e.g. "GPs in tier-2 cities"
    key_claims: list[str]     # claim IDs to build on, e.g. ["C1","C3"]
    channel: Literal["detail_aid", "whatsapp", "email"]
    tone: str
    expected: Literal["pass", "fail", "escalate"]   # your label
    planted_issue: Optional[str] = None             # None for clean briefs


class Sentence(BaseModel):
    text: str
    claim_id: Optional[str] = None   # None only for safety/product lines


class Message(BaseModel):
    angle: Literal["efficacy", "convenience", "safety"]
    sentences: list[Sentence] = Field(min_length=1)
    channel: str


class Finding(BaseModel):
    rule: str                 # e.g. "banned_word", "off_label", "dropped_qualifier"
    location: str             # which sentence, e.g. "sentence 2"
    fix: str                  # suggested change
    severity: Literal["low", "high"]
    source: Literal["code", "judge"]


class Result(BaseModel):
    brief_id: str
    messages: list[Message]
    findings: list[Finding]
    rounds: int               # how many revision loops ran
    status: Literal["pass", "escalate"]
