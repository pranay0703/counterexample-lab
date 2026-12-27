"""Compile finite offline merge policies into minimum side-information tags."""

import argparse
import json
import sys
from itertools import combinations, product
from math import prod
from pathlib import Path


def rotation():
    reviewers = ["Ada", "Bo", "Cy"]
    histories = [{"id": f"rotate-{i}", "visible": "draft"} for i in range(3)]
    return {
        "left": histories,
        "right": histories,
        "allowed": [
            [[reviewers[k] for k in range(3) if k != (i + j) % 3] for j in range(3)]
            for i in range(3)
        ],
    }


DEMO = rotation()


def label(s):
    if not isinstance(s, str) or not 1 <= len(s) <= 80:
        raise ValueError("labels must be strings with 1..80 characters")
    return s


def parse(spec):
    sides = []
    for key in ("left", "right"):
        side = spec[key]
        if not isinstance(side, list) or not 1 <= len(side) <= 6:
            raise ValueError(f"expected 1..6 {key} histories")
        if len({label(h["id"]) for h in side}) != len(side):
            raise ValueError(f"duplicate {key} history")
        sides.append(tuple(label(h["visible"]) for h in side))
    matrix = spec["allowed"]
    if not isinstance(matrix, list) or len(matrix) != len(sides[0]):
        raise ValueError("one allowed row per left history required")
    for row in matrix:
        if not isinstance(row, list) or len(row) != len(sides[1]):
            raise ValueError("one allowed column per right history required")
        for cell in row:
            if not isinstance(cell, list) or not 1 <= len(cell) <= 32:
                raise ValueError("expected 1..32 allowed outcomes per pair")
    return *sides, [[set(map(label, cell)) for cell in row] for row in matrix]


def encoders(views, size, tags=()):
    """Restricted growth strings modulo local permutation of tag names."""
    if len(tags) == len(views):
        yield tags
        return
    view = views[len(tags)]
    maximum = max((tag for i, tag in enumerate(tags) if views[i] == view), default=-1)
    for tag in range(min(size, maximum + 2)):
        yield from encoders(views, size, tags + (tag,))


def blocks(views, tags):
    partition = {}
    for i, key in enumerate(zip(views, tags, strict=True)):
        partition.setdefault(key, []).append(i)
    return [(key, tuple(indices)) for key, indices in partition.items()]


def remove_supersets(rectangles):
    """Discard a conflict if a recorded subrectangle already forbids it."""

    # Encoding each axis as six bits bounds this submask search by 3^12
    # across *all* possible rectangles, including the empty axes we skip.
    def mask(indices):
        return sum(1 << i for i in indices)

    def subsets(universe):
        bits = universe
        while bits:
            yield bits
            bits = (bits - 1) & universe

    seen = {(mask(rows), mask(cols)) for rows, cols in rectangles}
    for rows, cols in sorted(rectangles):
        key = mask(rows), mask(cols)
        if not any(
            (i, j) != key and (i, j) in seen
            for i in subsets(key[0])
            for j in subsets(key[1])
        ):
            yield [list(rows), list(cols)]


def partition_count(views, size):
    """Count unlabeled partitions independently within each visible state."""
    ways = [1] + [0] * size
    totals = [1]
    for _ in views:
        ways = [0] + [ways[k - 1] + k * ways[k] for k in range(1, size + 1)]
        totals.append(sum(ways))
    return prod(totals[views.count(v)] for v in set(views))


def separated(left, right, matrix):
    """Try a directly certified solution, falling back on non-transitive overlaps."""

    def classes(views, across):
        representatives = {}
        tags = []
        conflicts = []
        for i, view in enumerate(views):
            group = representatives.setdefault(view, [])
            for tag, j in enumerate(group):
                if all(x & y for x, y in zip(across[i], across[j], strict=True)):
                    tags.append(tag)
                    break
            else:
                tags.append(len(group))
                group.append(i)
        largest = max(representatives.values(), key=len)
        for i, j in combinations(largest, 2):
            k = next(
                k
                for k, cells in enumerate(zip(across[i], across[j], strict=True))
                if not cells[0] & cells[1]
            )
            conflicts.append([[i, j], [k]])
        return tags, len(largest), conflicts

    lt, n, first = classes(left, matrix)
    rt, m, second = classes(right, list(zip(*matrix, strict=True)))
    table = []
    for (a, rows), (b, cols) in product(blocks(left, lt), blocks(right, rt)):
        options = set.intersection(*(matrix[i][j] for i, j in product(rows, cols)))
        if not options:
            return None
        table.append({"left": list(a), "right": list(b), "outcome": min(options)})
    size = max(n, m)
    proof = None
    if size > 1:
        proof = {
            "alphabet": size - 1,
            "assignments": partition_count(left, size - 1)
            * partition_count(right, size - 1),
            "rectangles": first if n >= m else [[b, a] for a, b in second],
        }
    return size, lt, rt, table, proof


