"""Agent 4 – Advisor: answers regulatory/compliance questions from a built-in knowledge base."""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from src.utils.gemini_client import call_gemini, api_key_available

logger = logging.getLogger(__name__)

KNOWLEDGE_BASE = """
## Fleet Regulatory & Compliance Knowledge Base

### Vehicle Registration
- Commercial trucks must be registered annually with the state DMV.
- Required documents: title, proof of insurance, odometer reading, payment of fees.
- Apportioned registration (IRP) required for vehicles operating in multiple states.
- Renewal typically due 60 days before expiration; late fees apply.

### Insurance Requirements (Federal – FMCSA)
- Minimum liability insurance: $750,000 for general freight; $1M for hazmat; $5M for certain hazmat.
- Form MCS-90 endorsement required on insurance policy.
- Cargo insurance typically $100,000 minimum.
- Keep insurance certificates in vehicle cab at all times.

### Title & Bill of Sale
- Title must be held free-and-clear or with lienholder noted.
- Bill of sale needed for any vehicle purchase; must include VIN, price, buyer/seller info.
- Title transfer typically within 30 days of purchase.

### DOT / FMCSA Requirements
- USDOT number required for interstate commerce.
- Motor Carrier (MC) number required if transporting goods for hire.
- Hours of Service (HOS) logs required (ELD mandate for most carriers).
- Annual vehicle inspection (DOT inspection) required; keep inspection report 12 months.

### Maintenance Records
- FMCSA requires maintenance records be kept for the life of the vehicle + 1 year after disposal.
- Records must include: date, nature of work, parts used, odometer reading, who performed work.
- Pre/post-trip inspections must be documented daily.

### Fuel Tax (IFTA)
- International Fuel Tax Agreement (IFTA) license required for vehicles >26,000 lbs operating in 2+ jurisdictions.
- Quarterly fuel tax returns required.
- Keep fuel receipts showing date, location, gallons, vehicle number.

### Driver Requirements
- Commercial Driver's License (CDL) required for vehicles >26,001 lbs GVWR or placarded hazmat.
- Medical certificate (DOT physical) required every 24 months.
- Driver qualification file must include: application, MVR, road test, medical cert.

### Safety & Inspection
- Annual DOT inspection required; must be performed by certified inspector.
- Failed inspections result in out-of-service orders.
- Keep completed driver vehicle inspection reports (DVIR) for 3 months.
"""

ADVISOR_PROMPT = """You are an expert fleet compliance advisor. Answer the question below using the knowledge base provided.
Be specific and practical. If the answer isn't in the knowledge base, say so clearly.
Always end with: "Sources: Built-in Fleet Compliance Knowledge Base"

Knowledge Base:
{kb}

Question: {question}

Answer:"""


def advise(question: str) -> str:
    if api_key_available():
        try:
            return call_gemini(ADVISOR_PROMPT.format(kb=KNOWLEDGE_BASE, question=question), max_tokens=512)
        except Exception as e:
            logger.warning(f"Advisor Featherless call failed: {e}. Using keyword search.")

    # Fallback: keyword match
    q = question.lower()
    sections = KNOWLEDGE_BASE.split("###")
    relevant = [s for s in sections if any(w in s.lower() for w in q.split() if len(w) > 3)]
    if relevant:
        return "\n\n".join(relevant[:2]).strip() + "\n\nSources: Built-in Fleet Compliance Knowledge Base"
    return "I could not find specific compliance information for that question. Please consult an FMCSA compliance specialist.\n\nSources: Built-in Fleet Compliance Knowledge Base"
