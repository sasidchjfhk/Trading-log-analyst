from __future__ import annotations

import argparse

from .ingest import ingest_file, init_db


def main() -> None:
    parser = argparse.ArgumentParser(prog="trading-log-hybrid-rag")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init-db")

    ing = sub.add_parser("ingest")
    ing.add_argument("--log-file", required=True)
    ing.add_argument("--batch-size", type=int, default=256)

    args = parser.parse_args()

    if args.cmd == "init-db":
        init_db()
        print("DB initialized")
        return

    if args.cmd == "ingest":
        stats = ingest_file(args.log_file, batch_size=args.batch_size)
        print(
            f"lines_read={stats.lines_read} rows_inserted={stats.rows_inserted} points_upserted={stats.points_upserted}"
        )
        return


if __name__ == "__main__":
    main()
