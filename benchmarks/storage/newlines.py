"""Learn CPython's incremental newline reporting behavior from real decoder calls."""

import io
from collections import defaultdict, deque
from itertools import product

from suffixstate import compile_upgrade, verify

CHUNKS = {"lf": "\n", "cr": "\r", "text": "z", "pair": "\r\n", "flush": ""}


def decode(word):
    decoder = io.IncrementalNewlineDecoder(None, True)
    for symbol in word:
        decoder.decode(CHUNKS[symbol], final=symbol == "flush")
    seen = decoder.newlines
    kinds = set(seen if isinstance(seen, tuple) else [seen])
    mask = sum(
        1 << i for i, newline in enumerate(("\r", "\n", "\r\n")) if newline in kinds
    )
    return str(decoder.getstate()[1]), str(mask)


def projections():
    pending = deque([()])
    steps = {}
    old = {}
    reads = {}
    while pending:
        word = pending.popleft()
        flag, mask = decode(word)
        state = flag + "." + mask
        if state in steps:
            continue
        row = {}
        observed = {}
        for event in CHUNKS:
            history = (*word, event)
            next_flag, next_mask = decode(history)
            row[event] = next_flag + "." + next_mask
            observed[event] = next_flag
            pending.append(history)
        if old.setdefault(flag, observed) != observed:
            raise ValueError("old state no longer predicts line buffering")
        steps[state] = row
        reads[state] = int(mask)
    for classify in (str, lambda m: str(m.bit_count() > 1), lambda m: str(bool(m))):
        yield {
            "old": {"initial": "0", "steps": old},
            "new": {
                "initial": "0.0",
                "steps": steps,
                "read": {s: classify(x) for s, x in reads.items()},
            },
        }


def audit_decoder(spec):
    for word in product(CHUNKS, repeat=5):
        state = spec["new"]["initial"]
        for symbol in word:
            state = spec["new"]["steps"][state][symbol]
        if state != ".".join(decode(word)):
            raise ValueError(f"streaming replay disagrees after {word!r}")


def compile_counts(spec):
    report = compile_upgrade(spec)
    counts = defaultdict(int)
    for row in report["rows"]:
        counts[row["at"][0]] += 1
    return report["tag_count"], dict(counts)


def hopcroft(spec):
    from automata.fa.dfa import DFA

    # A final query token tests equality of the observed output. An extra
    # read is always rejected. Two states accept precisely the same words
    # iff all continuations give the same observation.
    model = spec["new"]
    queries = {"read:" + v: v for v in model["read"].values()}
    alphabet = set(queries) | CHUNKS.keys()
    transitions = {
        s: row
        | {q: "yes" if v == model["read"][s] else "no" for q, v in queries.items()}
        for s, row in model["steps"].items()
    }
    for sink in ("yes", "no"):
        transitions[sink] = dict.fromkeys(alphabet, "no")
    machine = DFA(
        states=set(transitions),
        input_symbols=alphabet,
        transitions=transitions,
        initial_state=model["initial"],
        final_states={"yes"},
    )
    quotient = machine.minify(retain_names=True)
    equivalence = {s: k for k in quotient.states for s in k}
    queue = [(spec["old"]["initial"], model["initial"])]
    seen = set()
    groups = defaultdict(set)
    while queue:
        x, y = queue.pop()
        if (x, y) in seen:
            continue
        seen.add((x, y))
        groups[x].add(equivalence[y])
        queue.extend((spec["old"]["steps"][x][e], model["steps"][y][e]) for e in CHUNKS)
    counts = {k: len(g) for k, g in groups.items()}
    return max(counts.values()), counts


def prepare():
    specs = list(projections())
    audit_decoder(specs[0])
    for spec in specs:
        verify(spec, compile_upgrade(spec))
    return {
        "suffixstate": lambda: list(map(compile_counts, specs)),
        "automata_lib": lambda: list(map(hopcroft, specs)),
    }, {
        "decoder_states": len(specs[0]["new"]["steps"]),
        "histories_replayed": len(CHUNKS) ** 5,
        "minimum_tags": [compile_counts(s)[0] for s in specs],
    }
