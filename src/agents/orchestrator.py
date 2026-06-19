"""
LangChain AgentExecutor orchestrator.

Wraps the 4 fleet agents as LangChain Tools and lets an LLM plan
multi-step answers — including handling multiple questions in one query.

LLM provider: Featherless.ai (OpenAI-compatible, no OpenAI key needed)
"""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from config import FEATHERLESS_API_KEY, FEATHERLESS_MODEL, FEATHERLESS_BASE_URL

logger = logging.getLogger(__name__)

# ── Prompt ──────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are a fleet document intelligence assistant for a trucking company.
You have access to:
- 197 real fleet documents: bills of sale, maintenance invoices, fuel records, registrations, \
tax forms, titles, insurance cards, and CDL licenses.
- 1,200 broker market load records: rates, lanes, equipment types, miles, and $/mi benchmarks.

You have four tools available. Use as many as needed to fully answer the question.
If the user asks multiple questions, answer ALL of them by calling the right tools in sequence.
Always cite your sources (document names or SQL queries) at the end of your answer.
Never guess or hallucinate — only state what the tools return.

Tools available:
- sql_query: for costs, totals, counts, rankings, profitability, market rates, load data — anything numerical
- document_search: to find and read specific documents or their contents
- compliance_advisor: for regulatory questions — DOT, FMCSA, IFTA, registration, insurance rules
- entity_summary: to list trucks, drivers, document types, and market load rate benchmarks

Answer in plain English. Be concise and factual."""

REACT_PROMPT_TEMPLATE = """You are a fleet document intelligence assistant.

{system}

You have access to the following tools:

{tools}

Use the following format:

Question: the input question you must answer
Thought: think about what tools to use and in what order
Action: the action to take, must be one of [{tool_names}]
Action Input: the input to the action
Observation: the result of the action
... (repeat Thought/Action/Action Input/Observation as needed)
Thought: I now have enough information to answer
Final Answer: the complete answer with sources cited

Begin!

Previous conversation:
{chat_history}

