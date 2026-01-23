from __future__ import annotations

from pathlib import Path
from typing import Literal

import json
import os
import re
import time
import requests
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
import httpx
from pydantic import BaseModel, Field

from ..config import settings
from ..db import SessionLocal
from ..prompt_system import build_prompt
from ..query_engine import (
    STATUS_CODES,
    analyze_question,
    fetch_relevant_data,
    extract_symbol,
    extract_order_number,
    extract_status_codes_from_question,
    get_order_lifecycle,
    get_orders_by_status,
    get_symbol_stats,
    get_symbol_summary_by_status,
    hybrid,
    route_question,
    route_with_llm,
    sql_recent,
    vector_search,
    _row_to_dict,
)
from ..models import TradingLog
from sqlalchemy import select, func

app = FastAPI(title="Trading Log Hybrid RAG")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/health")
def health_check():
    """Health check endpoint for monitoring"""
    return {
        "status": "healthy",
        "service": "trading-log-hybrid-rag",
        "timestamp": int(time.time()),
        "version": "1.0.0"
    }


class QueryRequest(BaseModel):
    question: str


from typing import Any, Literal


class ChatMessage(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str | None = None
    reasoning_details: Any | None = None


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    messages: list[ChatMessage] = Field(default_factory=list, max_length=50)


class ChatResponse(BaseModel):
    route: str
    symbol: str | None
    order_number: str | None = None
    answer: str
    data: dict | list[dict]
    reasoning: Any | None = None


@app.post("/query")
def query(req: QueryRequest):
    # Prefer LLM-based routing with fallback to keyword routing
    route = route_with_llm(req.question)
    symbol = extract_symbol(req.question)

    if route == "SQL":
        rows = sql_recent(symbol=symbol)
        return {"route": route, "symbol": symbol, "data": rows}

    if route == "HYBRID":
        data = hybrid(req.question, symbol=symbol)
        return {"route": route, "symbol": symbol, "data": data}

    rows = vector_search(req.question)
    return {"route": route, "symbol": symbol, "data": rows}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/")
def index():
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="UI not available")
    return FileResponse(index_path)


@app.get("/debug/order-raw/{order_number}")
def debug_order_raw(order_number: str):
    """Show all DB records for an order"""
    try:
        with SessionLocal() as session:
            # Get ALL records with full ordering
            stmt = (
                select(TradingLog)
                .where(TradingLog.noren_ord_num == order_number)
                .order_by(TradingLog.noren_timestamp.asc(), TradingLog.seq_no.asc())
            )
            rows = session.execute(stmt).scalars().all()
            
            records = []
            for row in rows:
                records.append({
                    "noren_ord_num": row.noren_ord_num,
                    "noren_timestamp": row.noren_timestamp,
                    "seq_no": row.seq_no,
                    "order_status": row.order_status,
                    "report_type": row.report_type,
                    "trading_symbol": row.trading_symbol,
                    "trans_type": row.trans_type,
                    "qty_to_fill": row.qty_to_fill,
                    "price_to_fill": row.price_to_fill,
                })
            
            return {
                "order_number": order_number,
                "total_found": len(records),
                "records": records
            }
    
    except Exception as e:
        return {"error": str(e)}


@app.get("/debug/status-distribution")
def debug_status_distribution():
    """Get distribution of order statuses."""
    try:
        with SessionLocal() as session:
            stmt = (
                select(
                    TradingLog.order_status,
                    func.count().label('count'),
                    func.count(func.distinct(TradingLog.trading_symbol)).label('unique_symbols'),
                    func.count(func.distinct(TradingLog.noren_ord_num)).label('unique_orders'),
                    func.sum(TradingLog.qty_to_fill).label('total_quantity')
                )
                .group_by(TradingLog.order_status)
                .order_by(func.count().desc())
            )
            rows = session.execute(stmt).all()
            
            results = []
            for row in rows:
                status_code = row[0]
                results.append({
                    "status_code": status_code,
                    "status_name": STATUS_CODES.get(status_code, f"Unknown-{status_code}"),
                    "count": row[1],
                    "unique_symbols": row[2],
                    "unique_orders": row[3],
                    "total_quantity": float(row[4] or 0)
                })
            
            return {
                "distribution": results,
                "total_records": sum(r['count'] for r in results)
            }
    except Exception as e:
        return {"error": str(e)}


