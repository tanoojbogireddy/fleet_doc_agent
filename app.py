"""
FleetMind – FastAPI Backend
Exposes the 4-agent pipeline via REST endpoints.
API key is loaded from .env server-side — never exposed to the browser.

Run:
    pip install fastapi uvicorn
    uvicorn app:app --reload --port 8000
"""
import sys
import time
from pathlib import Path
from dotenv import load_dotenv

# Explicitly load .env from the same folder as app.py — works regardless of where uvicorn is launched from
load_dotenv(Path(__file__).parent / ".env", override=True)

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).parent))

app = FastAPI(title="FleetMind", version="1.0.0")

# Allow the HTML frontend (served from same origin) to call the API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# Serve static files (frontend)
static_dir = Path(__file__).parent / "static"
static_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")


# ── Request / Response models ────────────────────────────────────────────────

class AskRequest(BaseModel):
    question: str


class AskResponse(BaseModel):
    question: str
    answer: str
    route: str
    sources: list[str]
    elapsed_seconds: float
    mode: str


class StatusResponse(BaseModel):
    status: str
    trucks: int
    drivers: int
    documents: int
    maintenance_records: int
    fuel_records: int
    market_loads: int
    total_maintenance_spend: float
    total_market_value: float
    mode: str


# ── Routes ───────────────────────────────────────────────────────────────────

@app.get("/")
def serve_frontend():
    """Serve the HTML frontend."""
    index = static_dir / "index.html"
    if index.exists():
        return FileResponse(index)
    return {"message": "FleetMind API is running. Place index.html in static/."}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest):
    """Ask a question — routes through the 4-agent pipeline."""
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    try:
        from src.agents.orchestrator import ask as agent_ask
        t0 = time.time()
        result = agent_ask(req.question)
        elapsed = round(time.time() - t0, 2)

        return AskResponse(
            question=req.question,
            answer=result.get("output", "No answer returned."),
            route=result.get("route", result.get("mode", "unknown")),
            sources=result.get("sources", []),
            elapsed_seconds=elapsed,
            mode=result.get("mode", "offline"),
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Agent error: {str(e)}")


@app.get("/status", response_model=StatusResponse)
def status():
    """Return fleet DB stats — used by the frontend dashboard."""
    try:
        from src.database import get_connection
        from config import FEATHERLESS_API_KEY, FEATHERLESS_MODEL

        con = get_connection()

        def q(sql):
            return con.execute(sql).fetchone()[0] or 0

        stats = StatusResponse(
            status="ok",
            trucks=q("SELECT COUNT(*) FROM trucks"),
            drivers=q("SELECT COUNT(*) FROM drivers"),
            documents=q("SELECT COUNT(*) FROM documents"),
            maintenance_records=q("SELECT COUNT(*) FROM maintenance_costs"),
            fuel_records=q("SELECT COUNT(*) FROM fuel_records"),
            market_loads=q("SELECT COUNT(*) FROM loads"),
            total_maintenance_spend=q("SELECT ROUND(SUM(cost_amount),2) FROM maintenance_costs"),
            total_market_value=q("SELECT ROUND(SUM(rate),2) FROM loads"),
            # Tell frontend "AI-powered" or "offline" — never expose key/model name
            mode="ai-powered" if FEATHERLESS_API_KEY else "offline",
        )
        con.close()
        return stats
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/ingest-loads")
def ingest_loads():
    """Ingest any new broker load sheet PDFs from the load_sheets/ folder."""
    try:
        from src.database import ingest_loads as _ingest
        result = _ingest()
        return {"success": True, **result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
def health():
    return {"status": "ok"}
