"""EXPERIMENTAL SP-02. Run: env/bin/python spikes/concurrency/experiment.py"""

import collections
import multiprocessing
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from common import (Duplicate, Txn, create_atomic, find_duplicate, init_db,
                    is_busy_error, make_engine, utc_now)

N = 20


def attempt(fn) -> str:
    try:
        fn()
        return "inserted"
    except Duplicate:
        return "duplicate"
    except Exception as exc:
        return "busy" if is_busy_error(exc) else f"error:{type(exc).__name__}:{exc}"


def fresh_db(tmp, name):
    path = Path(tmp) / f"{name}.db"
    engine = make_engine(path)
    init_db(engine)
    return path, engine


def count(engine) -> int:
    with Session(engine) as s:
        return s.scalar(select(func.count()).select_from(Txn))


def run_threads(worker) -> collections.Counter:
    start, results = threading.Barrier(N, timeout=20), []

    def target():
        start.wait()
        results.append(attempt(worker))

    threads = [threading.Thread(target=target) for _ in range(N)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(results) == N
    return collections.Counter(results)


def insert_row(session):
    session.add(Txn(description="Uber ride", amount=-12.5, transaction_type="expense",
                    category="Other", timestamp=utc_now()))
    session.commit()


def split_transactions(engine, hook):
    """Lookup and insert in SEPARATE transactions."""
    def work():
        with Session(engine) as s:
            if find_duplicate(s, "Uber ride", -1250, utc_now()):
                raise Duplicate
        hook()
        with Session(engine) as s:
            insert_row(s)
    return work


def one_session(engine, hook):
    """One Session, lookup then insert, whatever the engine's BEGIN behaviour is."""
    def work():
        with Session(engine) as s:
            if find_duplicate(s, "Uber ride", -1250, utc_now()):
                raise Duplicate
            hook()
            insert_row(s)
    return work


def process_worker(path, start, queue):
    engine = make_engine(path)
    start.wait()
    queue.put(attempt(lambda: create_atomic(engine, "Uber ride", -1250)))


def run_processes(path) -> collections.Counter:
    ctx = multiprocessing.get_context("spawn")
    start, queue = ctx.Barrier(N, timeout=30), ctx.Queue()
    procs = [ctx.Process(target=process_worker, args=(path, start, queue)) for _ in range(N)]
    for p in procs:
        p.start()
    results = [queue.get(timeout=60) for _ in range(N)]
    for p in procs:
        p.join()
    return collections.Counter(results)


def report(label, counter, rows):
    other = {k: v for k, v in counter.items() if k not in ("inserted", "duplicate")}
    print(f"{label:<58} req={N} inserted={counter['inserted']:>2} "
          f"duplicate={counter['duplicate']:>2} other={dict(other) or 0} rows={rows}")


def main() -> int:
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        print("--- Experiment A: non-atomic (expected to be unsafe) ---")
        natural = collections.Counter()
        for i in range(30):
            _, engine = fresh_db(tmp, f"a_natural{i}")
            run_threads(split_transactions(engine, lambda: None))
            natural[count(engine)] += 1
        print(f"A1 natural race, split transactions, 30 runs: {{rows: runs}} = {dict(sorted(natural.items()))}")

        _, engine = fresh_db(tmp, "a_forced")
        gate = threading.Barrier(N, timeout=20)
        report("A2 SYNCHRONIZED race, split transactions",
               run_threads(split_transactions(engine, gate.wait)), count(engine))

        path, _ = fresh_db(tmp, "a_default")
        engine = create_engine(f"sqlite:///{path}", pool_size=N)  # stock pysqlite behaviour
        gate = threading.Barrier(N, timeout=20)
        report("A3 SYNCHRONIZED race, one Session, DEFAULT SQLAlchemy",
               run_threads(one_session(engine, gate.wait)), count(engine))

        path, _ = fresh_db(tmp, "a_deferred")
        engine = make_engine(path, pool_size=N)  # every thread holds a connection at the gate
        gate = threading.Barrier(N, timeout=20)
        began = time.monotonic()
        result = run_threads(one_session(engine, gate.wait))
        report("A4 SYNCHRONIZED, one Session, explicit BEGIN DEFERRED", result, count(engine))
        print(f"   A4 elapsed {time.monotonic() - began:.3f}s (busy_timeout is 5s: lock upgrade fails without waiting)")

        print("--- Experiment B: BEGIN IMMEDIATE ---")
        expected = collections.Counter(inserted=1, duplicate=N - 1)
        runs = []
        for label, hook, n in (("B1 threads", None, 25),
                               ("B2 threads, 20ms pause after lookup", lambda: time.sleep(0.02), 5)):
            for i in range(n):
                _, engine = fresh_db(tmp, f"b{len(runs)}")
                result = run_threads(lambda: create_atomic(engine, "Uber ride", -1250, after_lookup=hook))
                rows = count(engine)
                report(f"{label} run {i + 1}", result, rows)
                runs.append(result == expected and rows == 1)
        for i in range(3):
            path, engine = fresh_db(tmp, f"b_proc{i}")
            result = run_processes(path)
            rows = count(engine)
            report(f"B3 separate OS processes run {i + 1}", result, rows)
            runs.append(result == expected and rows == 1)
        ok = all(runs)
        print(f"PROTECTED RUNS PASSED: {sum(runs)}/{len(runs)}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
