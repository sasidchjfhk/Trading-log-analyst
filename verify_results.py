
import sqlite3
import pandas as pd

def check_order(order_id):
    conn = sqlite3.connect('trading_logs.db')
    query = f"SELECT seq_no, noren_timestamp, order_status FROM trading_logs WHERE noren_ord_num = '{order_id}' ORDER BY noren_timestamp ASC, seq_no ASC"
    df = pd.read_sql_query(query, conn)
    print(f"Order {order_id} history:")
    print(df)
    conn.close()

def check_symbols():
    conn = sqlite3.connect('trading_logs.db')
    query = "SELECT DISTINCT trading_symbol FROM trading_logs ORDER BY trading_symbol ASC"
    df = pd.read_sql_query(query, conn)
    print("\nDistinct Symbols:")
    print(df.trading_symbol.tolist())
    conn.close()

def check_status_counts(start_time, end_time):
    conn = sqlite3.connect('trading_logs.db')
    query = f"SELECT order_status, COUNT(*) as count FROM trading_logs WHERE noren_timestamp BETWEEN {start_time} AND {end_time} GROUP BY order_status"
    df = pd.read_sql_query(query, conn)
    print(f"\nStatus Counts between {start_time} and {end_time}:")
    print(df)
    conn.close()

def check_rejected_orders():
    conn = sqlite3.connect('trading_logs.db')
    query = "SELECT noren_ord_num, trading_symbol, qty_to_fill, price_to_fill, order_status, noren_timestamp FROM trading_logs WHERE order_status = 88"
    df = pd.read_sql_query(query, conn)
    print("\nRejected Orders (Status 88):")
    print(df)
    conn.close()

if __name__ == "__main__":
    check_order('26012000000880')
    check_symbols()
    # Using the timestamps from the previous response for status count check: 1769212800 to 1769225806
    check_status_counts(1769212800, 1769225806)
    check_rejected_orders()
