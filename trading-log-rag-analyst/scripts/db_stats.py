from sqlalchemy import select, func
from src.db import SessionLocal
from src.models import TradingLog
from collections import Counter

def get_stats():
    with SessionLocal() as session:
        # Total records
        total_records = session.execute(select(func.count(TradingLog.id))).scalar()
        
        # Unique orders
        unique_orders = session.execute(select(func.count(func.distinct(TradingLog.noren_ord_num)))).scalar()
        
        # Unique symbols
        unique_symbols = session.execute(select(func.count(func.distinct(TradingLog.trading_symbol)))).scalar()
        
        # Status distribution
        status_stmt = select(TradingLog.order_status, func.count()).group_by(TradingLog.order_status)
        status_results = session.execute(status_stmt).all()
        status_dist = {str(r[0]): r[1] for r in status_results}
        
    return {
        "total_records": total_records,
        "unique_orders": unique_orders,
        "unique_symbols": unique_symbols,
        "status_distribution": status_dist
    }

if __name__ == "__main__":
    import json
    print(json.dumps(get_stats(), indent=2))
