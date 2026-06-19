"""Agent 2 – Router: classifies user question into SQL_ONLY / RAG_ONLY / ADVISOR / BOTH."""
import logging
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from src.utils.gemini_client import call_gemini, api_key_available

logger = logging.getLogger(__name__)

ROUTE_PROMPT = """You are a routing agent for a fleet document intelligence system.
Classify the user's question into exactly one of these routes:

SQL_ONLY   – Aggregation/statistics queries answerable from structured DB:
             costs, totals, counts, which trucks, profitability, fuel usage.
RAG_ONLY   – Requests to retrieve/show specific documents or their contents:
             "show me", "find the", "what does … say", document search.
ADVISOR    – Regulatory/compliance/process questions not tied to specific data:
             "what documents do I need", "how to renew", "requirements for".
BOTH       – Needs both DB stats AND document retrieval for a full answer.

Reply with ONLY the route label and a one-line reason, e.g.:
SQL_ONLY: User asks for total maintenance cost which is a numeric aggregation.

Question: {question}
"""

SQL_KEYWORDS = re.compile(
    r"\b(how much|total cost|total fuel|total maintenance|spent|sum|average|"
    r"how many|count|how profitable|profit(?:able)?|unprofitable|loss|"
    r"most expensive|cheapest|highest|lowest|per truck|revenue|statistics|"
    r"breakdown|summarize|costs?|expenses?|most\b|report\b|"
    r"rate|rates?|rate per mile|\$/mi|load[s]?|lane|dispatch|"
    r"reefer|flatbed|dry van|step deck|equip(?:ment)? type|"
    r"market rate|benchmark|earning[s]?|income)\b",
    re.I,
)
RAG_KEYWORDS = re.compile(
    r"\b(show\b|show me|find|display|retrieve|get|read|view|contents of|"
    r"bill of sale|maintenance logs?|log for|record for|what does.*say|"
    r"certificates?|invoice|what types|document details)\b",
    re.I,
)
# Strong ADVISOR patterns — process/regulatory questions
ADVISOR_STRONG = re.compile(
    r"\b(what documents do i need|how do i|how to|requirement[s]?|required by|"
    r"required to keep|am i required|need to maintain|renew|renewal|comply|"
    r"compliance|regulation[s]?|legal|steps to|procedure|"
    r"ifta|fmcsa|dot requirement|insurance requirement|registration requirement)\b",
    re.I,
)
# Weak ADVISOR hints (only used as tiebreaker)
ADVISOR_WEAK = re.compile(r"\b(need|register|license|permit)\b", re.I)


def _route_with_gemini(question: str) -> str:
    answer = call_gemini(ROUTE_PROMPT.format(question=question), max_tokens=64).upper()
    for r in ("SQL_ONLY", "RAG_ONLY", "ADVISOR", "BOTH"):
        if r in answer:
            return r
    return "BOTH"


def _route_with_rules(question: str) -> str:
    sql_score = len(SQL_KEYWORDS.findall(question))
    rag_score = len(RAG_KEYWORDS.findall(question))
    # Strong ADVISOR hits count double
    adv_score = len(ADVISOR_STRONG.findall(question)) * 2 + len(ADVISOR_WEAK.findall(question))

    # "show me loads/rates" is SQL not RAG — load-context overrides "show me" RAG signal
    load_context = re.search(
        r"\b(load[s]?|rate[s]?|lane[s]?|equip(?:ment)?|reefer|flatbed|dry van|step deck|"
        r"revenue|market|dispatch|earn|pay(?:ing)?)\b", question, re.I
    )
    if load_context and sql_score >= 1:
        rag_score = 0

    # BOTH: needs both SQL and RAG signals simultaneously
    if sql_score >= 1 and rag_score >= 1:
        return "BOTH"

    # Clear ADVISOR winner
    if adv_score >= 2:
        return "ADVISOR"

    scores = {"SQL_ONLY": sql_score, "RAG_ONLY": rag_score, "ADVISOR": adv_score}
    top = max(scores, key=scores.get)
    top_val = scores[top]

    if top_val == 0:
        return "BOTH"

    # If SQL and RAG tie (both > 0), go BOTH
    if sql_score > 0 and rag_score > 0:
        return "BOTH"

    return top


def route(question: str) -> str:
    if api_key_available():
        try:
            result = _route_with_gemini(question)
            logger.info(f"Route (Gemini): {result} for: {question[:60]}")
            return result
        except Exception as e:
            logger.warning(f"Router Gemini call failed: {e}. Using rules.")

    result = _route_with_rules(question)
    logger.info(f"Route (rules): {result} for: {question[:60]}")
    return result
