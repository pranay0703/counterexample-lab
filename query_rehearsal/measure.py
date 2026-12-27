"""Compare two SQLite index configurations on the same small logical fixture."""

import math
import re
import sqlite3
from contextlib import closing

VERSION = sqlite3.sqlite_version
MAX_STEPS = 50000


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(
        "[A-Za-z_][A-Za-z_0-9]{0,47}", value
    ):
        raise ValueError("invalid SQL identifier")
    return '"' + value + '"'


def cell(value):
    if value is None or (type(value) is int and -(2**63) <= value < 2**63):
        return value
    if type(value) is float and math.isfinite(value):
        return value
    if isinstance(value, str) and len(value.encode()) <= 4096:
        return value
    if (
        isinstance(value, dict)
        and value.keys() == {"blob"}
        and isinstance(value["blob"], str)
        and len(value["blob"]) <= 8192
    ):
        return bytes.fromhex(value["blob"])
    raise ValueError("invalid cell type or value exceeds limit")


def tagged(value):
    if value is None:
        return ("null", "")
    if isinstance(value, bytes):
        return ("blob", value.hex())
    if isinstance(value, str):
        return ("text", value)
    if isinstance(value, int):
        return ("integer", str(value))
    if isinstance(value, float) and math.isfinite(value):
        return ("real", value.hex())
    raise ValueError("unsupported result value")


def validate(spec):
    if not isinstance(spec, dict) or set(spec) != {
        "tables",
        "baseline",
        "candidate",
        "query",
        "min_step_delta",
    }:
        raise ValueError(
            "expected tables, baseline, candidate, query and min_step_delta"
        )
    tables = spec["tables"]
    if not isinstance(tables, dict) or not 1 <= len(tables) <= 4:
        raise ValueError("expected one to four tables")
    count = 0
    for name, table in tables.items():
        identifier(name)
        if not isinstance(table, dict) or set(table) != {"columns", "rows"}:
            raise ValueError("expected columns and rows")
        columns, rows = table["columns"], table["rows"]
        if (
            not isinstance(columns, list)
            or not 1 <= len(columns) <= 12
            or not isinstance(rows, list)
        ):
            raise ValueError("expected 1..12 columns and a row array")
        for col in columns:
            identifier(col)
        count += len(rows)
        if count > 10:
            raise ValueError("at most ten input rows in total")
        for row in rows:
            if not isinstance(row, list) or len(row) != len(columns):
                raise ValueError("wrong row width")
            for v in row:
                cell(v)
    for config in ("baseline", "candidate"):
        indexes = spec[config]
        if not isinstance(indexes, list) or len(indexes) > 4:
            raise ValueError("expected up to four indexes")
        for index in indexes:
            if not isinstance(index, dict) or set(index) != {"table", "columns"}:
                raise ValueError("expected index table and columns")
            cols = index["columns"]
            if (
                not isinstance(cols, list)
                or not 1 <= len(cols) <= 12
                or any(c not in tables[index["table"]]["columns"] for c in cols)
            ):
                raise ValueError("unknown or empty index key")
    if type(spec["min_step_delta"]) is not int or spec["min_step_delta"] <= 0:
        raise ValueError("min_step_delta must be a positive integer")
    query = spec["query"]
    if (
        not isinstance(query, str)
        or len(query) > 4096
        or not re.match(r"\s*SELECT\b", query, re.I)
    ):
        raise ValueError("expected a SELECT query up to 4096 characters")


def count_run(db, query):
    steps = 0

    def progress():
        nonlocal steps
        steps += 1
        return steps > MAX_STEPS

    answer = []
    budget = 65536
    db.set_progress_handler(progress, 1)
    try:
        for row in db.execute(query):
            record = tuple(map(tagged, row))
            budget -= sum(len(v.encode()) + len(k) for k, v in record)
            if budget < 0 or len(answer) >= 256:
                raise ValueError("answer exceeds measurement budget")
            answer.append(record)
    finally:
        db.set_progress_handler(None, 0)
    return {"answer": sorted(answer), "steps": steps}


def measure(spec, config):
    with closing(sqlite3.connect(":memory:", cached_statements=0)) as db:
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 65536)
        db.execute("PRAGMA temp_store=MEMORY")
        for name, table in spec["tables"].items():
            cols = table["columns"]
            db.execute(
                f"CREATE TABLE {identifier(name)} ({','.join(map(identifier, cols))})"
            )
            db.executemany(
                f"INSERT INTO {identifier(name)} VALUES ({','.join('?' for _ in cols)})",
                [tuple(map(cell, row)) for row in table["rows"]],
            )
        for i, index in enumerate(spec[config]):
            db.execute(
                f"CREATE INDEX idx_{i} ON {identifier(index['table'])} ({','.join(map(identifier, index['columns']))})"
            )
        db.commit()
        db.execute("PRAGMA query_only=ON")
        query = spec["query"]
        plan = db.execute("EXPLAIN QUERY PLAN " + query).fetchall()
        return {"plan": plan, **count_run(db, query)}


def compare(spec):
    validate(spec)
    result = {}
    for config in ("baseline", "candidate"):
        run = measure(spec, config)
        if run != measure(spec, config):
            raise ValueError(
                "unstable plan, answer or step count across fresh databases"
            )
        result[config] = run
    result["delta"] = result["candidate"]["steps"] - result["baseline"]["steps"]
    return result
