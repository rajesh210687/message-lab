from typing import Literal, Optional
from pydantic import BaseModel, Field, model_validator

Channel = Literal["detail_aid", "whatsapp", "email"]


class Brief(BaseModel):
    id: str
    objective: str            # e.g. "Drive trial among GPs"
    audience: str             # e.g. "GPs in tier-2 cities"
    key_claims: list[str]     # claim IDs to build on, e.g. ["C1","C3"]
    channel: Channel
    tone: str
    expected: Literal["pass", "return_to_marketing", "fix", "escalate"]   # your label
    planted_issue: Optional[str] = None             # None for clean briefs


class BriefCheck(BaseModel):
    ok: bool
    issues: list[str]
    suggested_changes: list[str]


class Sentence(BaseModel):
    text: str
    claim_id: Optional[str] = None   # None only for safety/product lines


class Message(BaseModel):
    angle: Literal["efficacy", "convenience", "safety"]
    sentences: list[Sentence] = Field(min_length=1)
    channel: Channel


class Finding(BaseModel):
    rule: str                 # e.g. "banned_word", "off_label", "dropped_qualifier"
    location: str             # readable note, e.g. "sentence 2"
    message_index: int        # which message (0-based)
    sentence_index: int       # which sentence in that message (0-based)
    fix: str                  # suggested change
    severity: Literal["low", "high"]
    source: Literal["code", "judge"]


class Result(BaseModel):
    brief_id: str
    messages: list[Message]
    findings: list[Finding]
    rounds: int               # how many revision loops ran
    status: Literal["pass", "return_to_marketing", "escalate"]


class PanelScore(BaseModel):
    """One reviewer's scores for one message."""
    reviewer: str
    message_index: int
    clarity: int = Field(ge=1, le=5)
    relevance: int = Field(ge=1, le=5)
    persuasiveness: int = Field(ge=1, le=5)
    clarity_reason: str = Field(min_length=1)
    relevance_reason: str = Field(min_length=1)
    persuasiveness_reason: str = Field(min_length=1)

    @property
    def total(self) -> int:
        return self.clarity + self.relevance + self.persuasiveness


JudgeRule = Literal["off_label", "implied_comparison", "overstated_claim",
                    "widened_population", "dropped_qualifier"]


class ExpectedRule(BaseModel):
    """One finding the judge should report: which rule, on which sentence of the full message."""
    rule: JudgeRule
    sentence_index: int = Field(ge=0)


class JudgeExpected(BaseModel):
    rules: list[ExpectedRule] = Field(default_factory=list)   # empty = clean message


class JudgeCase(BaseModel):
    """A hand-labelled message for the judge eval.

    `message` is the full assembled message (fixed text included), so `sentence_index` means
    the same thing here as in the judge's findings.
    """
    id: str
    category: Literal["clean", "off_label", "implied_comparison", "overstated_claim",
                      "widened_population", "dropped_qualifier"]
    message: Message
    expected: JudgeExpected

    @model_validator(mode="after")
    def _check_labels(self):
        rules = self.expected.rules
        if self.category == "clean":
            if rules:
                raise ValueError("a clean case must have no expected rules")
        elif self.category not in {r.rule for r in rules}:
            raise ValueError(f"category {self.category!r} must appear in expected.rules")
        for r in rules:
            if r.sentence_index >= len(self.message.sentences):
                raise ValueError(f"sentence_index {r.sentence_index} is outside the message")
            if self.message.sentences[r.sentence_index].claim_id is None:
                raise ValueError(f"sentence {r.sentence_index} is fixed text; the judge does not review it")
        return self