@app.get("/debug/database-info")
def debug_database_info():
    """Check database state and content"""
    import os
    from pathlib import Path
    from sqlalchemy import text
    
    try:
        with SessionLocal() as session:
            # Get database file path
            db_path = settings.database_url.replace("sqlite:///", "")
            db_abs_path = Path(db_path).resolve()
            db_exists = db_abs_path.exists()
            db_size = db_abs_path.stat().st_size if db_exists else 0
            
            # Get table list
            tables_result = session.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()
            tables = [row[0] for row in tables_result]
            
            # Get trading_logs table info
            table_info = {}
            if 'trading_logs' in tables:
                # Count total rows
                count_result = session.execute(text("SELECT COUNT(*) FROM trading_logs")).fetchone()
                table_info['total_rows'] = count_result[0] if count_result else 0
                
                # Get column info
                columns_result = session.execute(text("PRAGMA table_info(trading_logs)")).fetchall()
                table_info['columns'] = [
                    {"cid": col[0], "name": col[1], "type": col[2], "notnull": col[3], "pk": col[5]}
                    for col in columns_result
                ]
                
                # Get sample rows
                sample_result = session.execute(text("SELECT * FROM trading_logs LIMIT 5")).fetchall()
                table_info['sample_rows'] = [dict(row._mapping) for row in sample_result]
                
                # Get distinct order numbers
                order_nums = session.execute(
                    text("SELECT DISTINCT noren_ord_num FROM trading_logs LIMIT 10")
                ).fetchall()
                table_info['sample_order_numbers'] = [row[0] for row in order_nums]
                
                # Check for specific order
                specific_order = session.execute(
                    text("SELECT COUNT(*) FROM trading_logs WHERE noren_ord_num = '26012000000880'")
                ).fetchone()
                table_info['order_26012000000880_count'] = specific_order[0] if specific_order else 0
            
            return {
                "database_url": settings.database_url,
                "database_absolute_path": str(db_abs_path),
                "database_exists": db_exists,
                "database_size_bytes": db_size,
                "tables": tables,
                "trading_logs_table": table_info
            }
    except Exception as e:
        import traceback
        return {"error": str(e), "traceback": traceback.format_exc()}


