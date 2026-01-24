from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Optional, List

from functools import lru_cache

import requests
from qdrant_client.http import models as qm
from sqlalchemy import desc, select, func

from .config import settings
from .db import SessionLocal
from .embedding import Embedder
from .models import TradingLog
from .qdrant_store import get_qdrant_client


class Route:
    SQL = "SQL"
    VECTOR = "VECTOR"
    HYBRID = "HYBRID"
    ORDER_LIFECYCLE = "ORDER_LIFECYCLE"
    SYMBOL_LIST = "SYMBOL_LIST"
    STATUS_QUERY = "STATUS_QUERY"


# Correct status codes based on trading system standards
STATUS_CODES: dict[int, str] = {
    # Standard statuses
    65: "New/Accepted",
    48: "Pending/Working",
    110: "Partially Filled",
    55: "Filled",
    54: "Cancelled",
    51: "Rejected",
    
    # Additional observed/standard codes
    56: "Unknown/Other",
    88: "Exchange Rejected",  # Common code for exchange rejections
    98: "Trade/Execution",    # Often used for trade confirmations
    10: "After Market Order",
    17: "Trigger Pending",
    20: "AMO Req Received",
    87: "Rejected by Broker"
}

# Reverse mapping
STATUS_BY_NAME = {v.lower(): k for k, v in STATUS_CODES.items()}

# Status categories
TERMINAL_STATUSES = [54, 55, 51]  # Cancelled, Filled, Rejected
ACTIVE_STATUSES = [48, 65, 110]   # Pending, New, Partial

# Status keyword mapping for extraction
STATUS_KEYWORDS = {
    'cancelled': [54],
    'canceled': [54],
    'cancel': [54],
    'rejected': [51, 88, 87],
    'reject': [51, 88, 87],
    'filled': [55],
    'executed': [55],
    'complete': [55],
    'partial': [110],
    'partially': [110],
    'pending': [48],
    'working': [48],
    'active': [48],
    'accepted': [65],
    'new': [65]
}


@dataclass
class QueryIntent:
    """Parsed user intent"""
    order_numbers: List[str]
    symbols: List[str]
    status_codes: List[int]
    time_range: Optional[tuple[int, int]]  # (start, end) timestamps
    query_type: str  # 'specific_order', 'symbol_analysis', 'status_filter', 'general'
    keywords: List[str]


