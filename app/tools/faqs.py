from __future__ import annotations

import re

from ..auth import can_see_faq
from ..errors import INVALID_REQUEST, ToolError
from ..registry import Context, register
from ..serializers import public_faq

SCHEMA = {
    "type": "object",
    "required": ["query"],
    "properties": {
        "query": {"type": "string", "description": "A short question or keywords, e.g. 'refund policy'."},
    },
    "additionalProperties": False,
}

DESCRIPTION = (
    "Search the programme FAQ: policies, fees and refunds, rescheduling rules, session length, workshops, "
    "winter break, pausing, certificates and similar. Pass a short question or keywords (2 to 8 words work "
    "best). Returns up to 5 matching entries, best first, each with the date it was last updated; quote "
    "the answer as written. It returns an empty list when no entry actually answers the query: then tell "
    "the user the FAQ does not cover it and do not make up an answer (offer escalate_to_coach instead). "
    "Only entries the current user is allowed to see are returned."
)

MAX_RESULTS = 5
MIN_COVERAGE = 0.6  # share of the query's meaningful words that an entry must contain

_STOPWORDS = set("""
a an the is are am was were be been do does did can could will would should shall may might must
i me my mine we us our you your he she it its they them their his her this that these those there here
to of in on at for from by with about as into over under and or but if so than then too very also just
how what when where who whom which why please tell want wants wanted need needs like get gets got have has had
any some much many more most other another s t child children kid kids son daughter
""".split())

# Different words people use for what the FAQ calls something else.
_SYNONYMS = {
    "move": "reschedule", "moved": "reschedule", "moving": "reschedule", "shift": "reschedule",
    "postpone": "reschedule", "postponed": "reschedule", "rebook": "reschedule",
    "teacher": "mentor", "tutor": "mentor",
    "fee": "payment", "fees": "payment", "cost": "payment", "price": "payment", "pay": "payment",
    "paying": "payment", "tuition": "payment",
    "holiday": "break", "holidays": "break", "vacation": "break",
    "college": "university", "colleges": "university",
    "certification": "certificate",
    "reimburse": "refund", "reimbursement": "refund",
}


def _stem(word: str) -> str:
    if word.isdigit():
        return word
    if word.endswith("ies") and len(word) > 4:
        word = word[:-3] + "y"
    else:
        for suffix in ("ing", "ed", "es", "s"):
            if word.endswith(suffix) and len(word) - len(suffix) >= 3:
                word = word[: -len(suffix)]
                break
    if word.endswith("e") and len(word) > 4:
        word = word[:-1]
    return word


def _tokens(text: str) -> list[str]:
    """Meaningful, normalised words: lower-case, no stop-words, synonyms folded, plurals/tenses trimmed."""
    text = re.sub(r"['\u2019]s\b", "", text.casefold())
    words = []
    for w in re.findall(r"[a-z0-9]+", text):
        if w in _STOPWORDS or (len(w) < 2 and not w.isdigit()):
            continue
        words.append(_stem(_SYNONYMS.get(w, w)))
    return words


@register("search_faqs", DESCRIPTION, SCHEMA)
def search_faqs(ctx: Context, args: dict) -> dict:
    query = args["query"]
    if not query.strip():
        raise ToolError(INVALID_REQUEST, "'query' must not be empty.")
    if len(query) > 500:
        raise ToolError(INVALID_REQUEST, "'query' is too long; use a short question or keywords.")

    wanted = list(dict.fromkeys(_tokens(query)))  # unique, in order
    if not wanted:
        return {"results": []}

    scored = []
    for faq in ctx.ds.faqs:
        if not can_see_faq(ctx.caller, faq):  # filtered BEFORE scoring, so hidden entries can never rank
            continue
        in_question_words = set(_tokens(faq["question"]))
        elsewhere = set(_tokens(faq["answer"])) | set(_tokens(faq["category"]))
        in_question = [w for w in wanted if w in in_question_words]
        in_answer_only = [w for w in wanted if w not in in_question_words and w in elsewhere]
        matched = in_question + in_answer_only
        if len(matched) / len(wanted) < MIN_COVERAGE:
            continue  # not an answer to this query: better to return nothing than the nearest guess
        if all(w.isdigit() for w in matched):
            continue  # "7" appearing in "7 PM" does not make that entry an answer to "7"
        score = 3 * len(in_question) + len(in_answer_only) + 2 * len(in_question) / max(1, len(in_question_words))
        scored.append((score, faq))

    scored.sort(key=lambda item: (-item[0], item[1]["faq_id"]))  # best first; ties keep id order
    return {"results": [public_faq(f) for _, f in scored[:MAX_RESULTS]]}