def build_universal_context(question: str, intent, data: dict) -> str:
    """
    Build rich, structured context for ANY question type.
    The LLM will figure out what to do with it.
    """
    sections = []
    
    # 1. Query Understanding
    sections.append(f"""### Query Analysis
- Question: "{question}"
- Detected intent: {intent.query_type}
- Filters: {', '.join([
    f"{len(intent.order_numbers)} order(s)" if intent.order_numbers else "",
    f"{len(intent.symbols)} symbol(s)" if intent.symbols else "",
    f"{len(intent.status_codes)} status code(s)" if intent.status_codes else ""
]).strip(', ') or 'None'}
""")
    
    # 2. Summary Statistics (if data found)
    if data['orders']:
        summary = data['summary']
        sections.append(f"""### Data Summary
- Total records found: {summary['total_records']}
- Unique orders: {summary['unique_orders']}
- Symbols: {', '.join(summary['symbol_list'])}
- Total quantity: {summary['total_quantity']}
""")
        
        # Status distribution
        if summary['status_distribution']:
            sections.append("### Status Distribution")
            for status_code, count in sorted(summary['status_distribution'].items()):
                status_name = STATUS_CODES.get(status_code, f'Unknown-{status_code}')
                sections.append(f"- Status {status_code} ({status_name}): {count} records")
    
    else:
        sections.append("""### No Data Found
No records matched the query criteria. This could mean:
- The specific order/symbol/status doesn't exist in the database
- The filter combination is too restrictive
- The data hasn't been ingested yet
""")
    
    # 3. Order Details (grouped by order number for lifecycle view)
    if data['orders']:
        # Group by order number
        by_order = {}
        for record in data['orders']:
            order_num = record['noren_ord_num']
            if order_num not in by_order:
                by_order[order_num] = []
            by_order[order_num].append(record)
        
        # If question is about specific orders, show full lifecycle
        if intent.query_type == 'specific_order':
            sections.append("### Order Lifecycles")
            for order_num, versions in by_order.items():
                versions.sort(key=lambda x: (x['noren_timestamp'], x['seq_no']))
                
                first = versions[0]
                sections.append(f"\n**Order {order_num}** ({first['trading_symbol']} {first['trans_type']} {first['qty_to_fill']})")
                
                for i, v in enumerate(versions):
                    status_name = STATUS_CODES.get(v['order_status'], f"Unknown-{v['order_status']}")
                    delta = ""
                    if i > 0:
                        delta_ms = (v['noren_timestamp'] - versions[i-1]['noren_timestamp']) * 1000
                        delta = f" [+{delta_ms:.0f}ms]" if delta_ms > 0 else " [same time]"
                    
                    sections.append(
                        f"  {'├─' if i < len(versions)-1 else '└─'} "
                        f"[{v['noren_timestamp']}] Seq:{v['seq_no']} "
                        f"Status:{v['order_status']} ({status_name}){delta}"
                    )
        
        # For other queries, show sample records
        else:
            sections.append(f"### Sample Records (showing up to 15 of {len(data['orders'])})")
            for record in data['orders'][:15]:
                status_name = STATUS_CODES.get(record['order_status'], f"Unknown-{record['order_status']}")
                sections.append(
                    f"- [{record['noren_timestamp']}] {record['trading_symbol']} "
                    f"{record['trans_type']} QTY:{record['qty_to_fill']} @ {record['price_to_fill']} "
                    f"| Status:{record['order_status']} ({status_name}) | Order#{record['noren_ord_num']}"
                )
    
    # Special handling for symbol list queries
    elif intent.query_type == 'general' and 'symbol_list' in data['summary'] and 'symbol_counts' in data['summary']:
        sections.append(f"### All Trading Symbols ({data['summary']['unique_symbols']} total)")
        symbols = data['summary']['symbol_list']
        counts = data['summary']['symbol_counts']
        
        # Show all symbols (no limit for symbol list queries)
        for symbol in symbols:
            count = counts.get(symbol, 0)
            sections.append(f"- {symbol} ({count} records)")
    
    # If no orders but we have a symbol list (from summary)
    elif not data['orders'] and 'symbol_list' in data['summary']:
        sections.append(f"### Available Symbols ({data['summary']['unique_symbols']} total)")
        for symbol in data['summary']['symbol_list']:
            sections.append(f"- {symbol}")
    
    # 4. Relevant context hints for the LLM
    sections.append("""
### Analysis Guidelines
- Compare patterns across symbols, statuses, or time periods as needed
- Flag any unusual transitions (e.g., Partial Fill → Pending)
- Calculate totals, averages, or distributions if relevant
- Highlight anomalies or unexpected patterns
- Answer the question directly and concisely
""")
    
    return "\n\n".join(sections)


