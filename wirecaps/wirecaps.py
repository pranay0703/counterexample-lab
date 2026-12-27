"""Find a shortest shared DEFLATE dictionary under hard per-file byte limits."""

import argparse
import json
import zlib
from itertools import combinations, permutations
from pathlib import Path

DEMO = {
    "atoms": ["customer_id", "customer_name"],
    "files": [
        {"text": "customer_name14", "cap": 6},
        {"text": "customer_id:79", "cap": 8},
    ],
}


def encode(payload, dictionary):
    compressor = zlib.compressobj(level=9, wbits=-15, zdict=dictionary)
    blob = compressor.compress(payload) + compressor.flush()
    reader = zlib.decompressobj(wbits=-15, zdict=dictionary)
    if (
        reader.decompress(blob) + reader.flush() != payload
        or not reader.eof
        or reader.unused_data
    ):
        raise RuntimeError("DEFLATE round trip failed")
    return blob


def _inputs(spec, base, limit):
    atoms = spec["atoms"]
    files = spec["files"]
    if (
        not isinstance(atoms, list)
        or len(atoms) > 6
        or not all(isinstance(a, str) and a for a in atoms)
    ):
        raise ValueError("supply 0..6 nonempty string atoms")
    atoms = [s.encode() for s in atoms]
    if sum(map(len, atoms)) > 32768 or len(set(atoms)) != len(atoms):
        raise ValueError("use distinct atoms totalling at most 32768 bytes")
    if not isinstance(files, list) or not 1 <= len(files) <= limit:
        raise ValueError(f"supply 1..{limit} files")
    payloads = []
    caps = []
    for f in files:
        if type(f["cap"]) is not int or f["cap"] < 0:
            raise ValueError("caps must be nonnegative integers")
        if ("text" in f) == ("path" in f):
            raise ValueError("supply either text or path per file")
        if "path" in f:
            with (base / f["path"]).open("rb") as stream:
                payload = stream.read(32769)
        elif isinstance(f["text"], str):
            payload = f["text"].encode()
        else:
            raise ValueError("expected a string")
        if len(payload) > 32768:
            raise ValueError("maximum payload size is 32768 bytes")
        payloads.append(payload)
        caps.append(f["cap"])

    return atoms, payloads, caps


def _orders(atoms):
    for n in range(len(atoms) + 1):
        yield from permutations(range(len(atoms)), n)


def provision(spec, base=Path(".")):
    """Install one dictionary for the whole workload, including oversized frames."""
    atoms, payloads, caps = _inputs(spec, base, 256)
    best = None
    candidates = streams = 0
    for order in _orders(atoms):
        candidates += 1
        dictionary = b"".join(atoms[i] for i in order)
        misses = excess = payload = 0
        sizes = []
        for data, cap in zip(payloads, caps, strict=True):
            size = len(encode(data, dictionary))
            streams += 1
            sizes.append(size)
            payload += size
            misses += size > cap
            excess += max(0, size - cap)
            # Unseen frames cannot undo misses or excess. Each requires at
            # least two raw DEFLATE bytes, even for an empty final block.
            remaining = len(payloads) - len(sizes)
            lower = payload + 2 * remaining + len(dictionary)
            score = (misses, excess, lower, len(dictionary), order)
            if best is not None and score >= best:
                break
        else:
            best = score
            plan = {
                "order": order,
                "dictionary_hex": dictionary.hex(),
                "sizes": sizes,
                "misses": misses,
                "excess": excess,
                "payload": payload,
                "dictionary_bytes": len(dictionary),
                "total": payload + len(dictionary),
            }
    return {
        "zlib": zlib.ZLIB_RUNTIME_VERSION,
        "objective": "shared",
        "candidates": candidates,
        "streams": streams,
        "caps": caps,
        "plan": plan,
    }


