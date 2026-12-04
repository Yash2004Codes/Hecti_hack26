"""Guide audit: flag leading, hypothetical, closed and compound questions."""

from pydantic import BaseModel

from probe.core.ingest import redact_text
from probe.llm.client import LLMClient
from probe.llm.prompts import GUIDE_AUDIT_SYSTEM
from probe.schemas import GuideFlag


class GuideAuditOutput(BaseModel):
    """Model reply: only the problem questions."""

    flags: list[GuideFlag] = []


def audit(guide_text: str, client: LLMClient) -> list[GuideFlag]:
    """Return flagged questions with past-behavior rewrites, all decisions pending.

    Raises AllProvidersFailed if no provider can answer; the UI shows that as an error.
    """
    if not guide_text.strip():
        return []
    result = client.complete_json(
        "guide_audit", GUIDE_AUDIT_SYSTEM, redact_text(guide_text), GuideAuditOutput
    )
    return [f.model_copy(update={"decision": "pending"}) for f in result.flags]  # type: ignore[attr-defined]