Question: {input}
Thought: {agent_scratchpad}"""


# ── Tool wrappers ────────────────────────────────────────────────────────────

def _sql_tool(query: str) -> str:
    from src.agents.executor import run_sql
    result = run_sql(query)
    rows = result.get("rows", [])
    sql = result.get("sql", "")
    if not rows:
        return f"No results found.\nSQL used: {sql}"
    lines = [f"Found {len(rows)} result(s):"]
    for row in rows[:20]:
        lines.append("  " + " | ".join(f"{k}: {v}" for k, v in row.items()))
    if len(rows) > 20:
        lines.append(f"  ... and {len(rows) - 20} more rows")
    lines.append(f"\nSQL used: {sql}")
    return "\n".join(lines)


def _rag_tool(query: str) -> str:
    from src.agents.executor import run_rag
    result = run_rag(query)
    answer = result.get("answer", "No documents found.")
    sources = result.get("sources", [])
    if sources:
        answer += f"\n\nSources: {', '.join(sources)}"
    return answer


def _advisor_tool(query: str) -> str:
    from src.agents.advisor import advise
    return advise(query)


def _entity_summary_tool(query: str) -> str:
    """Return a summary of trucks, drivers, document types, and market load rates."""
    from src.database import get_connection
    try:
        con = get_connection()
        trucks = [r[0] for r in con.execute(
            "SELECT truck_number FROM trucks ORDER BY CAST(truck_number AS INTEGER)").fetchall()]
        drivers = [r[0] for r in con.execute(
            "SELECT driver_name FROM drivers ORDER BY driver_name").fetchall()]
        doc_types = con.execute(
            "SELECT document_type, COUNT(*) c FROM documents GROUP BY document_type ORDER BY c DESC"
        ).fetchall()
        total_maint = con.execute(
            "SELECT ROUND(SUM(cost_amount),2) FROM maintenance_costs").fetchone()[0]
        load_count = con.execute("SELECT COUNT(*) FROM loads").fetchone()[0]
        load_stats = con.execute(
            "SELECT equip_type, COUNT(*) c, ROUND(AVG(rate),2) avg_rate, "
            "ROUND(AVG(rate_per_mile),2) avg_rpm FROM loads GROUP BY equip_type ORDER BY c DESC"
        ).fetchall() if load_count else []
        con.close()
        lines = [
            f"Fleet has {len(trucks)} trucks: {', '.join('Truck ' + t for t in trucks)}",
            f"Drivers ({len(drivers)}): {', '.join(drivers)}",
            f"Document types: {', '.join(f'{dt} ({c})' for dt, c in doc_types)}",
            f"Total maintenance spend on record: ${total_maint:,.2f}",
        ]
        if load_stats:
            lines.append(f"\nMarket load data ({load_count:,} loads from broker sheets):")
            for equip, cnt, avg_rate, avg_rpm in load_stats:
                lines.append(f"  {equip}: {cnt} loads | avg ${avg_rate:,.2f}/load | avg ${avg_rpm}/mi")
        return "\n".join(lines)
    except Exception as e:
        return f"Could not retrieve fleet summary: {e}"


# ── Build LangChain agent ────────────────────────────────────────────────────

def build_agent():
    """Build and return the LangChain AgentExecutor (with Featherless as LLM)."""
    from langchain_openai import ChatOpenAI
    from langchain.agents import AgentExecutor, create_react_agent
    from langchain.tools import Tool
    from langchain.memory import ConversationBufferMemory
    from langchain.prompts import PromptTemplate

    llm = ChatOpenAI(
        api_key=FEATHERLESS_API_KEY,
        base_url=FEATHERLESS_BASE_URL,
        model=FEATHERLESS_MODEL,
        temperature=0.1,
        max_tokens=1024,
    )

    tools = [
        Tool(
            name="sql_query",
            func=_sql_tool,
            description=(
                "Query the fleet database for numerical data: costs, totals, counts, "
                "rankings, profitability. Input: a plain English question about numbers or stats."
            ),
        ),
        Tool(
            name="document_search",
            func=_rag_tool,
            description=(
                "Search and retrieve content from fleet documents: bills of sale, "
                "maintenance logs, registrations, tax forms, titles, insurance cards. "
                "Input: what document or information you want to find."
            ),
        ),
        Tool(
            name="compliance_advisor",
            func=_advisor_tool,
            description=(
                "Answer regulatory and compliance questions: DOT rules, FMCSA requirements, "
                "IFTA fuel tax, registration renewal process, insurance minimums, CDL rules. "
                "Input: a compliance or regulatory question."
            ),
        ),
        Tool(
            name="entity_summary",
            func=_entity_summary_tool,
            description=(
                "Get a summary of all trucks, drivers, and document types in the fleet. "
                "Input: any question about what's in the fleet or what data exists."
            ),
        ),
    ]

    memory = ConversationBufferMemory(
        memory_key="chat_history",
        return_messages=False,
        input_key="input",
        output_key="output",
    )

    prompt = PromptTemplate.from_template(REACT_PROMPT_TEMPLATE).partial(
        system=SYSTEM_PROMPT
    )

    agent = create_react_agent(llm=llm, tools=tools, prompt=prompt)

    executor = AgentExecutor(
        agent=agent,
        tools=tools,
        memory=memory,
        verbose=True,
        max_iterations=8,
        handle_parsing_errors=True,
        return_intermediate_steps=False,
    )

    return executor


# ── Offline fallback (no API key) ────────────────────────────────────────────

def _offline_answer(question: str) -> dict:
    """Rule-based fallback when no Featherless key is set."""
    from src.agents.router import route
    from src.agents.executor import run_sql, run_rag, run_both
    from src.agents.advisor import advise
    import time

    t0 = time.time()
    r = route(question)
    if r == "SQL_ONLY":
        result = run_sql(question)
        rows = result.get("rows", [])
        answer = f"Found {len(rows)} result(s):\n"
        answer += "\n".join("  " + " | ".join(f"{k}: {v}" for k, v in row.items()) for row in rows[:15])
        sources = ["fleet.db"]
    elif r == "RAG_ONLY":
        result = run_rag(question)
        answer = result.get("answer", "")
        sources = result.get("sources", [])
    elif r == "ADVISOR":
        answer = advise(question)
        sources = ["Fleet Compliance Knowledge Base"]
    else:
        result = run_both(question)
        sql_rows = result.get("sql_result", {}).get("rows", [])
        rag_answer = result.get("rag_result", {}).get("answer", "")
        sources = result.get("sources", [])

        # Format SQL rows cleanly
        if sql_rows:
            sql_text = f"Database results ({len(sql_rows)} records):\n"
            sql_text += "\n".join(
                "  " + " | ".join(f"{k}: {v}" for k, v in row.items())
                for row in sql_rows[:15]
            )
        else:
            sql_text = "No database records found."

        # Format document answer cleanly
        if rag_answer and "Top matching documents:" in rag_answer:
            doc_names = [line.strip("- ").strip() for line in rag_answer.split("\n") if line.startswith("-")]
            rag_text = f"Related documents: {', '.join(doc_names)}" if doc_names else rag_answer
        else:
            rag_text = rag_answer or "No matching documents found."

        answer = f"{sql_text}\n\n{rag_text}"

    return {
        "output": answer,
        "route": r,
        "sources": sources,
        "elapsed": round(time.time() - t0, 2),
        "mode": "offline",
    }


# ── Public interface ──────────────────────────────────────────────────────────

_agent_executor = None


def get_executor():
    global _agent_executor
    if _agent_executor is None and FEATHERLESS_API_KEY:
        logger.info("Initialising LangChain AgentExecutor with Featherless...")
        _agent_executor = build_agent()
    return _agent_executor


def ask(question: str) -> dict:
    """
    Smart routing:
    - SQL_ONLY / RAG_ONLY / ADVISOR → direct agent call (fast, single LLM call)
    - BOTH → LangChain AgentExecutor (multi-tool reasoning)
    - No API key → offline rule-based fallback
    """
    import time
    from src.agents.router import route
    from src.utils.gemini_client import call_gemini, api_key_available

    if not FEATHERLESS_API_KEY:
        logger.info("No Featherless key — using offline rule-based pipeline.")
        return _offline_answer(question)

    t0 = time.time()
    r = route(question)

    try:
        if r == "SQL_ONLY":
            from src.agents.executor import run_sql
            result = run_sql(question)
            rows = result.get("rows", [])
            if rows:
                table = "\n".join("  " + " | ".join(f"{k}: {v}" for k, v in row.items()) for row in rows[:15])
                # Use LLM to narrate the result naturally
                prompt = f"Answer this fleet question in plain English using the data below.\nQuestion: {question}\nData:\n{table}\nAnswer:"
                answer = call_gemini(prompt, max_tokens=512)
            else:
                answer = "No data found for that query."
            return {"output": answer, "route": r, "sources": ["fleet.db"],
                    "elapsed": round(time.time() - t0, 2), "mode": "ai-direct"}

        elif r == "RAG_ONLY":
            from src.agents.executor import run_rag
            result = run_rag(question)
            return {"output": result.get("answer", "No documents found."),
                    "route": r, "sources": result.get("sources", []),
                    "elapsed": round(time.time() - t0, 2), "mode": "ai-direct"}

        elif r == "ADVISOR":
            from src.agents.advisor import advise
            answer = advise(question)
            return {"output": answer, "route": r,
                    "sources": ["Fleet Compliance Knowledge Base"],
                    "elapsed": round(time.time() - t0, 2), "mode": "ai-direct"}

        else:
            # BOTH — use LangChain for multi-tool reasoning
            executor = get_executor()
            if executor is None:
                return _offline_answer(question)
            result = executor.invoke({"input": question})
            return {"output": result.get("output", ""), "route": r,
                    "elapsed": round(time.time() - t0, 2), "mode": "langchain"}

    except Exception as e:
        logger.warning(f"AI pipeline failed: {e}. Falling back to offline mode.")
        return _offline_answer(question)
