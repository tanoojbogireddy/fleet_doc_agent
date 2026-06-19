"""Agent 1 – Entity Linker: extracts structured metadata from raw document text."""
import json
import logging
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from config import MAX_TEXT_FOR_ENTITY_EXTRACTION, METADATA_DIR, EXTRACTED_TEXT_DIR
from src.utils.gemini_client import call_gemini, api_key_available

logger = logging.getLogger(__name__)

ENTITY_PROMPT = """You are a fleet document parser. Extract structured information from this trucking document.

Return ONLY valid JSON with these keys (use null if not found):
{
  "truck_number": "string or null",       // e.g. "6", "84", "Unit 12"
  "trailer_id": "string or null",         // e.g. "T-22", "T-45"
  "driver_name": "string or null",        // full name
  "date": "YYYY-MM-DD or null",
  "cost_amount": "float or null",         // dollar amount if present
  "vendor_company": "string or null",
  "document_type": "one of: bill_of_sale|maintenance_log|tax_form|registration|fuel_record|insurance|title|inspection|lease|other",
  "summary": "1-2 sentence description of this document"
}

DOCUMENT TEXT:
{text}
"""


def _call_gemini(text: str) -> dict:
    snippet = text[:MAX_TEXT_FOR_ENTITY_EXTRACTION]
    raw = call_gemini(ENTITY_PROMPT.format(text=snippet), max_tokens=512)
    raw = re.sub(r"^```(?:json)?", "", raw).rstrip("```").strip()
    return json.loads(raw)


def _regex_fallback(text: str) -> dict:
    """Best-effort regex extraction when Claude is unavailable."""
    truck = None
    trailer = None
    driver = None
    date = None
    cost = None

    m = re.search(r"(?:truck|unit|fleet unit)\s*[#:]?\s*(\w+)", text, re.I)
    if m:
        truck = m.group(1)

    m = re.search(r"(?:trailer|trailer id)[:\s]+([A-Z]-?\d+)", text, re.I)
    if m:
        trailer = m.group(1)

    m = re.search(r"(?:driver|operator)[:\s]+([A-Z][a-z]+\s+[A-Z][a-z]+)", text, re.I)
    if m:
        driver = m.group(1)

    m = re.search(r"(\d{4}-\d{2}-\d{2})", text)
    if m:
        date = m.group(1)

    m = re.search(r"\$\s*([\d,]+(?:\.\d{2})?)", text)
    if m:
        try:
            cost = float(m.group(1).replace(",", ""))
        except ValueError:
            pass

    # crude doc type
    doc_type = "other"
    lower = text.lower()
    for t in ["bill of sale", "maintenance", "tax", "registration", "fuel", "insurance", "title", "inspection", "lease"]:
        if t in lower:
            doc_type = t.replace(" ", "_").replace("bill_of_sale", "bill_of_sale")
            break
    if "bill" in lower and "sale" in lower:
        doc_type = "bill_of_sale"

    return {
        "truck_number": truck,
        "trailer_id": trailer,
        "driver_name": driver,
        "date": date,
        "cost_amount": cost,
        "vendor_company": None,
        "document_type": doc_type,
        "summary": "Extracted via regex fallback",
    }


def extract_entities(filename_stem: str, text: str) -> dict:
    """Return entity dict for a given document."""
    if not text.strip():
        return {
            "truck_number": None, "trailer_id": None, "driver_name": None,
            "date": None, "cost_amount": None, "vendor_company": None,
            "document_type": "other", "summary": "Empty document",
        }

    if api_key_available():
        try:
            return _call_gemini(text)
        except Exception as e:
            logger.warning(f"Gemini entity extraction failed for {filename_stem}: {e}. Using regex.")

    return _regex_fallback(text)


def process_all_documents() -> list:
    METADATA_DIR.mkdir(exist_ok=True)
    txt_files = sorted(EXTRACTED_TEXT_DIR.glob("*.txt"))
    txt_files = [f for f in txt_files if f.name != "extraction_log.json"]

    results = []
    for txt_path in txt_files:
        meta_path = METADATA_DIR / f"metadata_{txt_path.stem}.json"
        if meta_path.exists():
            existing = json.loads(meta_path.read_text())
            results.append(existing)
            continue

        text = txt_path.read_text(encoding="utf-8", errors="replace")
        entities = extract_entities(txt_path.stem, text)
        entities["source_file"] = txt_path.stem
        meta_path.write_text(json.dumps(entities, indent=2))
        results.append(entities)
        logger.info(f"Linked {txt_path.stem} → truck={entities.get('truck_number')} type={entities.get('document_type')}")

    return results
