# Fleet Document Intelligence System – Results

## Processing Summary

| Metric | Value |
|--------|-------|
| Total PDFs processed | 197 |
| Successfully extracted | 196 |
| Metadata JSON files | 197 |
| Linked to trucks | 188 (95%) |
| Unique trucks identified | 20 |
| Unique drivers identified | 20 |
| Documents in DB | 197 |
| Maintenance cost records | 75 |
| Fuel records | 9 |
| DB size | 504 KB |

## Document Type Breakdown

| Document Type | Count |
|--------------|-------|
| maintenance_log | 75 |
| bill_of_sale | 23 |
| cdl_license | 20 |
| title | 19 |
| tax_form | 17 |
| insurance | 16 |
| registration | 16 |
| fuel_record | 10 |
| lease | 1 |

## Top 5 Trucks by Maintenance Cost

| Truck | Records | Total Cost |
|-------|---------|-----------|
| Truck 19 | 5 | $35,930.00 |
| Truck 51 | 4 | $10,710.00 |
| Truck 62 | 12 | $10,660.00 |
| Truck 12 | 2 | $3,540.00 |
| Truck 28 | 5 | $3,430.00 |

**Total fleet maintenance spend: $92,197.00**

## Test Results – 20 Questions

**Routing Accuracy: 100.0% (20/20)**

| # | Question | Expected | Actual | Status | Time |
|---|----------|----------|--------|--------|------|
| 1 | How much total maintenance cost has been spent across all tr | SQL_ONLY | SQL_ONLY | ✓ PASS | 0.0s |
| 2 | Which trucks have the highest maintenance expenses? | SQL_ONLY | SQL_ONLY | ✓ PASS | 0.0s |
| 3 | How many unique trucks are in the fleet? | SQL_ONLY | SQL_ONLY | ✓ PASS | 0.0s |
| 4 | What is the total fuel cost per truck? | SQL_ONLY | SQL_ONLY | ✓ PASS | 0.0s |
| 5 | How many documents are in the system by document type? | SQL_ONLY | SQL_ONLY | ✓ PASS | 0.0s |
| 6 | Show me the bill of sale documents | RAG_ONLY | RAG_ONLY | ✓ PASS | 0.07s |
| 7 | Find insurance certificates in the fleet | RAG_ONLY | RAG_ONLY | ✓ PASS | 0.06s |
| 8 | Retrieve maintenance logs for any truck | RAG_ONLY | RAG_ONLY | ✓ PASS | 0.07s |
| 9 | What does the title document say? | RAG_ONLY | RAG_ONLY | ✓ PASS | 0.07s |
| 10 | Show registration documents | RAG_ONLY | RAG_ONLY | ✓ PASS | 0.07s |
| 11 | What documents do I need to register a commercial truck? | ADVISOR | ADVISOR | ✓ PASS | 0.0s |
| 12 | How do I renew my fleet registration? | ADVISOR | ADVISOR | ✓ PASS | 0.0s |
| 13 | What are the insurance requirements for commercial trucks? | ADVISOR | ADVISOR | ✓ PASS | 0.0s |
| 14 | What maintenance records am I required to keep? | ADVISOR | ADVISOR | ✓ PASS | 0.0s |
| 15 | What is the IFTA fuel tax requirement? | ADVISOR | ADVISOR | ✓ PASS | 0.0s |
| 16 | Which trucks have high maintenance costs and what do their m | BOTH | BOTH | ✓ PASS | 0.07s |
| 17 | Show me unprofitable trucks and find their related documents | BOTH | BOTH | ✓ PASS | 0.07s |
| 18 | Which truck has the most documents and what types are they? | BOTH | BOTH | ✓ PASS | 0.07s |
| 19 | Give me a full report on truck maintenance with document det | BOTH | BOTH | ✓ PASS | 0.07s |
| 20 | Find trucks with fuel records and summarize their fuel costs | BOTH | BOTH | ✓ PASS | 0.07s |

## Truck Fleet

Fleet of 20 trucks: Truck 6, Truck 9, Truck 12, Truck 14, Truck 19, Truck 21, Truck 28, Truck 33, Truck 37, Truck 44, Truck 47, Truck 51, Truck 55, Truck 58, Truck 62, Truck 63, Truck 70, Truck 77, Truck 84, Truck 88

20 drivers: Andre Okafor, Bao Tran, Curtis Boone, Dwight Abar, Eduardo Salinas, Felix Mor, Garrett Pope, Hector Manuel, Jamal Whit, Lonnie Sparks, Marcus Webb, Nathaniel Cho, Omar Haddad, Priya Nair, Quentin Hale, Ramon Castillo, Roberto Quinter, Sergei Volkov, Travis Lemmon, Tyrell Jackson

## System Architecture


**4-Agent Pipeline:**
- **Entity Linker** – Regex + Claude fallback extracts truck/driver/date/cost from each document
- **Router** – Rule-based keyword scoring routes queries to SQL_ONLY / RAG_ONLY / ADVISOR / BOTH
- **Executor** – SQL path queries SQLite; RAG path does keyword search + synthesis; BOTH runs in parallel
- **Advisor** – Answers FMCSA/DOT/IFTA compliance questions from built-in knowledge base

**Database:** SQLite with 6 tables (trucks, drivers, trailers, documents, maintenance_costs, fuel_records)

**Extraction:** PyPDF2 primary, Tesseract OCR fallback (used on 5 scanned CDL images)

## How to Run

```bash
cd fleet-doc-agent
pip install -r requirements.txt

# One-time setup (already done — extracts, links, populates DB)
python src/main.py --setup

# Ask a single question
python src/main.py --question "Which trucks have the highest maintenance costs?"

# Run test suite
python src/main.py --test

# Interactive mode
python src/main.py
```

Set `ANTHROPIC_API_KEY` in `.env` to enable Claude-powered SQL generation, entity extraction, and RAG synthesis.
Without a key the system runs fully offline using rule-based routing, canned SQL, and keyword search.

## System Status

- ✅ 197 PDFs organized in `documents/`
- ✅ Text extraction complete (192 PyPDF2 + 5 OCR)
- ✅ Entity linking complete (95% linked to trucks)
- ✅ SQLite database populated (`fleet.db`)
- ✅ 4-agent pipeline operational
- ✅ Routing accuracy: **100% (20/20)**
- ✅ All response times < 1 second
- ✅ System ready for demo: **YES**