@app.post("/chat")
async def chat(req: ChatRequest):
    """
    Universal chat endpoint - handles ANY question type with streaming support.
    """
    try:
        # 1. Analyze the question
        intent = analyze_question(req.question)
        
        # 2. Fetch relevant data based on intent
        data = fetch_relevant_data(intent, req.question, limit=200)
        
        # 3. Build universal context
        context = build_universal_context(req.question, intent, data)
        
        # 4. Build messages for LLM
        system_prompt = build_prompt(intent, req.question)
        
        messages = [
            {"role": "system", "content": system_prompt},
        ]
        
        for msg in req.messages[-10:]:
            msg_dict = {"role": msg.role, "content": msg.content}
            if msg.reasoning_details:
                msg_dict["reasoning_details"] = msg.reasoning_details
            messages.append(msg_dict)
        
        messages.append({
            "role": "user",
            "content": f"Context:\n{context}\n\nQuestion: {req.question}"
        })

        async def stream_generator():
            # First, send metadata (route, data)
            metadata = {
                "type": "metadata",
                "route": intent.query_type,
                "data": {
                    'orders': data['orders'][:50] if intent.query_type != 'general' or 'symbol_counts' not in data.get('summary', {}) else [],
                    'summary': data['summary'],
                    'metadata': data['metadata']
                }
            }
            yield f"data: {json.dumps(metadata)}\n\n"

            # Then, stream the LLM response
            async with httpx.AsyncClient() as client:
                try:
                    async with client.stream(
                        "POST",
                        "https://openrouter.ai/api/v1/chat/completions",
                        headers={
                            "Authorization": f"Bearer {settings.openrouter_api_key}",
                            "Content-Type": "application/json",
                        },
                        json={
                            "model": settings.openai_chat_model,
                            "messages": messages,
                            "stream": True,
                            "reasoning": {"enabled": True}
                        },
                        timeout=60.0,
                    ) as response:
                        if response.status_code != 200:
                            error_text = await response.aread()
                            yield f"data: {json.dumps({'type': 'error', 'content': f'OpenRouter error: {error_text.decode()}'})}\n\n"
                            return

                        # Track thinking state for fallback parsing
                        is_in_thinking_block = False
                        
                        async for line in response.aiter_lines():
                            if not line.startswith("data: "):
                                continue
                            
                            line_content = line[6:].strip()
                            if line_content == "[DONE]":
                                break
                            
                            try:
                                chunk = json.loads(line_content)
                                if "choices" in chunk and chunk["choices"]:
                                    delta = chunk["choices"][0].get("delta", {})
                                    
                                    # Handle reasoning/thought across all known provider fields
                                    reasoning_chunk = (
                                        delta.get("reasoning") or 
                                        delta.get("thought") or 
                                        delta.get("reasoning_content") or
                                        delta.get("reasoning_details")
                                    )
                                    
                                    content_chunk = delta.get("content", "")

                                    # Fallback: Check for <thinking> tags in content if no native reasoning
                                    if content_chunk and "<thinking>" in content_chunk:
                                        is_in_thinking_block = True
                                        content_chunk = content_chunk.replace("<thinking>", "")
                                    
                                    if content_chunk and "</thinking>" in content_chunk:
                                        is_in_thinking_block = False
                                        parts = content_chunk.split("</thinking>")
                                        reasoning_part = parts[0]
                                        content_part = parts[1] if len(parts) > 1 else ""
                                        
                                        if reasoning_part:
                                             yield f"data: {json.dumps({'type': 'reasoning', 'content': reasoning_part})}\n\n"
                                        if content_part:
                                             yield f"data: {json.dumps({'type': 'content', 'content': content_part})}\n\n"
                                        continue

                                    if is_in_thinking_block and content_chunk:
                                        reasoning_chunk = content_chunk
                                        content_chunk = ""

                                    # If it's the first reasoning chunk, we might want to log it
                                    if reasoning_chunk:
                                        # print(f"DEBUG: Reasoning chunk found: {reasoning_chunk[:50]}...")
                                        yield f"data: {json.dumps({'type': 'reasoning', 'content': reasoning_chunk})}\n\n"
                                    
                                    # Handle content
                                    if content_chunk:
                                        yield f"data: {json.dumps({'type': 'content', 'content': content_chunk})}\n\n"
                            except json.JSONDecodeError:
                                continue
                except Exception as e:
                    yield f"data: {json.dumps({'type': 'error', 'content': str(e)})}\n\n"

        return StreamingResponse(stream_generator(), media_type="text/event-stream")
    
    except Exception as e:
        import traceback
        print(traceback.format_exc())
        raise HTTPException(status_code=500, detail=str(e))


