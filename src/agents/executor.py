"""Agent 3 – Executor: SQL path, RAG path, or BOTH."""
import logging
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from config import DB_PATH, EXTRACTED_TEXT_DIR, MAX_TEXT_FOR_RAG
from src.database import get_connection
from src.utils.gemini_client import call_gemini, api_key_available

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────
# SQL PATH
# ──────────────────────────────────────────────
SQL_GEN_PROMPT = """You are a SQL expert for a fleet management SQLite database.

Schema:
  trucks(id, truck_number TEXT UNIQUE)
  drivers(id, driver_name TEXT UNIQUE)
  trailers(id, trailer_id TEXT UNIQUE)
  documents(id, source_file TEXT, truck_id INT, driver_id INT, trailer_id INT,
            document_type TEXT, doc_date TEXT, summary TEXT, raw_text TEXT)
  maintenance_costs(id, document_id INT, cost_amount REAL, vendor TEXT, cost_date TEXT)
  fuel_records(id, document_id INT, cost_amount REAL, fuel_date TEXT)
  loads(id, load_id TEXT, sheet_number TEXT, origin TEXT, destination TEXT,
        equip_type TEXT, pu_date TEXT, miles INT, weight_lbs INT,
        rate REAL, rate_per_mile REAL, hazmat INT, source_file TEXT)

The loads table contains broker market rate data: available loads from broker load sheets.
Use it for revenue/rate/profitability queries. equip_type values: 'Dry Van','Reefer','Flatbed','Step Deck'.

Generate ONE SQLite query (no explanation) to answer:
{question}

Return ONLY the SQL statement."""

def _generate_sql(question: str) -> str:
    if not api_key_available():
        raise RuntimeError("No API key for SQL generation")
    sql = call_gemini(SQL_GEN_PROMPT.format(question=question), max_tokens=256)
    sql = re.sub(r"^```(?:sql)?", "", sql).rstrip("```").strip()
    return sql


def run_sql(question: str) -> dict:
    try:
        sql = _generate_sql(question)
    except Exception as e:
        # fallback: simple keyword-based canned queries
        sql = _canned_sql(question)

    logger.info(f"Running SQL: {sql}")
    try:
        con = get_connection()
        cur = con.execute(sql)
        rows = [dict(r) for r in cur.fetchall()]
        con.close()
        return {"sql": sql, "rows": rows, "count": len(rows)}
    except Exception as e:
        logger.error(f"SQL execution error: {e}")
        return {"sql": sql, "rows": [], "error": str(e)}


def _canned_sql(question: str) -> str:
    q = question.lower()
    # Revenue / loads queries
    if any(w in q for w in ("rate", "revenue", "$/mi", "rate per mile", "load rate")):
        if any(w in q for w in ("equipment", "equip", "type", "category")):
            return ("SELECT equip_type, COUNT(*) AS loads, ROUND(AVG(rate),2) AS avg_rate, "
                    "ROUND(AVG(rate_per_mile),2) AS avg_rpm, ROUND(MIN(rate),2) AS min_rate, "
                    "ROUND(MAX(rate),2) AS max_rate FROM loads GROUP BY equip_type ORDER BY avg_rate DESC")
        return ("SELECT equip_type, COUNT(*) AS loads, ROUND(AVG(rate),2) AS avg_rate, "
                "ROUND(AVG(rate_per_mile),2) AS avg_rpm FROM loads GROUP BY equip_type ORDER BY avg_rate DESC")
    if "profitab" in q or ("profit" in q and "loss" not in q):
        return ("SELECT equip_type, COUNT(*) AS loads, ROUND(SUM(rate),2) AS total_revenue, "
                "ROUND(AVG(rate),2) AS avg_rate, ROUND(AVG(rate_per_mile),2) AS avg_rpm "
                "FROM loads GROUP BY equip_type ORDER BY total_revenue DESC")
    # Equipment-specific load queries (must come before generic load count)
    if "reefer" in q:
        return ("SELECT COUNT(*) AS loads, ROUND(AVG(rate),2) AS avg_rate, "
                "ROUND(AVG(rate_per_mile),2) AS avg_rpm, ROUND(MAX(rate),2) AS max_rate "
                "FROM loads WHERE equip_type='Reefer'")
    if "flatbed" in q:
        return ("SELECT COUNT(*) AS loads, ROUND(AVG(rate),2) AS avg_rate, "
                "ROUND(AVG(rate_per_mile),2) AS avg_rpm FROM loads WHERE equip_type='Flatbed'")
    if "dry van" in q or "dry_van" in q:
        return ("SELECT COUNT(*) AS loads, ROUND(AVG(rate),2) AS avg_rate, "
                "ROUND(AVG(rate_per_mile),2) AS avg_rpm FROM loads WHERE equip_type='Dry Van'")
    if "step deck" in q:
        return ("SELECT COUNT(*) AS loads, ROUND(AVG(rate),2) AS avg_rate, "
                "ROUND(AVG(rate_per_mile),2) AS avg_rpm FROM loads WHERE equip_type='Step Deck'")
    if "hazmat" in q:
        return ("SELECT COUNT(*) AS hazmat_loads, ROUND(AVG(rate),2) AS avg_rate, "
                "ROUND(AVG(rate_per_mile),2) AS avg_rpm FROM loads WHERE hazmat=1")
    if any(w in q for w in ("highest", "top", "best")) and any(w in q for w in ("load", "rate", "pay")):
        return ("SELECT load_id, origin, destination, equip_type, miles, rate, rate_per_mile "
                "FROM loads ORDER BY rate DESC LIMIT 10")
    if "load" in q and ("destination" in q or "lane" in q or "route" in q):
        return ("SELECT origin, destination, COUNT(*) AS loads, ROUND(AVG(rate),2) AS avg_rate "
                "FROM loads GROUP BY origin, destination ORDER BY loads DESC LIMIT 20")
    if "load" in q and ("count" in q or "how many" in q):
        return "SELECT COUNT(*) AS total_loads, COUNT(DISTINCT equip_type) AS equip_types FROM loads"
    if "maintenance" in q and ("total" in q or "cost" in q or "spend" in q):
        return ("SELECT t.truck_number, SUM(mc.cost_amount) AS total_maintenance "
                "FROM maintenance_costs mc JOIN documents d ON mc.document_id=d.id "
                "JOIN trucks t ON d.truck_id=t.id GROUP BY t.truck_number ORDER BY total_maintenance DESC")
    if "fuel" in q and ("total" in q or "cost" in q):
        return ("SELECT t.truck_number, SUM(fr.cost_amount) AS total_fuel "
                "FROM fuel_records fr JOIN documents d ON fr.document_id=d.id "
                "JOIN trucks t ON d.truck_id=t.id GROUP BY t.truck_number ORDER BY total_fuel DESC")
    if "truck" in q and "count" in q:
        return "SELECT COUNT(*) AS truck_count FROM trucks"
    if "document" in q and "type" in q:
        return "SELECT document_type, COUNT(*) AS count FROM documents GROUP BY document_type ORDER BY count DESC"
    return ("SELECT t.truck_number, COUNT(d.id) AS doc_count "
            "FROM documents d JOIN trucks t ON d.truck_id=t.id "
            "GROUP BY t.truck_number ORDER BY doc_count DESC")