def parse_time_expression(expression: str) -> tuple[int, int] | None:
    """
    Parse natural language time expressions into (start, end) unix timestamps.
    Returns None if no time expression found.
    """
    import time
    now = int(time.time())
    day_seconds = 86400

    expr = expression.lower()
    
    if 'today' in expr:
        # Start of today (00:00:00)
        start = (now // day_seconds) * day_seconds
        return (start, now)
    
    if 'yesterday' in expr:
        # Start of yesterday to end of yesterday
        start = ((now // day_seconds) - 1) * day_seconds
        end = start + day_seconds - 1
        return (start, end)
    
    if 'last hour' in expr or 'past hour' in expr:
        return (now - 3600, now)
    
    if 'last 4 hours' in expr:
        return (now - 14400, now)
    
    if 'recent' in expr or 'latest' in expr:
        # Last 12 hours for "recent"
        return (now - 43200, now)

    return None


def analyze_question(question: str) -> QueryIntent:
    """
    Universal question analyzer - extracts ALL useful information.
    No routing needed, just gather intelligence.
    """
    q_lower = question.lower()
    
    # Extract order numbers
    order_numbers = re.findall(r'\b(260\d{11})\b', question)
    
    # Extract symbols
    symbols = re.findall(r'\b([A-Z][A-Z0-9]*-(?:EQ|FUT|OPT|CE|PE|BE|BZ))\b', question.upper())
    
    # Extract status keywords and map to codes
    status_codes = []
    for keyword, codes in STATUS_KEYWORDS.items():
        if keyword in q_lower:
            status_codes.extend(codes)
    status_codes = list(set(status_codes))  # Remove duplicates
    
    # Parse time expressions
    time_range = parse_time_expression(q_lower)
    
    # Determine query type
    if order_numbers:
        query_type = 'specific_order'
    elif symbols and status_codes:
        query_type = 'symbol_status_combo'
    elif symbols:
        query_type = 'symbol_analysis'
    elif status_codes:
        query_type = 'status_filter'
    else:
        query_type = 'general'
    
    # Extract general keywords for semantic search
    keywords = [w for w in q_lower.split() if len(w) > 3]
    
    return QueryIntent(
        order_numbers=order_numbers,
        symbols=symbols,
        status_codes=status_codes,
        time_range=time_range,
        query_type=query_type,
        keywords=keywords
    )


def fetch_relevant_data(intent: QueryIntent, question: str, limit: int = 100) -> dict:
    """
    Fetch all relevant data based on parsed intent.
    Returns comprehensive dataset for LLM to analyze.
    """
    from collections import Counter
    
    data = {
        'orders': [],
        'summary': {},
        'metadata': {}
    }
    
    # Build dynamic WHERE clause
    with SessionLocal() as session:
        # For general queries asking for all symbols, fetch all unique symbols
        if intent.query_type == 'general' and any(kw in question.lower() for kw in ['symbols', 'all symbols', 'available symbols', 'list symbols']):
            # Get all unique symbols
            symbols_query = select(func.distinct(TradingLog.trading_symbol))
            symbols_result = session.execute(symbols_query).scalars().all()
            
            # Get counts for each symbol
            symbol_counts = {}
            for symbol in symbols_result:
                count_query = select(func.count(TradingLog.id)).where(TradingLog.trading_symbol == symbol)
                count = session.execute(count_query).scalar()
                symbol_counts[symbol] = count
            
            data['summary'] = {
                'total_records': sum(symbol_counts.values()),
                'unique_symbols': len(symbols_result),
                'unique_orders': None,  # Not calculated for symbol list
                'symbol_list': sorted(symbols_result),
                'symbol_counts': symbol_counts,
                'total_quantity': None  # Not calculated for symbol list
            }
            data['metadata'] = {
                'intent': intent.query_type,
                'filters_applied': {
                    'order_numbers': bool(intent.order_numbers),
                    'symbols': bool(intent.symbols),
                    'status_codes': bool(intent.status_codes)
                }
            }
            return data
        
        query = select(TradingLog)
        
        # Filter by order numbers
        if intent.order_numbers:
            query = query.where(TradingLog.noren_ord_num.in_(intent.order_numbers))
        
        # Filter by symbols
        if intent.symbols:
            query = query.where(TradingLog.trading_symbol.in_(intent.symbols))
        
        # Filter by status codes
        if intent.status_codes:
            query = query.where(TradingLog.order_status.in_(intent.status_codes))
        
        # Filter by time range
        if intent.time_range:
            start, end = intent.time_range
            query = query.where(TradingLog.noren_timestamp.between(start, end))

        # Order and limit
        query = query.order_by(TradingLog.noren_timestamp.desc(), TradingLog.seq_no.asc()).limit(limit)
        
        # Execute query
        rows = session.execute(query).scalars().all()
        data['orders'] = [_row_to_dict(r) for r in rows]
        
        # Generate summary statistics
        if data['orders']:
            symbols = set(o['trading_symbol'] for o in data['orders'])
            statuses = set(o['order_status'] for o in data['orders'])
            order_nums = set(o['noren_ord_num'] for o in data['orders'])
            
            data['summary'] = {
                'total_records': len(data['orders']),
                'unique_symbols': len(symbols),
                'unique_orders': len(order_nums),
                'status_distribution': dict(Counter(o['order_status'] for o in data['orders'])),
                'symbol_list': sorted(symbols),
                'total_quantity': sum(o['qty_to_fill'] for o in data['orders'] if o['qty_to_fill'])
            }
        
        # Add metadata about the query
        data['metadata'] = {
            'intent': intent.query_type,
            'filters_applied': {
                'order_numbers': bool(intent.order_numbers),
                'symbols': bool(intent.symbols),
                'status_codes': bool(intent.status_codes),
                'time_range': bool(intent.time_range)
            },
            'time_range': intent.time_range
        }
    
    return data


def extract_status_codes_from_question(question: str) -> list[int]:
    """Extract status codes based on keywords in question."""
    q_lower = question.lower()
    codes = []
    
    for keyword, status_codes in STATUS_KEYWORDS.items():
        if keyword in q_lower:
            codes.extend(status_codes)
    
    # Remove duplicates while preserving order
    return list(dict.fromkeys(codes)) if codes else []


def route_question(question: str) -> str:
    q = question.lower()
    
    # PRIORITY 1: Check for order number queries FIRST
    order_num_match = re.search(r'\b(260\d{11})\b', question)
    if order_num_match:
        if any(
            w in q
            for w in [
                "lifecycle",
                "timeline",
                "progression",
                "history",
                "status",
                "updates",
                "versions",
                "show order",
            ]
        ):
            return Route.ORDER_LIFECYCLE
    
    # PRIORITY 2: Check for status-specific queries (cancelled, rejected, filled, etc.)
    status_codes = extract_status_codes_from_question(question)
    if status_codes:
        return Route.STATUS_QUERY
    
    # PRIORITY 3: Check for symbol list request
    if any(
        phrase in q
        for phrase in [
            "list symbols", "show symbols", "available symbols", 
            "all symbols", "how many symbols", "total symbols", 
            "count symbols", "number of symbols"
        ]
    ):
        return Route.SYMBOL_LIST

    sql_hints = [
        "count",
        "how many",
        "between",
        "from",
        "to ",
        "last ",
        "today",
        "yesterday",
        "sum",
        "average",
        "avg",
        "max",
        "min",
        "timestamp",
        "time",
        "recent",
        "history",
        "all",
    ]

    vector_hints = [
        "unusual",
        "suspicious",
        "anomaly",
        "weird",
        "similar",
        "pattern",
        "explain",
        "why",
        "summary",
        "summarize",
        "behavior",
        "broken",
        "error",
        "failed",
        "anomalies",
    ]

    has_sql = any(h in q for h in sql_hints)
    has_vec = any(h in q for h in vector_hints)

    if has_sql and has_vec:
        return Route.HYBRID
    if has_sql:
        return Route.SQL
    return Route.VECTOR


def route_with_llm(question: str) -> str:
    """Route using a lightweight LLM classifier via OpenRouter.

    Falls back to keyword-based routing if OpenRouter is not configured
    or if any error occurs.
    """

    if not settings.openrouter_api_key:
        return route_question(question)

    instructions = (
        "Classify this trading query as SQL, VECTOR, or HYBRID only.\n"
        "- SQL: exact counts, time ranges, specific symbols, filters, aggregates.\n"
        "- VECTOR: patterns, anomalies, 'weird', similarities, explanations, 'why'.\n"
        "- HYBRID: combines both exact stats and pattern/anomaly analysis.\n"
        "Respond with just one token: SQL, VECTOR, or HYBRID."
    )

    messages = [
        {"role": "system", "content": instructions},
        {"role": "user", "content": question},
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
                "messages": messages,
            },
            timeout=15,
        )
        resp.raise_for_status()
        content = (
            resp.json()["choices"][0]["message"].get("content") or ""
        ).strip().upper()

        # Be tolerant: look for keywords in the response
        if "SQL" in content and "VECTOR" in content:
            return Route.HYBRID
        if "HYBRID" in content:
            return Route.HYBRID
        if "SQL" in content:
            return Route.SQL
        if "VECTOR" in content:
            return Route.VECTOR

    except Exception:
        pass

    # Fallback to heuristic routing
    return route_question(question)


def get_order_lifecycle(order_number: str) -> list[dict]:
    """
    Retrieve ALL status updates for a specific order number.
    Returns chronologically sorted list of order versions.
    """
    with SessionLocal() as session:
        stmt = (
            select(TradingLog)
            .where(TradingLog.noren_ord_num == order_number)
            .order_by(
                TradingLog.noren_timestamp.asc(),
                TradingLog.seq_no.asc()
            )
        )
        rows = session.execute(stmt).scalars().all()
        
        print(f"=== DEBUG: Order Lifecycle Query ===")
        print(f"Searching for order: {order_number}")
        print(f"Results found: {len(rows)}")
        
        if rows:
            first_row = _row_to_dict(rows[0])
            print(f"First result: {first_row}")
        
        return [_row_to_dict(r) for r in rows]


def sql_recent(symbol: str | None = None, limit: int = 25) -> list[dict]:
    with SessionLocal() as session:
        stmt = select(TradingLog).order_by(desc(TradingLog.noren_timestamp)).limit(limit)
        if symbol:
            stmt = stmt.where(TradingLog.trading_symbol == symbol)

        rows = session.execute(stmt).scalars().all()

    return [_row_to_dict(r) for r in rows]


def vector_search(question: str, top_k: int | None = None) -> list[dict]:
    if top_k is None:
        top_k = settings.top_k

    embedder = Embedder()
    qdrant = get_qdrant_client()

    vec = embedder.embed([question])[0]

    hits = qdrant.search(
        collection_name=settings.qdrant_collection,
        query_vector=vec,
        limit=top_k,
        with_payload=True,
    )

    out: list[dict] = []
    for h in hits:
        out.append(
            {
                "id": h.id,
                "score": h.score,
                "payload": h.payload,
            }
        )

    return out


def hybrid(question: str, symbol: str | None = None, limit: int = 25) -> dict:
    sql_rows = sql_recent(symbol=symbol, limit=limit)
    vec_rows = vector_search(question)
    return {"sql": sql_rows, "vector": vec_rows}


def get_orders_by_status(status_codes: list[int], limit: int = 100) -> list[dict]:
    """
    Get orders with specific status codes.
    
    Args:
        status_codes: List of status codes to search for (e.g., [54] for cancelled)
        limit: Maximum number of orders to return
    
    Returns:
        List of orders with the specified status codes
    """
    with SessionLocal() as session:
        stmt = (
            select(TradingLog)
            .where(TradingLog.order_status.in_(status_codes))
            .order_by(desc(TradingLog.noren_timestamp))
            .limit(limit)
        )
        rows = session.execute(stmt).scalars().all()
        return [_row_to_dict(r) for r in rows]


def get_symbol_summary_by_status(status_codes: list[int]) -> list[dict]:
    """
    Get summary of symbols with orders in specific statuses.
    
    Returns aggregated data: symbol, count of orders, total quantity
    """
    with SessionLocal() as session:
        stmt = (
            select(
                TradingLog.trading_symbol,
                func.count().label('order_count'),
                func.sum(TradingLog.qty_to_fill).label('total_quantity'),
                func.count(func.distinct(TradingLog.account_id)).label('account_count'),
                func.min(TradingLog.noren_timestamp).label('first_order_time'),
                func.max(TradingLog.noren_timestamp).label('last_order_time'),
            )
            .where(TradingLog.order_status.in_(status_codes))
            .group_by(TradingLog.trading_symbol)
            .order_by(desc(func.count()))
        )
        rows = session.execute(stmt).all()
        
        return [
            {
                'symbol': row[0],
                'order_count': row[1],
                'total_quantity': row[2] or 0,
                'account_count': row[3],
                'first_order_time': row[4],
                'last_order_time': row[5],
            }
            for row in rows
        ]


def get_symbol_stats(limit: int = 20) -> dict:
    """Get list of popular symbols and total unique count."""
    with SessionLocal() as session:
        # Total count
        count_stmt = select(func.count(func.distinct(TradingLog.trading_symbol)))
        total_count = session.execute(count_stmt).scalar() or 0
        
        # Popular symbols
        stmt = (
            select(TradingLog.trading_symbol, func.count())
            .group_by(TradingLog.trading_symbol)
            .order_by(desc(func.count()))
            .limit(limit)
        )
        rows = session.execute(stmt).all()
        popular = [r[0] for r in rows if r[0]]
        
    return {
        "total_count": total_count,
        "popular_symbols": popular
    }


def _row_to_dict(r: TradingLog) -> dict:
    return {
        "id": r.id,
        "noren_ord_num": r.noren_ord_num,
        "seq_no": r.seq_no,
        "noren_timestamp": r.noren_timestamp,
        "exch_timestamp": r.exch_timestamp,
        "account_id": r.account_id,
        "user_id": r.user_id,
        "trading_symbol": r.trading_symbol,
        "exchange": r.exchange,
        "trans_type": r.trans_type,
        "order_status": r.order_status,
        "report_type": r.report_type,
        "price_to_fill": r.price_to_fill,
        "qty_to_fill": r.qty_to_fill,
        "text_summary": r.text_summary,
        "raw_log": r.raw_log,
    }


def extract_symbol(question: str) -> str | None:
    """
    Extract trading symbol from question.
    Symbols follow pattern: WORD-EQ, WORD-FUT, WORD-OPT
    """
    # Match only valid symbol patterns
    m = re.search(r"\b([A-Z][A-Z0-9]*-(?:EQ|FUT|OPT|CE|PE))\b", question)
    if m:
        return m.group(1)
    return None


def extract_order_number(question: str) -> str | None:
    """
    Extract order number from question.
    Order numbers follow pattern: 260XXXXXXXXXXX (14 digits starting with 260)
    """
    m = re.search(r"\b(260\d{11})\b", question)
    if m:
        return m.group(1)
    return None
