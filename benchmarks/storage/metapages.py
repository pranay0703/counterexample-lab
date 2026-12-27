"""Capture a real LMDB root-page rotation and audit modeled flush plans."""

import struct
from pathlib import Path
from tempfile import TemporaryDirectory

from catalog import records

from save_recovery import crashes, portfolio


def capture():
    import lmdb

    with TemporaryDirectory() as tmp, lmdb.open(tmp, map_size=4 << 20) as db:
        page_size = db.stat()["psize"]

        def snapshot():
            with (Path(tmp) / "data.mdb").open("rb") as file:
                header = file.read(2 * page_size)
            result = []
            for start in (0, page_size):
                if struct.unpack_from("<II", header, start + 16) != (0xBEEFC0DE, 1):
                    raise ValueError(
                        "requires 64-bit little-endian LMDB v1 data format"
                    )
                result.append(struct.unpack_from("<Q", header, start + 144)[0])
            if max(result) != db.info()["last_txnid"]:
                raise RuntimeError("metadata differs from committed transaction ID")
            return result

        trace = [snapshot()]
        inputs = records()
        for i in range(0, len(inputs), 40):
            with db.begin(write=True) as tx:
                for _, key, origin, updated in inputs[i : i + 40]:
                    tx.put(key.encode(), (origin + "," + updated).encode())
            trace.append(snapshot())
        if db.stat()["entries"] != len(inputs):
            raise RuntimeError("missing LMDB inputs")
        return trace


def protocol(trace, visible):
    slots = ["meta0", "meta1"]
    label = str if visible else lambda _: "valid"
    saves = []
    barriers = []
    for i, (before, after) in enumerate(zip(trace, trace[1:], strict=False), 1):
        changes = [j for j in range(2) if after[j] != before[j]]
        if len(changes) != 1 or after[changes[0]] != i:
            raise ValueError("expected one new transaction identifier per commit")
        saves.append([[slots[changes[0]], label(i)]])
        for targets in (slots[:1], slots[1:], slots):
            barriers.append({"after": i, "flush": targets, "cost": len(targets)})
    return {
        "initial": dict.fromkeys(slots, label(0)),
        "readable": slots,
        "saves": saves,
        "barriers": barriers,
    }


def numpy_plans(spec):
    """Enumerate a Boolean matrix of plans by crash, grouped by visible labels."""
    import numpy as np

    worlds = list(crashes(spec))
    planned = spec["barriers"]
    n = len(planned)
    bits = np.arange(1 << n, dtype=np.int32)
    allowed = (
        bits[:, None] & np.array([c.excluded_by for c in worlds], dtype=np.int32)
    ) == 0
    safe = np.ones(bits.size, dtype=bool)
    for view in {c.visible for c in worlds}:
        possible = np.zeros_like(safe)
        for name in spec["readable"]:
            wrong = [
                i
                for i, c in enumerate(worlds)
                if c.visible == view and name not in c.eligible
            ]
            possible |= ~allowed[:, wrong].any(axis=1)
        safe &= possible
    selected = bits[safe]
    used = (selected[:, None] & (1 << np.arange(n))) != 0
    # Probe single deletions of each selected plan in the feasible array.
    removable = used & safe[selected[:, None] ^ (1 << np.arange(n))]
    minimal = []
    for row in used[~removable.any(axis=1)]:
        ids = np.flatnonzero(row).tolist()
        minimal.append((sum(planned[i]["cost"] for i in ids), len(ids), ids))
    minimal.sort()
    return {
        "total_plans": len(bits),
        "safe_plans": len(selected),
        "mandatory": np.flatnonzero(used.all(axis=0)).tolist() if len(selected) else [],
        "minimum_cost": minimal[0][0] if minimal else None,
        "alternatives": [{"cost": cost, "selected": ids} for cost, _, ids in minimal],
    }


def prepare():
    trace = capture()
    scenarios = [protocol(trace, visible) for visible in (True, False)]

    def run(method):
        return [method(s) for s in scenarios]

    return {"bitsets": lambda: run(portfolio), "numpy": lambda: run(numpy_plans)}, {
        "recorded_page_ids": trace,
        "input_records": len(records()),
        "safe_plans": [n["safe_plans"] for n in run(portfolio)],
        "plans_each": 4096,
    }
