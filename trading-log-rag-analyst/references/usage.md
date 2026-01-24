# Trading Log RAG Usage Guide

This guide provides examples of how to query the trading log system using both SQL and semantic search.

## Common Query Patterns

### 1. Specific Order Analysis
To find the full history of a specific order:
- **Questions**: "What happened to order 26012345678901?", "Show me the timeline for order 260..."
- **Internal Action**: Call `get_order_lifecycle(order_number)`.

### 2. Status Filering
To find orders by their status:
- **Questions**: "Show me all cancelled orders for SBIN-EQ.", "How many orders were rejected today?"
- **Internal Action**: Call `get_orders_by_status([54])` or `fetch_relevant_data` with status filters.

### 3. Symbol Summary
To get an overview of activity for a symbol:
- **Questions**: "Summarize SBIN-EQ activity.", "How many orders were placed for RELIANCE-EQ?"
- **Internal Action**: Call `get_symbol_summary_by_status` or `sql_recent(symbol=...)`.

### 4. Semantic/Pattern Search (Vector)
To find unusual patterns or explanations:
- **Questions**: "Are there any suspicious rejection patterns?", "Why did so many orders fail recently?", "Find orders similar to the failed one for SBIN."
- **Internal Action**: Call `vector_search(question)`.

### 5. Hybrid Queries
Combining exact stats with semantic analysis:
- **Questions**: "Show me recent stats for SBIN and explain any anomalies.", "Summarize today's trades and find any weird delays."
- **Internal Action**: Call `hybrid(question, symbol=...)`.

## Example SQL Queries (Internal)

If you need to perform direct SQL queries on the `TradingLog` model:

```python
from sqlalchemy import select, func
from src.models import TradingLog
from src.db import SessionLocal

# Count orders by status
with SessionLocal() as session:
    stmt = select(TradingLog.order_status, func.count()).group_by(TradingLog.order_status)
    results = session.execute(stmt).all()

# Find orders with specific symbol
with SessionLocal() as session:
    stmt = select(TradingLog).where(TradingLog.trading_symbol == 'SBIN-EQ').limit(10)
    results = session.execute(stmt).scalars().all()
```

## Vector Search Configuration
- **Model**: `sentence-transformers/all-MiniLM-L6-v2` (or whatever is configured in `embedding.py`).
- **Collection**: `trading_logs` in Qdrant.
- **Payload**: Contains the full log detail and `text_summary`.
