"""Batch-process all PDFs: extract text, save .txt files, log results."""
import json
import logging
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from config import DOCUMENTS_DIR, EXTRACTED_TEXT_DIR
from src.utils.pdf_extractor import extract_text

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def process_single_pdf(pdf_path: Path) -> dict:
    stem = pdf_path.stem
    out_path = EXTRACTED_TEXT_DIR / f"{stem}.txt"

    if out_path.exists():
        existing = out_path.read_text(encoding="utf-8", errors="replace")
        if existing.strip():
            return {"file": stem, "status": "already_done", "method": "cached", "chars": len(existing)}

    text, method = extract_text(pdf_path)
    status = "success" if method != "failed" else "failed"

    out_path.write_text(text, encoding="utf-8")
    logger.info(f"[{status.upper()}] {stem} via {method} ({len(text)} chars)")
    return {"file": stem, "status": status, "method": method, "chars": len(text)}


def run_extraction(max_workers: int = 4) -> dict:
    EXTRACTED_TEXT_DIR.mkdir(exist_ok=True)
    pdfs = sorted(DOCUMENTS_DIR.glob("*.pdf"))
    logger.info(f"Found {len(pdfs)} PDFs to process")

    results = []
    with ThreadPoolExecutor(max_workers=max_workers) as exe:
        futures = {exe.submit(process_single_pdf, p): p for p in pdfs}
        for future in as_completed(futures):
            results.append(future.result())

    summary = {
        "total": len(results),
        "success": sum(1 for r in results if r["status"] in ("success", "already_done")),
        "failed": sum(1 for r in results if r["status"] == "failed"),
        "by_method": {},
        "details": results,
    }
    for r in results:
        m = r["method"]
        summary["by_method"][m] = summary["by_method"].get(m, 0) + 1

    log_path = EXTRACTED_TEXT_DIR / "extraction_log.json"
    log_path.write_text(json.dumps(summary, indent=2))
    logger.info(f"Extraction complete: {summary['success']}/{summary['total']} succeeded")
    return summary


if __name__ == "__main__":
    run_extraction()