# ──────────────────────────────────────────────
# RAG PATH
# ──────────────────────────────────────────────
RAG_SYNTHESIS_PROMPT = """You are a fleet document assistant. Answer the question using ONLY the provided document excerpts.
Cite each document you use as [source_file].

Question: {question}

Documents:
{context}

Answer:"""


def _keyword_search(question: str, top_k: int = 5) -> list[dict]:
    """Simple TF-style keyword search over extracted text files."""
    words = set(re.findall(r"\w+", question.lower())) - {"the", "a", "an", "is", "of", "for", "in", "to"}
    scores = []
    txt_files = sorted(EXTRACTED_TEXT_DIR.glob("*.txt"))
    for f in txt_files:
        if f.name == "extraction_log.json":
            continue
        text = f.read_text(encoding="utf-8", errors="replace").lower()
        score = sum(1 for w in words if w in text)
        if score > 0:
            scores.append((score, f))
    scores.sort(reverse=True)
    results = []
    for score, f in scores[:top_k]:
        full_text = f.read_text(encoding="utf-8", errors="replace")
        results.append({"source_file": f.stem, "text": full_text[:MAX_TEXT_FOR_RAG], "score": score})
    return results


def run_rag(question: str) -> dict:
    docs = _keyword_search(question)
    if not docs:
        return {"answer": "No matching documents found.", "sources": []}

    context = "\n\n---\n\n".join(
        f"[{d['source_file']}]\n{d['text']}" for d in docs
    )

    if api_key_available():
        try:
            answer = call_gemini(RAG_SYNTHESIS_PROMPT.format(question=question, context=context), max_tokens=1024)
        except Exception as e:
            logger.warning(f"RAG synthesis failed: {e}")
            answer = "Top matching documents:\n" + "\n".join(f"- {d['source_file']}" for d in docs)
    else:
        answer = "Top matching documents:\n" + "\n".join(f"- {d['source_file']}" for d in docs)

    return {"answer": answer, "sources": [d["source_file"] for d in docs]}


# ──────────────────────────────────────────────
# BOTH PATH
# ──────────────────────────────────────────────
def run_both(question: str) -> dict:
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=2) as exe:
        sql_future = exe.submit(run_sql, question)
        rag_future = exe.submit(run_rag, question)
        sql_result = sql_future.result()
        rag_result = rag_future.result()

    # Synthesise
    if api_key_available():
        try:
            sql_summary = json_safe(sql_result.get("rows", []))
            rag_answer = rag_result.get("answer", "")
            prompt = (
                f"Question: {question}\n\n"
                f"Structured data from database:\n{sql_summary}\n\n"
                f"Document excerpts:\n{rag_answer}\n\n"
                "Provide a comprehensive answer combining both sources. Cite document names where used."
            )
            combined = call_gemini(prompt, max_tokens=1024)
        except Exception:
            combined = f"SQL rows: {sql_result.get('rows')}\n\nDocument answer: {rag_result.get('answer')}"
    else:
        combined = f"SQL rows: {sql_result.get('rows')}\n\nDocument answer: {rag_result.get('answer')}"

    return {
        "answer": combined,
        "sql_result": sql_result,
        "rag_result": rag_result,
        "sources": rag_result.get("sources", []),
    }


def json_safe(obj: Any) -> str:
    import json
    try:
        return json.dumps(obj, indent=2)[:2000]
    except Exception:
        return str(obj)[:2000]
