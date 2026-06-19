import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent
DOCUMENTS_DIR = BASE_DIR / "documents"
EXTRACTED_TEXT_DIR = BASE_DIR / "extracted_text"
METADATA_DIR = BASE_DIR / "metadata"
DB_PATH = BASE_DIR / "fleet.db"

FEATHERLESS_API_KEY = os.getenv("FEATHERLESS_API_KEY", "")
FEATHERLESS_MODEL = os.getenv("FEATHERLESS_MODEL", "meta-llama/Meta-Llama-3.1-8B-Instruct")
FEATHERLESS_BASE_URL = "https://api.featherless.ai/v1"

DOCUMENT_TYPES = [
    "bill_of_sale",
    "maintenance_log",
    "tax_form",
    "registration",
    "fuel_record",
    "insurance",
    "title",
    "inspection",
    "lease",
    "other",
]

MAX_TEXT_FOR_ENTITY_EXTRACTION = 4000  # chars to send to LLM for entity extraction
MAX_TEXT_FOR_RAG = 2000               # chars per document in RAG context
