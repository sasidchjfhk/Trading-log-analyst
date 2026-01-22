import sqlite3

conn = sqlite3.connect('trading_logs.db')
cursor = conn.cursor()

# Total count
cursor.execute('SELECT COUNT(*) FROM trading_logs')
print(f'Total rows: {cursor.fetchone()[0]}')

# Specific order
cursor.execute("SELECT noren_ord_num, seq_no, order_status, trading_symbol FROM trading_logs WHERE noren_ord_num = '26012000000880'")
rows = cursor.fetchall()
print(f'\nFound {len(rows)} records for order 26012000000880:')
for r in rows:
    print(r)

# Sample of distinct order numbers
cursor.execute('SELECT DISTINCT noren_ord_num FROM trading_logs LIMIT 10')
print('\nSample order numbers:')
for r in cursor.fetchall():
    print(r[0])

conn.close()
