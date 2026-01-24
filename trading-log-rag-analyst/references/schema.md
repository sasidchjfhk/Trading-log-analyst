# Trading Log Database Schema & Status Codes

## Database Schema (`trading_logs` table)

| Column | Type | Description |
|---|---|---|
| `id` | Integer | Primary Key (Autoincrement) |
| `noren_ord_num` | String(64) | Order Number (e.g. 260XXXXXXXXXXX) |
| `seq_no` | Integer | Sequence Number for status updates |
| `noren_timestamp` | BigInteger | Record timestamp |
| `exch_timestamp` | BigInteger | Exchange execution timestamp |
| `account_id` | String(64) | Account ID |
| `user_id` | String(64) | User ID |
| `trading_symbol` | String(64) | Trading Symbol (e.g. SBIN-EQ, NIFTY-FUT) |
| `exchange` | String(32) | Exchange name (NSE, BSE, etc.) |
| `trans_type` | String(8) | Transaction type (B, S) |
| `order_status` | Integer | Status Code |
| `report_type` | Integer | Report Type |
| `price_to_fill` | BigInteger | Order price |
| `qty_to_fill` | Integer | Order quantity |
| `text_summary` | Text | Human readable summary of the log |
| `raw_log` | Text | Original JSON log string |

## Status Codes Mapping

| Code | Name | Category |
|---|---|---|
| 65 | New/Accepted | Active |
| 48 | Pending/Working | Active |
| 110 | Partially Filled | Active |
| 55 | Filled | Terminal |
| 54 | Cancelled | Terminal |
| 51 | Rejected | Terminal |
| 88 | Exchange Rejected | Terminal |
| 87 | Rejected by Broker | Terminal |
| 10 | After Market Order | - |
| 17 | Trigger Pending | - |
| 20 | AMO Req Received | - |
| 98 | Trade/Execution | - |

### Status Keywords
- **Cancelled**: 54
- **Rejected**: 51, 88, 87
- **Filled**: 55, 98
- **Partially Filled**: 110
- **Pending/New**: 48, 65
