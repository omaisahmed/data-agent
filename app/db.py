"""SQLite access that can only read."""
import os
import random
import sqlite3
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

MAX_ROWS = 50
TIMEOUT_SECONDS = 3
ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION,
           sqlite3.SQLITE_RECURSIVE}


def seed(path: str) -> None:
    """Create a made-up shop database (same data every time)."""
    if Path(path).exists():
        return
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(7)
    # Build in a temporary file, then rename, so no request sees a half-made database.
    handle, temporary = tempfile.mkstemp(dir=Path(path).parent, suffix=".tmp")
    os.close(handle)
    con = sqlite3.connect(temporary)
    con.executescript("""
        CREATE TABLE products(id INTEGER PRIMARY KEY, name TEXT, category TEXT, price REAL);
        CREATE TABLE orders(id INTEGER PRIMARY KEY, product_id INTEGER REFERENCES products(id),
                            quantity INTEGER, city TEXT, order_date TEXT);
    """)
    products = [("Keyboard", "Accessories", 25.0), ("Mouse", "Accessories", 12.0),
                ("Monitor", "Displays", 140.0), ("Laptop", "Computers", 650.0),
                ("Headset", "Audio", 40.0)]
    con.executemany("INSERT INTO products(name, category, price) VALUES (?,?,?)", products)
    con.executemany(
        "INSERT INTO orders(product_id, quantity, city, order_date) VALUES (?,?,?,?)",
        [(rng.randint(1, 5), rng.randint(1, 4), rng.choice(["Karachi", "Lahore", "Islamabad"]),
          (date(2026, 1, 1) + timedelta(days=rng.randrange(330))).isoformat()) for _ in range(500)])
    con.commit()
    con.close()
    os.replace(temporary, path)


def connect(path: str) -> sqlite3.Connection:
    return sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)


def schema(path: str) -> str:
    con = connect(path)
    try:
        return "\n".join(r[0] for r in con.execute("SELECT sql FROM sqlite_master WHERE type='table'"))
    finally:
        con.close()


def overview(path: str) -> list[dict]:
    con = connect(path)
    try:
        tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        return [{"name": t,
                 "columns": [r[1] for r in con.execute(f'PRAGMA table_info("{t}")')],
                 "rows": con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]} for t in tables]
    finally:
        con.close()


def run_query(path: str, sql: str) -> dict:
    con = connect(path)
    try:
        # Two layers: the file is opened read-only, and only read operations are authorised.
        con.set_authorizer(lambda action, *_: sqlite3.SQLITE_OK if action in ALLOWED
                           else sqlite3.SQLITE_DENY)
        deadline = time.monotonic() + TIMEOUT_SECONDS
        con.set_progress_handler(lambda: time.monotonic() > deadline, 1000)
        con.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 100_000)
        cursor = con.execute(sql)  # execute() refuses more than one statement
        if cursor.description is None:
            raise sqlite3.DatabaseError("Only SELECT queries are allowed")
        rows = cursor.fetchmany(MAX_ROWS + 1)
        return {"columns": [c[0] for c in cursor.description],
                "rows": [list(r) for r in rows[:MAX_ROWS]],
                "truncated": len(rows) > MAX_ROWS}
    finally:
        con.close()