def solve(spec, base=Path("."), *, objective="dictionary"):
    if objective == "shared":
        return provision(spec, base)
    if objective not in ("dictionary", "payload", "total"):
        raise ValueError("unknown byte objective")
    atoms, payloads, caps = _inputs(spec, base, 10)

    def materialize(order):
        return b"".join(atoms[i] for i in order)

    def measure(order):
        dictionary = materialize(order)
        sizes = [len(encode(p, dictionary)) for p in payloads]
        failures = sum(1 << i for i, n in enumerate(sizes) if n > caps[i])
        return {
            "order": order,
            "bytes": len(dictionary),
            "sizes": sizes,
            "failure_mask": failures,
        }

    def preference(row):
        size, payload = row["bytes"], sum(row["sizes"])
        if objective == "payload":
            return payload, size, row["order"]
        if objective == "total":
            return payload + size, size, row["order"]
        return size, payload, row["order"]

    # In the default mode dictionary size dominates all other objectives. Enumerate the grammar
    # cheaply, then compress one size layer at a time. Empty comes first.
    orders = [(sum(len(atoms[i]) for i in order), order) for order in _orders(atoms)]
    orders.sort()
    rows = []
    solution = None
    for length, order in orders:
        if solution:
            if objective == "dictionary" and length > solution["bytes"]:
                break
            # Even an empty raw DEFLATE message needs a block header and terminator.
            if (
                objective == "total"
                and length + 2 * len(payloads) > preference(solution)[0]
            ):
                break
        row = measure(order)
        rows.append(row)
        if not row["failure_mask"] and (
            solution is None or preference(row) < preference(solution)
        ):
            # The lexicographically earliest equal-length order wins ties.
            solution = row
    report = {
        "zlib": zlib.ZLIB_RUNTIME_VERSION,
        "objective": objective,
        "candidates": len(orders),
        "measured": len(rows),
        "caps": caps,
        "baseline": rows[0]["sizes"],
    }
    if solution:
        report["solution"] = solution
        report["dictionary_hex"] = materialize(solution["order"]).hex()
        return report

    rows.sort(key=preference)

    # For a fixed dictionary, exceeding file i's shortfall cannot help
    # any other file. The coordinatewise minimum feasible cap increases
    # therefore suffice to optimize over all possible relaxation vectors.
    def shortfall(row):
        return [
            max(0, size - cap) for size, cap in zip(row["sizes"], caps, strict=True)
        ]

    def rank(row):
        amounts = shortfall(row)
        # Ties fall through to the existing dictionary preference via stable min.
        return sum(amounts), max(amounts), row["failure_mask"].bit_count()

    repair = min(rows, key=rank)
    report["minimum_extra_bytes"] = {
        "total": rank(repair)[0],
        "increase": shortfall(repair),
        "dictionary_hex": materialize(repair["order"]).hex(),
        "order": repair["order"],
        "sizes": repair["sizes"],
    }
    masks = sorted({r["failure_mask"] for r in rows})
    for count in range(1, len(payloads) + 1):
        for subset in combinations(range(len(payloads)), count):
            bits = sum(1 << i for i in subset)
            if all(bits & m for m in masks):
                report["minimum_conflict"] = subset
                report["failure_masks"] = masks
                report["relax_one"] = {}
                for i in range(len(payloads)):
                    best = min(
                        (r for r in rows if r["failure_mask"] == 1 << i),
                        key=lambda r: r["sizes"][i],
                        default=None,
                    )
                    report["relax_one"][i] = best
                return report
    raise AssertionError("missing conflict")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", help="JSON file or demo")
    parser.add_argument(
        "--objective",
        choices=["dictionary", "payload", "total", "shared"],
        default="dictionary",
    )
    args = parser.parse_args()
    try:
        path = Path(args.spec)
        data = DEMO if args.spec == "demo" else json.loads(path.read_text())
        print(json.dumps(solve(data, path.parent, objective=args.objective), indent=2))
    except (KeyError, OSError, ValueError, TypeError) as exc:
        parser.error(str(exc))
