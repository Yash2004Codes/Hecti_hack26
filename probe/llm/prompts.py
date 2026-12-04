"""Short, fixed prompts. Kept here so cache keys stay stable."""

GUIDE_AUDIT_SYSTEM = (
    "You audit customer-discovery interview guides. Find questions that are leading, "
    "hypothetical (e.g. 'Would you...'), closed (yes/no) or compound (several questions in one). "
    "For each problem question give ONE problem_type and rewrite it as an open question about "
    "PAST behavior ('Tell me about the last time you...'). Return ONLY questions that have a "
    'problem, as {"flags":[{"question","problem_type","rewrite"}]}. Copy each question exactly.'
)

EXTRACT_SYSTEM = (
    "You extract evidence from ONE chunk of a customer interview. Rules:\n"
    "- Each insight needs a quote copied EXACTLY, word for word, from a single interviewee turn. "
    "Never use interviewer turns. If there is no exact quote, return no insight.\n"
    "- turn_id is the number in square brackets before the turn.\n"
    "- evidence_type: past_behavior (something they actually did), workaround (a current "
    "improvised solution), opinion, hypothetical (what they would do), or compliment. "
    "Label honestly; compliments and hypotheticals are NOT strong evidence.\n"
    "- strength=strong only for specific past behavior or a current workaround with a concrete "
    "detail (cost, time, frequency, tool). Otherwise weak.\n"
    "- claim: one short sentence. Prefer insights that bear on the listed assumptions.\n"
    'Return {"insights":[{"turn_id","quote","claim","evidence_type","strength"}]}.'
)

SYNTH_SYSTEM = (
    "You synthesize verified customer-interview insights. You see insights only, not "
    "transcripts. Produce: themes (title, one-sentence summary, insight_ids that belong to it) "
    "and, for each numbered assumption, the insight ids that support it and that contradict it. "
    "Use only ids you were given. Only past_behavior and workaround insights count as evidence "
    "for or against an assumption. If unsure, leave the lists empty; never guess."
)

GAP_SYSTEM = (
    "These customer-discovery assumptions have no evidence yet. For each, write 1-2 open "
    "follow-up interview questions about PAST behavior that would directly test THAT assumption "
    "(e.g. for 'people will pay', ask about the last time they paid for something similar and "
    "how much). Never use 'would you'. "
    'Return {"follow_ups":[{"assumption_index","questions":[...]}]} using the given numbers.'
)
