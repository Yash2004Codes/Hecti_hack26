"""Shared typed contract between the agent core, the UI and the tests."""

from typing import Literal

from pydantic import BaseModel, Field

ProblemType = Literal["leading", "hypothetical", "closed", "compound"]
EvidenceType = Literal["past_behavior", "workaround", "opinion", "hypothetical", "compliment"]
Strength = Literal["strong", "weak"]
Status = Literal["ok", "needs_manual_review"]


class GuideFlag(BaseModel):
    """A problematic interview-guide question and its suggested rewrite."""

    question: str
    problem_type: ProblemType
    rewrite: str
    decision: Literal["pending", "accepted", "edited", "rejected"] = "pending"


class Insight(BaseModel):
    """A claim backed by a verbatim quote from one interview turn."""

    id: str
    interview_id: str
    turn_id: int
    quote: str
    claim: str
    evidence_type: EvidenceType
    strength: Strength
    verified: bool = False
    decision: Literal["pending", "accepted", "rejected", "edited"] = "pending"
    override_reason: str | None = None
    status: Status = "ok"


class Assumption(BaseModel):
    """A founder assumption with the founder's blind mark and the agent's coverage."""

    text: str
    founder_mark: Literal["supported", "contradicted", "unclear"] | None = None
    supporting_ids: list[str] = Field(default_factory=list)
    contradicting_ids: list[str] = Field(default_factory=list)
    follow_up_questions: list[str] = Field(default_factory=list)
