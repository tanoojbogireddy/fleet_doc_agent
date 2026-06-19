"""Database creation and population from extracted metadata."""
import json
import logging
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import DB_PATH, METADATA_DIR, EXTRACTED_TEXT_DIR

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS trucks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    truck_number TEXT UNIQUE NOT NULL
);
CREATE TABLE IF NOT EXISTS drivers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    driver_name TEXT UNIQUE NOT NULL
);
CREATE TABLE IF NOT EXISTS trailers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trailer_id TEXT UNIQUE NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_file TEXT UNIQUE NOT NULL,
    truck_id INTEGER REFERENCES trucks(id),
    driver_id INTEGER REFERENCES drivers(id),
    trailer_id INTEGER REFERENCES trailers(id),
    document_type TEXT,
    doc_date TEXT,
    summary TEXT,
    raw_text TEXT
);
CREATE TABLE IF NOT EXISTS maintenance_costs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER REFERENCES documents(id),
    cost_amount REAL,
    vendor TEXT,
    cost_date TEXT
);
CREATE TABLE IF NOT EXISTS fuel_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id INTEGER REFERENCES documents(id),
    cost_amount REAL,
    fuel_date TEXT,
    truck_id INTEGER REFERENCES trucks(id)
);
CREATE TABLE IF NOT EXISTS loads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    load_id TEXT NOT NULL,
    sheet_number TEXT,
    origin TEXT,
    destination TEXT,
    equip_type TEXT,
    pu_date TEXT,
    miles INTEGER,
    weight_lbs INTEGER,
    rate REAL,
    rate_per_mile REAL,
    hazmat INTEGER DEFAULT 0,
    source_file TEXT
);
CREATE INDEX IF NOT EXISTS idx_doc_truck ON documents(truck_id);
CREATE INDEX IF NOT EXISTS idx_doc_driver ON documents(driver_id);
CREATE INDEX IF NOT EXISTS idx_doc_date ON documents(doc_date);
CREATE INDEX IF NOT EXISTS idx_doc_type ON documents(document_type);
CREATE INDEX IF NOT EXISTS idx_loads_equip ON loads(equip_type);
CREATE INDEX IF NOT EXISTS idx_loads_date ON loads(pu_date);
"""

# Runtime DB lives in /tmp (fast I/O); fleet.db in project dir is the persisted copy
RUNTIME_DB = Path("/tmp/fleet_runtime.db")


def _get_runtime_db() -> Path:
    """Copy project fleet.db to /tmp on first use for fast I/O."""
    if not RUNTIME_DB.exists() or RUNTIME_DB.stat().st_size == 0:
        import shutil
        if DB_PATH.exists() and DB_PATH.stat().st_size > 0:
            shutil.copy2(DB_PATH, RUNTIME_DB)
        else:
            # Bootstrap from metadata
            populate_database(target=RUNTIME_DB)
    return RUNTIME_DB


def get_connection() -> sqlite3.Connection:
    db = _get_runtime_db()
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


def _upsert(cur, table: str, col: str, val: str):
    if not val:
        return None
    cur.execute(f"INSERT OR IGNORE INTO {table}({col}) VALUES (?)", (val,))
    return cur.execute(f"SELECT id FROM {table} WHERE {col}=?", (val,)).fetchone()[0]


def populate_database(target: Path = None) -> dict:
    db = target or RUNTIME_DB
    if db.exists():
        db.unlink()
    con = sqlite3.connect(db)
    con.executescript(SCHEMA)
    cur = con.cursor()

    inserted = errors = 0
    for mf in sorted(METADATA_DIR.glob("metadata_*.json")):
        try:
            meta = json.loads(mf.read_text())
            sf = meta.get("source_file", mf.stem.replace("metadata_", ""))
            txt_path = EXTRACTED_TEXT_DIR / f"{sf}.txt"
            raw_text = txt_path.read_text(encoding="utf-8", errors="replace")[:50000] if txt_path.exists() else ""

            truck_id = _upsert(cur, "trucks", "truck_number", meta.get("truck_number"))
            driver_id = _upsert(cur, "drivers", "driver_name", meta.get("driver_name"))
            trailer_id = _upsert(cur, "trailers", "trailer_id", meta.get("trailer_id"))

            cur.execute("""INSERT OR IGNORE INTO documents
                (source_file, truck_id, driver_id, trailer_id, document_type, doc_date, summary, raw_text)
                VALUES (?,?,?,?,?,?,?,?)""",
                (sf, truck_id, driver_id, trailer_id,
                 meta.get("document_type"), meta.get("date"), meta.get("summary"), raw_text))
            doc_id = cur.lastrowid
            cost = meta.get("cost_amount")
            dt = meta.get("document_type", "")
            if cost and dt == "maintenance_log":
                cur.execute("INSERT INTO maintenance_costs(document_id,cost_amount,vendor,cost_date) VALUES (?,?,?,?)",
                    (doc_id, cost, meta.get("vendor_company"), meta.get("date")))
            elif cost and dt == "fuel_record":
                cur.execute("INSERT INTO fuel_records(document_id,cost_amount,fuel_date,truck_id) VALUES (?,?,?,?)",
                    (doc_id, cost, meta.get("date"), truck_id))
            inserted += 1
        except Exception as e:
            logger.error(f"Error inserting {mf.name}: {e}")
            errors += 1

    con.commit()

    def q(sql):
        return con.execute(sql).fetchone()[0]

    stats = {
        "inserted": inserted, "errors": errors,
        "trucks": q("SELECT COUNT(*) FROM trucks"),
        "drivers": q("SELECT COUNT(*) FROM drivers"),
        "trailers": q("SELECT COUNT(*) FROM trailers"),
        "documents": q("SELECT COUNT(*) FROM documents"),
        "maintenance_records": q("SELECT COUNT(*) FROM maintenance_costs"),
        "fuel_records": q("SELECT COUNT(*) FROM fuel_records"),
    }
    con.close()

    # Sync back to project dir
    import shutil
    shutil.copy2(db, DB_PATH)

    logger.info(f"DB populated: {stats}")
    return stats


def ingest_loads(load_sheets_dir: Path = None, target: Path = None) -> dict:
    """
    Parse broker load sheet PDFs and insert records into the loads table.
    load_sheets_dir: folder containing broker_load_sheet_*.pdf files.
    target: DB path (defaults to RUNTIME_DB, then syncs to DB_PATH).
    """
    import re
    import PyPDF2

    db = target or _get_runtime_db()
    con = sqlite3.connect(db)
    con.executescript(SCHEMA)  # ensure loads table exists
    cur = con.cursor()

    if load_sheets_dir is None:
        load_sheets_dir = DB_PATH.parent / "load_sheets"

    pdfs = sorted(Path(load_sheets_dir).glob("broker_load_sheet_*.pdf"))
    inserted = skipped = 0

    ROW_RE = re.compile(
        r'(L-\d+)\s+([\w\s,\.]+?)\s+([\w\s,\.]+?)\s+'
        r'(Dry Van|Reefer|Flatbed|Step Deck|Tanker)\s+'
        r'(\d{4}-\d{2}-\d{2})\s+(\d+)\s+([\d,]+)\s+\$([\d,]+)\s+([\d.]+)\s+([A-Za-z-]+)'
    )
    SHEET_RE = re.compile(r'Sheet #(\d+)')

    for pdf_path in pdfs:
        try:
            with open(pdf_path, 'rb') as f:
                reader = PyPDF2.PdfReader(f)
                text = '\n'.join(page.extract_text() or '' for page in reader.pages)

            sheet_match = SHEET_RE.search(text)
            sheet_num = sheet_match.group(1) if sheet_match else pdf_path.stem

            rows = ROW_RE.findall(text)
            for r in rows:
                load_id, origin, dest, equip, pu_date, miles, weight, rate, rpm, req = r
                hazmat = 1 if req.lower() == 'hazmat' else 0
                # Deduplicate: skip if same load_id + sheet already loaded
                exists = cur.execute(
                    "SELECT 1 FROM loads WHERE load_id=? AND sheet_number=?",
                    (load_id, sheet_num)
                ).fetchone()
                if exists:
                    skipped += 1
                    continue
                cur.execute(
                    """INSERT INTO loads
                       (load_id, sheet_number, origin, destination, equip_type,
                        pu_date, miles, weight_lbs, rate, rate_per_mile, hazmat, source_file)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (load_id, sheet_num, origin.strip(), dest.strip(), equip,
                     pu_date, int(miles), int(weight.replace(',', '')),
                     float(rate.replace(',', '')), float(rpm), hazmat, pdf_path.name)
                )
                inserted += 1
        except Exception as e:
            logger.error(f"Error ingesting {pdf_path.name}: {e}")

    con.commit()
    total = cur.execute("SELECT COUNT(*) FROM loads").fetchone()[0]
    con.close()

    import shutil
    shutil.copy2(db, DB_PATH)

    stats = {"inserted": inserted, "skipped": skipped, "total_loads": total}
    logger.info(f"Loads ingested: {stats}")
    return stats