def _summarize_history(messages: list[ChatMessage]) -> list[ChatMessage]:
    """Summarize older turns to keep context compact for long chats."""

    if len(messages) <= 12 or not settings.openrouter_api_key:
        return messages

    head = messages[:-6]
    tail = messages[-6:]

    convo_lines: list[str] = []
    for m in head:
        if not m.content:
            continue
        prefix = "User" if m.role == "user" else "Assistant" if m.role == "assistant" else "System"
        convo_lines.append(f"{prefix}: {m.content}")

    if not convo_lines:
        return messages

    api_messages = [
        {
            "role": "system",
            "content": (
                "Summarize this prior trading-log conversation in 5-7 concise bullet points, "
                "focusing on symbols, time ranges, anomalies, volumes, and key findings."
            ),
        },
        {"role": "user", "content": "\n".join(convo_lines)},
    ]

    try:
        resp = requests.post(
            url="https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.openrouter_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.openai_chat_model,
                "messages": api_messages,
            },
            timeout=20,
        )
        resp.raise_for_status()
        summary = resp.json()["choices"][0]["message"].get("content") or ""
    except Exception:
        return messages

    summary_msg = ChatMessage(role="system", content=f"Conversation summary:\n{summary}")
    return [summary_msg, *tail]


def _build_order_lifecycle_context(lifecycle_data: list[dict], order_number: str) -> str:
    """
    Enhanced lifecycle context with proper timeline and transition analysis.
    """
    if not lifecycle_data:
        return f"""### Order {order_number} Not Found
This order does not exist in the database. Please verify the order number."""
    
    sections = []
    
    # Header with order details
    first = lifecycle_data[0]
    sections.append(f"""### Order Lifecycle for {order_number}
- **Symbol**: {first.get('trading_symbol', 'N/A')}
- **Side**: {first.get('trans_type', 'N/A')} ({'BUY' if first.get('trans_type') == 'B' else 'SELL'})
- **Quantity**: {first.get('qty_to_fill', 0)}
- **Limit Price**: {first.get('price_to_fill', 0)}
- **Account**: {first.get('account_id', 'N/A')}
- **Total Updates**: {len(lifecycle_data)}
""")
    
    # Timeline with deltas
    timeline = ["### Status Progression Timeline"]
    for i, version in enumerate(lifecycle_data):
        ts = version.get('noren_timestamp', 0)
        seq = version.get('seq_no', 'N/A')
        status = version.get('order_status', 0)
        status_name = STATUS_CODES.get(status, f'Unknown-{status}')
        
        if i > 0:
            prev_ts = lifecycle_data[i-1]['noren_timestamp']
            delta = ts - prev_ts
            delta_str = f"[+{delta*1000:.0f}ms]" if delta > 0 else "[same time]"
            prefix = "  └─ " if i == len(lifecycle_data) - 1 else "  ├─ "
            timeline.append(f"{prefix} [{ts}] Seq:{seq} Status:{status} ({status_name}) {delta_str}")
        else:
            timeline.append(f"  ├─ [{ts}] Seq:{seq} Status:{status} ({status_name})")
            
    sections.append("\n".join(timeline))
    
    # Transition Analysis
    transitions = []
    for i in range(len(lifecycle_data) - 1):
        curr = lifecycle_data[i].get('order_status')
        nxt = lifecycle_data[i+1].get('order_status')
        
        if curr == 65 and nxt == 110:
            transitions.append("⚡ **Instant Execution**: New (65) → Partial Fill (110) - suggests a market-priced fill upon entry.")
        elif curr == 110 and nxt == 48:
            transitions.append("⚠️ **Unusual Transition**: Partial Fill (110) → Pending (48) - Typically orders stay in partial fill state until fully filled or cancelled.")
        elif curr == 48 and nxt == 54:
            transitions.append("🛑 **User Cancelled**: Pending (48) → Cancelled (54)")
            
    if transitions:
        sections.append("### Intelligence Insights\n" + "\n".join(transitions))
        
    # Current State Summary
    latest = lifecycle_data[-1]
    l_status = latest.get('order_status')
    l_name = STATUS_CODES.get(l_status, f"Unknown-{l_status}")
    
    if l_status in [48, 65, 110]:
        state_msg = "⏳ Order is still **ACTIVE**"
    elif l_status == 55:
        state_msg = "✅ Order is **FULLY FILLED**"
    elif l_status in [54, 51, 88]:
        state_msg = "❌ Order is **TERMINATED**"
    else:
        state_msg = "❓ Order status is **UNCLEAR**"
        
    sections.append(f"""### Final State
- **Summary**: {state_msg}
- **Last Status**: {l_status} ({l_name})
- **Last Updated**: {latest.get('noren_timestamp', 0)}
""")
    
    return "\n\n".join(sections)


