"""EXPERIMENTAL: is an index beyond ix_transactions_timestamp justified?

Run: env/bin/python spikes/indexes/explain_indexes.py
"""

import random
import sqlite3
import time
from datetime import datetime, timedelta

FMT = "%Y-%m-%d %H:%M:%S"
NOW = datetime(2026, 12, 15, 12, 0, 0)
BOUNDS = ((NOW - timedelta(seconds=60)).strftime(FMT), NOW.strftime(FMT))

QUERIES = {
    "duplicate, paise expression": (
        "SELECT id, description FROM transactions WHERE timestamp > ? AND timestamp <= ? "
        "AND transaction_type = 'expense' AND CAST(ROUND(amount * 100) AS INTEGER) = -1250", BOUNDS),
    "duplicate, REAL equality": (
        "SELECT id, description FROM transactions WHERE timestamp > ? AND timestamp <= ? "
        "AND transaction_type = 'expense' AND amount = -12.5", BOUNDS),
    "one month": (
        "SELECT * FROM transactions WHERE timestamp >= ? AND timestamp < ?",
        ("2026-12-01 00:00:00", "2027-01-01 00:00:00")),
}


def build() -> sqlite3.Connection:
    rng = random.Random(1)
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE transactions (id INTEGER PRIMARY KEY AUTOINCREMENT, description TEXT,"
               " amount REAL, transaction_type TEXT, timestamp TIMESTAMP)")
    rows = []
    for _ in range(200_000):  # two years of history, amounts repeat often
        kind = rng.choice(["income", "expense"])
        amount = rng.choice([12.5, 40.0, 99.0, 250.0, rng.randint(1, 500000) / 100])
        when = (NOW - timedelta(seconds=rng.randint(0, 63_000_000))).strftime(FMT)
        rows.append(("x", amount if kind == "income" else -amount, kind, when))
    db.executemany("INSERT INTO transactions (description, amount, transaction_type, timestamp)"
                   " VALUES (?,?,?,?)", rows)
    return db


def main() -> None:
    db = build()
    for label, ddl in [
        ("no index", None),
        ("timestamp only", "CREATE INDEX ix_ts ON transactions (timestamp)"),
        ("timestamp + (type, amount, timestamp)",
         "CREATE INDEX ix_tat ON transactions (transaction_type, amount, timestamp)"),
    ]:
        if ddl:
            db.execute(ddl)
        pages = db.execute("PRAGMA page_count").fetchone()[0]
        print(f"=== {label} (database pages: {pages})")
        for name, (sql, params) in QUERIES.items():
            plan = "; ".join(r[3] for r in db.execute(f"EXPLAIN QUERY PLAN {sql}", params))
            runs = 5 if name == "one month" or not ddl else 2000
            began = time.perf_counter()
            for _ in range(runs):
                db.execute(sql, params).fetchall()
            micros = (time.perf_counter() - began) / runs * 1e6
            print(f"  {name:<28} {micros:>9.1f} us  {plan}")


if __name__ == "__main__":
    main()
