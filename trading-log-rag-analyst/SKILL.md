---
name: trading-log-rag-analyst
description: >
  Specialized assistant for analyzing trading logs using Hybrid RAG (SQL + Qdrant Vector Search).
  Use when a user needs to: (1) Query trading logs for specific order numbers, symbols, or statuses,
  (2) Analyze order lifecycles and timelines, (3) Perform semantic search for trading patterns or anomalies,
  (4) Get statistical summaries of trading activity.
---


# Trading Log RAG Analyst

This skill enables Claude to interact with a specialized trading log analysis system that combines SQL for exact data retrieval and Qdrant for semantic search.

## Overview

The system ingests line-delimited JSON trading logs (like `Journal.log`) and provides a hybrid query engine to answer complex trading questions.

## Core Workflows

### 1. Order History & Lifecycle
When a user provides a 14-digit order number (starting with `260`):
- Extract the order number using: `re.findall(r'\b(260\d{11})\b', question)`
- Retrieve the full timeline of status updates to understand how the order progressed from "New" to "Filled" or "Cancelled".

### 2. Status & Symbol Filtering
Identify symbols (e.g., `SBIN-EQ`, `NIFTY-FUT`) and status keywords (e.g., `rejected`, `cancelled`) in the user's query.
- Use the predefined status code mappings to perform exact SQL filters.
- Symbols usually follow the pattern: `[ALPHANUMERIC]-[INSTRUMENT_TYPE]` (EQ, FUT, OPT, CE, PE).

### 3. Semantic Pattern Analysis
For questions about "why" things happened, "unusual" behavior, or "suspicious" patterns:
- Leverage the Vector Search capabilities to find similar log entries or explanations.
- The `text_summary` field in the logs provides a human-readable interpretation of the raw trading data.

### 4. Hybrid Analysis
Combine SQL statistical summaries (e.g., "Total 50 rejected orders") with Vector Search patterns (e.g., "Most of these were due to price out of range errors").

## Resources & Guides

- **Database & Status Codes**: See [schema.md](references/schema.md) for table structure and status code mappings.
- **Example Queries**: See [usage.md](references/usage.md) for question patterns and internal function calls.

## Probing Questions
If a query is ambiguous, consider asking:
- "Are you looking for a specific order number or a general pattern?"
- "Which symbols or instruments should I focus on?"
- "Are you interested in a specific time range or status (like rejected or cancelled)?"
