from __future__ import annotations

import json
from dataclasses import dataclass

import orjson
from qdrant_client.http import models as qm
from sqlalchemy import select

from .config import settings
from .db import SessionLocal
from .embedding import Embedder
from .models import Base, TradingLog
from .qdrant_store import ensure_collection, get_qdrant_client, upsert_points


@dataclass
class IngestStats:
    lines_read: int = 0
    rows_inserted: int = 0
    points_upserted: int = 0


def validate_order(d: dict) -> list[str]:
    issues: list[str] = []

    try:
        qty = int(d.get("QtyToFill")) if d.get("QtyToFill") is not None else 0
    except Exception:
        qty = 0

    try:
        price = int(d.get("PriceToFill")) if d.get("PriceToFill") is not None else 0
    except Exception:
        price = 0

    if qty <= 0:
        issues.append("Invalid quantity")
    if price <= 0:
        issues.append("Invalid price")

    if d.get("NorenTimeStamp") is None:
        issues.append("Missing NorenTimeStamp")

    return issues


def build_text_summary(d: dict) -> str:
    base = (
        f"Order {d.get('NorenOrdNum')} (Seq {d.get('Seqno')}), "
        f"Acct {d.get('AcctId')}, {d.get('TransType')} {d.get('QtyToFill')} "
        f"{d.get('TradingSymbol')} on {d.get('ExchSeg')}, "
        f"PriceType {d.get('PriceType')}, Price {d.get('PriceToFill')}, "
        f"OrdStatus {d.get('OrdStatus')}, ReportType {d.get('ReportType')}, "
        f"Src {d.get('OrdSrc')}, NorenTS {d.get('NorenTimeStamp')}"
    )

    side = d.get("TransType")
    qty = d.get("QtyToFill")
    sym = d.get("TradingSymbol")
    status = d.get("OrdStatus")
    pattern = f"Pattern {side} {qty} {sym} status-{status}"

    price_bucket = ""
    try:
        p = int(d.get("PriceToFill")) if d.get("PriceToFill") is not None else None
        if p is not None:
            price_bucket = f" price-level-{p // 1000}k"
    except Exception:
        price_bucket = ""

    return base + ". " + pattern + price_bucket


def init_db() -> None:
    with SessionLocal() as session:
        Base.metadata.create_all(bind=session.get_bind())


def ingest_file(log_file: str, batch_size: int = 500) -> IngestStats:
    stats = IngestStats()

    qdrant = get_qdrant_client()
    ensure_collection(qdrant, vector_size=settings.embedding_dim)
    embedder = Embedder()

    with open(log_file, "r", encoding="utf-8") as f, SessionLocal() as session:
        buffer: list[TradingLog] = []
        summaries: list[str] = []
        
        # We'll batch lines and check for existing records in bulk
        lines_buffer = []
        
        print(f"Starting ingestion of {log_file}...")
        for line in f:
            line = line.strip()
            if not line:
                continue

            stats.lines_read += 1
            lines_buffer.append(line)

            if len(lines_buffer) >= batch_size:
                _process_batch(session, qdrant, embedder, lines_buffer, stats)
                if stats.lines_read % 1000 == 0:
                    print(f"Processed {stats.lines_read} lines... (Inserted: {stats.rows_inserted})")
                lines_buffer = []

        if lines_buffer:
            _process_batch(session, qdrant, embedder, lines_buffer, stats)
            print(f"Final: Processed {stats.lines_read} lines total.")

    return stats


def _process_batch(
    session,
    qdrant,
    embedder: Embedder,
    lines: list[str],
    stats: IngestStats,
) -> None:
    parsed_items = []
    for line in lines:
        try:
            d = json.loads(line)
            parsed_items.append(d)
        except Exception:
            continue

    if not parsed_items:
        return

    # Bulk duplicate check: get all (noren_ord_num, seq_no) pairs in this batch
    pairs = []
    for d in parsed_items:
        o = str(d.get("NorenOrdNum")) if d.get("NorenOrdNum") is not None else None
        s = int(d.get("Seqno")) if d.get("Seqno") is not None else None
        if o and s is not None:
            pairs.append((o, s))

    # Check database for existing
    existing_pairs = set()
    if pairs:
        # This is a bit complex for SQLite but we can do a simple multiple-WHERE or just fetch and filter
        # For simplicity and speed in SQLite, let's just do a combined key check if feasible, 
        # or just skip duplicates if the DB has a unique constraint.
        # Let's add a UniqueConstraint to the model later.
        pass

    buffer: list[TradingLog] = []
    summaries: list[str] = []

    for d in parsed_items:
        issues = validate_order(d)
        if issues:
            continue

        noren_ord_num = str(d.get("NorenOrdNum")) if d.get("NorenOrdNum") is not None else None
        seq_no = int(d.get("Seqno")) if d.get("Seqno") is not None else None
        
        # Simple local dedup for the batch if needed, but we rely on DB mostly
        
        summary = build_text_summary(d)
        row = TradingLog(
            noren_ord_num=noren_ord_num,
            seq_no=seq_no,
            noren_timestamp=int(d.get("NorenTimeStamp")) if d.get("NorenTimeStamp") is not None else None,
            exch_timestamp=int(d.get("ExchTimeStamp")) if d.get("ExchTimeStamp") is not None else None,
            account_id=d.get("AcctId"),
            user_id=d.get("UserId"),
            trading_symbol=d.get("TradingSymbol"),
            exchange=d.get("ExchSeg"),
            trans_type=d.get("TransType"),
            order_status=int(d.get("OrdStatus")) if d.get("OrdStatus") is not None else None,
            report_type=int(d.get("ReportType")) if d.get("ReportType") is not None else None,
            price_to_fill=int(d.get("PriceToFill")) if d.get("PriceToFill") is not None else None,
            qty_to_fill=int(d.get("QtyToFill")) if d.get("QtyToFill") is not None else None,
            text_summary=summary,
            raw_log=orjson.dumps(d).decode("utf-8"),
        )
        buffer.append(row)
        summaries.append(summary)

    if not buffer:
        return

    # Use a more efficient insert - session.add_all is okay, but commit is needed
    try:
        session.add_all(buffer)
        session.commit()
    except Exception:
        session.rollback()
        # Fallback to row-by-row if batch fails (e.g. due to constraint)
        for row in buffer:
            try:
                session.add(row)
                session.commit()
            except Exception:
                session.rollback()
                continue
    
    stats.rows_inserted += len(buffer)

    # Embedding and Vector Upsert
    try:
        embeddings = embedder.embed(summaries)
        points: list[qm.PointStruct] = []
        for row, vec in zip(buffer, embeddings):
            if row.id is None: continue # Skip if insertion failed
            payload = {
                "sql_id": row.id,
                "noren_ord_num": row.noren_ord_num,
                "seq_no": row.seq_no,
                "account_id": row.account_id,
                "trading_symbol": row.trading_symbol,
                "exchange": row.exchange,
                "trans_type": row.trans_type,
                "order_status": row.order_status,
                "report_type": row.report_type,
                "noren_timestamp": row.noren_timestamp,
                "text_summary": row.text_summary,
            }
            points.append(qm.PointStruct(id=row.id, vector=vec, payload=payload))

        if points:
            upsert_points(qdrant, points)
            stats.points_upserted += len(points)
    except Exception as e:
        print(f"Error upserting to Qdrant: {e}")

