# Fleet Document Intelligence System

A 4-agent pipeline that processes 197 real fleet PDFs, extracts structured data, and answers questions in plain English.

## Quick Start

```bash
cd fleet-doc-agent
pip install -r requirements.txt

# 1. Add your API key (server-side only — never exposed to browser)
cp .env.example .env
# Edit .env and set FEATHERLESS_API_KEY=your_key_here

# 2. Start the backend + serve the frontend
uvicorn app:app --reload --port 8000

# 3. Open http://localhost:8000 in your browser
```

Without a key the system runs fully offline — no `.env` needed.

### CLI mode (no browser)

```bash
python src/main.py --question "Which trucks have the highest maintenance costs?"
python src/main.py                # interactive loop
python src/main.py --test         # run 20-question test suite
python src/main.py --setup        # re-run full PDF pipeline
```

## Architecture

```
User Question
     │
     ▼
 [Router]  ──────────────────────────────────────────┐
     │                                               │
  SQL_ONLY    RAG_ONLY    ADVISOR    BOTH            │
     │           │           │        │              │
 [Executor]  [Executor]  [Advisor] [Parallel]        │
  SQLite KW   text search  KB lookup SQL+RAG         │
     │           │           │        │              │
     └───────────┴───────────┴────────┘              │
                 │                                   │
            [Answer + Sources]  ◄────────────────────┘
```

### Agent 1 – Entity Linker
Extracts truck number, driver, date, cost, vendor, and document type from each PDF using targeted regex patterns (with Claude fallback when API key is set).

### Agent 2 – Router
Rule-based keyword scorer routes queries to one of four paths. Achieves **100% accuracy** on the 20-question test suite.

| Route | When used | Example |
|-------|-----------|---------|
| SQL_ONLY | Aggregations, counts, costs | "How much did I spend on maintenance?" |
| RAG_ONLY | Document retrieval/search | "Show me the bill of sale for Truck 6" |
| ADVISOR | Compliance/regulatory | "What does IFTA require?" |
| BOTH | Analysis needing both | "High-cost trucks with their logs" |

### Agent 3 – Executor
- **SQL path**: Generates and runs SQLite queries against structured tables
- **RAG path**: Keyword-scores all 197 extracted text files, returns top-5 matches
- **BOTH path**: Runs SQL and RAG in parallel threads, synthesises with Claude

### Agent 4 – Advisor
Answers FMCSA/DOT/IFTA/CDL compliance questions from a built-in knowledge base covering registration, insurance, HOS, maintenance records, and fuel tax.

## Data

| Item | Count |
|------|-------|
| PDFs processed | 197 |
| Unique trucks | 20 (Units 6–88) |
| Unique drivers | 20 |
| Document types | bill_of_sale, maintenance_log, registration, tax_form, title, insurance, cdl_license, fuel_record, lease |
| Total maintenance spend | $92,197 |
| Broker load sheets ingested | 6 (sheets 007–012) |
| Market loads in DB | 1,200 |
| Market loads total value | $2,427,525 |
| Avg market $/mi | $2.53 |

### Market Rate Benchmarks (broker load data)

| Equipment Type | Loads | Avg Rate | Avg $/mi | Max Rate |
|---------------|-------|----------|----------|---------|
| Step Deck | 101 | $2,518 | $2.96/mi | $6,675 |
| Flatbed | 244 | $2,405 | $2.80/mi | $7,775 |
| Reefer | 254 | $2,084 | $2.64/mi | $6,025 |
| Dry Van | 601 | $1,759 | $2.31/mi | $6,475 |

## File Structure

```
fleet-doc-agent/
├── documents/          # 197 source PDFs
├── load_sheets/        # Broker load sheet PDFs (007–012)
├── extracted_text/     # 197 .txt files (PyPDF2 + OCR)
├── metadata/           # 197 metadata_*.json files
├── src/
│   ├── main.py         # Orchestrator + CLI
│   ├── database.py     # Schema + population
│   ├── agents/
│   │   ├── entity_linker.py
│   │   ├── router.py
│   │   ├── executor.py
│   │   └── advisor.py
│   └── utils/
│       ├── pdf_extractor.py
│       └── data_loader.py
├── fleet.db            # SQLite database (trucks, docs, maintenance, fuel, loads)
├── config.py
├── requirements.txt
├── RESULTS.md          # Full test report
└── README.md
```
<img width="1280" height="800" alt="Screenshot 2026-06-19 at 1 03 28 PM" src="https://github.com/user-attachments/assets/7b418576-bafc-4677-91c7-d9c9dbae7168" />