def _build_status_query_context(
    status_codes: list[int],
    orders: list[dict],
    summary: list[dict]
) -> str:
    """Build context for status-specific queries like cancelled/filled orders."""
    sections = []
    
    # Header with query interpretation
    status_names = [STATUS_CODES.get(code, f"Unknown-{code}") for code in status_codes]
    sections.append(f"""### Status Query Analysis
- Searching for orders with status: {', '.join(status_names)} (codes: {status_codes})
- Total orders found: {len(orders)}
- Unique symbols: {len(summary)}
""")
    
    # Summary by symbol
    if summary:
        sections.append("### Symbols with Orders in This Status")
        for sym in summary:
            sections.append(
                f"- **{sym['symbol']}**: {sym['order_count']} orders, "
                f"{sym['total_quantity']} total quantity, "
                f"{sym['account_count']} account(s)"
            )
    else:
        # Provide helpful context when no orders found
        sections.append("### No Orders Found")
        sections.append(
            f"No orders were found with status {status_names}. "
            "This could mean:\n"
            "- No orders have been cancelled/rejected/filled yet\n"
            "- All orders are still active/pending\n"
            "- The database may not contain orders with this status"
        )
    
    # Detailed order list (limited)
    if orders:
        sections.append("\n### Recent Orders (Sample)")
        for order in orders[:15]:  # Limit to 15
            status_code = order.get('order_status', 0)
            status_name = STATUS_CODES.get(status_code, f"Unknown-{status_code}")
            sections.append(
                f"- [{order.get('noren_timestamp', 'N/A')}] {order.get('trading_symbol', 'N/A')} "
                f"{order.get('trans_type', 'N/A')} QTY:{order.get('qty_to_fill', 0)} @ {order.get('price_to_fill', 0)} "
                f"| Status:{status_code} ({status_name}) | Order#{order.get('noren_ord_num', 'N/A')}"
            )
    
    return "\n\n".join(sections)


def _build_symbol_list_context(symbol_data: dict) -> str:
    """
    Build context for symbol list queries with total count.
    """
    total = symbol_data.get("total_count", 0)
    symbols = symbol_data.get("popular_symbols", [])
    
    if not symbols:
        return f"No symbols found in the database. (Total: {total})"
    
    lines = [
        f"### Trading Symbol Statistics",
        f"- **Total Unique Symbols in Project**: {total}",
        f"- Showing top {len(symbols)} most active symbols:",
        ""
    ]
    for sym in symbols:
        lines.append(f"- {sym}")
    
    return "\n".join(lines)


