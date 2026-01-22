from sqlalchemy import BigInteger, Column, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class TradingLog(Base):
    __tablename__ = "trading_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)

    noren_ord_num = Column(String(64), index=True)
    seq_no = Column(Integer, index=True)

    noren_timestamp = Column(BigInteger, index=True)
    exch_timestamp = Column(BigInteger, index=True)

    account_id = Column(String(64), index=True)
    user_id = Column(String(64), index=True)
    trading_symbol = Column(String(64), index=True)
    exchange = Column(String(32), index=True)

    trans_type = Column(String(8), index=True)
    order_status = Column(Integer, index=True)
    report_type = Column(Integer, index=True)

    price_to_fill = Column(BigInteger)
    qty_to_fill = Column(Integer)

    text_summary = Column(Text)
    raw_log = Column(Text)

    __table_args__ = (
        UniqueConstraint("noren_ord_num", "seq_no", name="uix_noren_seq"),
    )