def solve(spec, *, direct=True):
    left, right, matrix = parse(spec)
    if direct and (candidate := separated(left, right, matrix)) is not None:
        size, ltags, rtags, table, proof = candidate
        return {
            "alphabet": size,
            "encoders": {
                side: {h["id"]: t for h, t in zip(spec[side], tags, strict=True)}
                for side, tags in (("left", ltags), ("right", rtags))
            },
            "merge": table,
            "lower_bound": proof,
        }
    proof = None
    for size in range(1, max(len(left), len(right)) + 1):
        rejected = set()
        tried = 0
        a = [(tags, blocks(left, tags)) for tags in encoders(left, size)]
        b = [(tags, blocks(right, tags)) for tags in encoders(right, size)]
        for (ltags, lblocks), (rtags, rblocks) in product(a, b):
            tried += 1
            table = []
            for (lkey, rows), (rkey, cols) in product(lblocks, rblocks):
                choices = set.intersection(
                    *(matrix[i][j] for i, j in product(rows, cols))
                )
                if not choices:
                    rejected.add((rows, cols))
                    break
                table.append(
                    {"left": list(lkey), "right": list(rkey), "outcome": min(choices)}
                )
            else:
                return {
                    "alphabet": size,
                    "encoders": {
                        side: {
                            h["id"]: t for h, t in zip(spec[side], tags, strict=True)
                        }
                        for side, tags in (("left", ltags), ("right", rtags))
                    },
                    "merge": table,
                    "lower_bound": proof,
                }
        # Each rectangle rules out every encoding that collapses both its axes.
        proof = {
            "alphabet": size,
            "assignments": tried,
            "rectangles": list(remove_supersets(rejected)),
        }
    raise RuntimeError("distinct tags should suffice for nonempty allowed sets")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def partition_universe(views, size):
    """Verify independently by enumerating raw messages then removing symmetries."""
    universe = set()
    for tags in product(range(size), repeat=len(views)):
        # Represent each class by the index of its first history.
        keys = list(zip(views, tags, strict=True))
        universe.add(tuple(keys.index(key) for key in keys))
    return sorted(universe)


def verify(spec, report):
    left, right, matrix = parse(spec)
    size = report["alphabet"]
    require(
        type(size) is int and 1 <= size <= max(len(left), len(right)),
        "invalid alphabet",
    )
    require(
        isinstance(report["encoders"], dict)
        and set(report["encoders"]) == {"left", "right"},
        "unexpected encoder roles",
    )
    keys = {}
    for side in ("left", "right"):
        mapping = report["encoders"][side]
        require(
            isinstance(mapping, dict) and set(mapping) == {h["id"] for h in spec[side]},
            "unexpected history IDs",
        )
        keys[side] = []
        for h in spec[side]:
            tag = report["encoders"][side][h["id"]]
            require(type(tag) is int and 0 <= tag < size, "invalid tag")
            keys[side].append((h["visible"], tag))
    decoder = {}
    for rule in report["merge"]:
        for side in ("left", "right"):
            message = rule[side]
            require(
                isinstance(message, list)
                and len(message) == 2
                and isinstance(message[0], str)
                and type(message[1]) is int,
                "invalid merge key",
            )
        key = tuple(rule["left"]), tuple(rule["right"])
        require(key not in decoder, "ambiguous merge")
        decoder[key] = rule["outcome"]
    expected = set(product(keys["left"], keys["right"]))
    require(set(decoder) == expected, "merge keys do not match encoders")
    for i, j in product(range(len(left)), range(len(right))):
        require(
            decoder[keys["left"][i], keys["right"][j]] in matrix[i][j],
            "forbidden outcome",
        )

    proof = report["lower_bound"]
    if size == 1:
        require(proof is None, "one tag is the minimum")
        return True
    require(
        type(proof["alphabet"]) is int and proof["alphabet"] == size - 1,
        "wrong lower bound",
    )
    lparts = partition_universe(left, size - 1)
    rparts = partition_universe(right, size - 1)
    require(
        type(proof["assignments"]) is int
        and len(lparts) * len(rparts) == proof["assignments"],
        "incorrect search count",
    )
    coverage = [0] * len(lparts)
    seen = set()
    for rows, cols in proof["rectangles"]:
        for indices, side in ((rows, left), (cols, right)):
            require(
                isinstance(indices, list)
                and 0 < len(indices) <= len(side)
                and all(type(i) is int and 0 <= i < len(side) for i in indices),
                "bad rectangle",
            )
            require(
                len(set(indices)) == len(indices)
                and len({side[i] for i in indices}) == 1,
                "repeated or distinguishable histories",
            )
        key = frozenset(rows), frozenset(cols)
        require(key not in seen, "duplicate rectangle")
        seen.add(key)
        first = matrix[rows[0]][cols[0]]
        require(
            not any(
                all(v in matrix[i][j] for i, j in product(rows, cols)) for v in first
            ),
            "rectangle permits a merge",
        )
        right_mask = sum(
            1 << k
            for k, p in enumerate(rparts)
            if all(p[j] == p[cols[0]] for j in cols)
        )
        for index, p in enumerate(lparts):
            if all(p[i] == p[rows[0]] for i in rows):
                coverage[index] |= right_mask
    require(
        all(mask == (1 << len(rparts)) - 1 for mask in coverage),
        "incomplete lower bound",
    )
    return True


def read(path):
    p = Path(path)
    if p.stat().st_size > 1_000_000:
        raise ValueError("input exceeds 1 MB")
    return json.loads(p.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="demo or JSON file")
    action = parser.add_mutually_exclusive_group()
    action.add_argument(
        "--verify", metavar="REPORT", help="check saved solution and minimality proof"
    )
    action.add_argument(
        "--spec", action="store_true", help="print the input instead of solving"
    )
    args = parser.parse_args()
    try:
        spec = DEMO if args.input == "demo" else read(args.input)
        if args.spec:
            result = spec
        elif args.verify:
            result = {"verified": verify(spec, read(args.verify))}
        else:
            result = solve(spec)
            verify(spec, result)
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError) as e:
        sys.exit(f"intenttags: {e}")


if __name__ == "__main__":
    main()