def _build_context(route: str, data: dict | list[dict]) -> str:
    sections: list[str] = []

    # --- SQL context with status meaning and basic stats ---
    if route in ("SQL", "HYBRID"):
        sql_rows = data if route == "SQL" else data.get("sql", [])
        if sql_rows and isinstance(sql_rows, list):
            lines = ["### Exact Trade Match Context (SQL)"]

            prices: list[int] = []
            by_ts: dict[int, int] = {}

            for row in sql_rows[:50]:
                ts = int(row.get("noren_timestamp", 0) or 0)
                sym = row.get("trading_symbol", "N/A")
                qty = int(row.get("qty_to_fill", 0) or 0)
                price = int(row.get("price_to_fill", 0) or 0)
                status = int(row.get("order_status", 0) or 0)
                side = row.get("trans_type", "N/A")
                status_meaning = STATUS_CODES.get(status, "Unknown")

                lines.append(
                    f"- [{ts}] {sym} {side} QTY:{qty} @ {price} | "
                    f"Status:{status} ({status_meaning})"
                )

                if price > 0:
                    prices.append(price)
                if ts:
                    by_ts[ts] = by_ts.get(ts, 0) + 1

            sections.append("\n".join(lines))

            # Simple anomaly detection on price
            if len(prices) >= 5:
                mean_price = sum(prices) / len(prices)
                var = sum((p - mean_price) ** 2 for p in prices) / len(prices)
                std = var ** 0.5

                spikes: list[str] = []
                if std > 0:
                    for row in sql_rows[:50]:
                        price = int(row.get("price_to_fill", 0) or 0)
                        if not price:
                            continue
                        z = (price - mean_price) / std
                        if abs(z) > 2.5:
                            sym = row.get("trading_symbol", "N/A")
                            pct = (price - mean_price) / mean_price * 100
                            spikes.append(
                                f"- {sym} price {price} is {pct:.1f}% from mean "
                                f"(z-score {z:.2f})"
                            )

                if spikes:
                    sections.append(
                        "### Statistical Anomalies Detected\n" + "\n".join(spikes[:10])
                    )

            # Simple time-window clustering (per timestamp)
            clusters = [
                (ts, count) for ts, count in sorted(by_ts.items(), key=lambda x: x[0]) if count > 5
            ]
            if clusters:
                burst_lines = ["### Time-Window Activity Bursts"]
                for ts, count in clusters[:10]:
                    burst_lines.append(f"- Timestamp {ts} has {count} orders in the same second")
                sections.append("\n".join(burst_lines))

    # --- Vector / semantic context ---
    if route in ("VECTOR", "HYBRID"):
        vec_hits = data if route == "VECTOR" else data.get("vector", [])
        if vec_hits and isinstance(vec_hits, list):
            lines = ["### Semantic Search Context (Vector)"]
            for hit in vec_hits[:10]:
                score = float(hit.get("score", 0) or 0)
                payload = hit.get("payload") or {}
                summary = payload.get("text_summary") or payload.get("raw_log")
                if summary:
                    lines.append(f"- (Similarity: {score:.2f}) {summary}")
            sections.append("\n".join(lines))

    # --- Fallback: no data, suggest queries ---
    if not sections:
        suggestions: list[str] = []
        try:
            popular = get_popular_symbols(limit=3)
            if popular:
                suggestions.append(
                    f"Ask: 'Show recent {popular[0]} orders and any anomalies'"
                )
                if len(popular) > 1:
                    suggestions.append(
                        "Ask: 'Compare volume patterns across "
                        + ", ".join(popular[: min(3, len(popular))])
                        + "'"
                    )
        except Exception:
            pass

        if not suggestions:
            suggestions.append("Ask: 'Show recent orders' or 'Summarize unusual trades today'")

        return (
            "No specific trade data found for this query.\n\n" +
            "### Suggested follow-up queries\n" + "\n".join(f"- {s}" for s in suggestions)
        )

    return "\n\n".join(sections)
