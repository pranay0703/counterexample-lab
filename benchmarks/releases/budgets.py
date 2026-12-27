"""Compare per-batch payload and dictionary tradeoffs across exact objectives."""

from itertools import permutations

from packets import messages
from trials import emit

from wirecaps import encode, solve


def compare():
    atoms, batches = messages()
    result = {}
    for cap in [48, 64]:
        totals = {
            key: {"payload": 0, "dictionaries": 0, "excess": 0, "violations": 0}
            for key in ("fixed", "dictionary", "payload", "total")
        }
        for batch in batches:
            spec = {"atoms": atoms, "files": [{"text": x, "cap": cap} for x in batch]}
            # Price the full grammar once, separately from the solver.
            controls = []
            for k in range(len(atoms) + 1):
                for order in permutations(range(len(atoms)), k):
                    d = "".join(atoms[i] for i in order).encode()
                    sizes = [len(encode(s.encode(), d)) for s in batch]
                    extra = [max(0, x - cap) for x in sizes]
                    controls.append(
                        (
                            (sum(extra), max(extra), sum(v > 0 for v in extra)),
                            sum(sizes),
                            len(d),
                            order,
                        )
                    )
            for name, counts in totals.items():
                if name == "fixed":
                    choice = tuple(range(len(atoms)))
                else:
                    report = solve(spec, objective=name)
                    choice = report[
                        "solution" if "solution" in report else "minimum_extra_bytes"
                    ]["order"]

                    def rank(item, name=name):
                        excess, payload, size, order = item
                        price = {
                            "dictionary": (size, payload),
                            "payload": (payload, size),
                            "total": (payload + size, size),
                        }[name]
                        return excess, price, order

                    if choice != min(controls, key=rank)[3]:
                        raise ValueError(f"objective disagreement in {name}")
                (excess, _, violations), payload, size, _ = next(
                    x for x in controls if x[3] == choice
                )
                counts["payload"] += payload
                counts["dictionaries"] += size
                counts["excess"] += excess
                counts["violations"] += violations
        result[cap] = totals
    return result


if __name__ == "__main__":
    emit({"totals": compare()})
