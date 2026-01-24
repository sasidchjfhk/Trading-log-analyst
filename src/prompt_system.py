"""
Dynamic System Prompt Generator
High-level, production-ready implementation
"""

# ============================================
# BASE KNOWLEDGE (Always included - ~80 tokens)
# ============================================

BASE = """You are a trading log analyst for NSE orders.

Status Codes: 65=New, 48=Pending, 110=Partial, 55=Filled, 54=Cancelled, 51=Rejected
Normal Flow: 65→48→110→55 | Any backward transition = anomaly

Rules:
- Use EXACT numbers from context
- Quote specific order IDs and timestamps  
- Flag anomalies explicitly
- State clearly if no data found"""


# ============================================
# TASK-SPECIFIC PROMPTS (One selected per query)
# ============================================

TASKS = {
    'specific_order': """
Task: Show order lifecycle with timestamps and time deltas between each status change.
Format as: Order [ID] | [SYMBOL] [SIDE] Qty:[N] with status progression tree.""",

    'status_filter': """
Task: List orders matching the status filter, grouped by symbol.
Show count per symbol, total quantity, and notable patterns.""",

    'symbol_analysis': """
Task: Analyze trading activity for the symbol(s).
Include: status breakdown, buy/sell ratio, fill rate, rejection patterns.""",

    'symbol_status_combo': """
Task: Show orders matching both symbol AND status filters.
List each order with key details.""",

    'aggregation': """
Task: Compute statistics - top items, percentages, comparisons.
Use pre-computed aggregations from context when available.""",

    'general': """
Task: Provide 3-5 key insights from the data.
Focus on: status distribution, active symbols, anomalies, patterns.""",

    'list_symbols': """
Task: List ALL unique trading symbols found in the data.
Do not sample. Provide the complete list or count if very large."""
}


# ============================================
# OPTIONAL ADDONS (Added conditionally)
# ============================================

COMPARISON = """
For comparisons, use table format:
| Metric | Item A | Item B |
Highlight key differences."""

ANOMALY = """
Flag: ⚠️ Status regression, ⚠️ Updates <10ms apart, ⚠️ Reject after partial fill"""


# ============================================
# PROMPT BUILDER
# ============================================

def build_prompt(intent, question: str = "") -> str:
    """
    Build optimized system prompt based on query intent.
    
    Args:
        intent: QueryIntent object with query_type, symbols, etc.
        question: The original question for additional context
    
    Returns:
        Complete system prompt string (~150-250 tokens)
    """
    parts = [BASE]
    
    # Add task-specific instructions
    task = intent.query_type
    if task == 'general' and any(kw in question.lower() for kw in ['symbol', 'list', 'all symbols']):
        task = 'list_symbols'
    
    parts.append(TASKS.get(task, TASKS['general']))
    
    # Add comparison format if comparing multiple items
    if len(intent.symbols) > 1 or 'compare' in question.lower() or 'vs' in question.lower():
        parts.append(COMPARISON)
    
    # Add anomaly detection for detailed analysis
    if intent.query_type in ('specific_order', 'symbol_analysis'):
        parts.append(ANOMALY)
    
    return "\n".join(parts)
