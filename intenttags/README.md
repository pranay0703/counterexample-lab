# How Much Must Two Editors Share?

Two offline collaborators see the same document. Their edit histories may
imply different acceptable resolutions. **How many distinct metadata tags
must each client be able to send so that a server can always choose a valid
outcome?**

Intenttags compiles a finite policy into two local encoders, a deterministic
merge table and a certificate ruling out every smaller common alphabet.
It uses only the Python 3.11+ standard library.

```sh
python3 intenttags.py demo --spec > policy.json
python3 intenttags.py policy.json > solution.json
python3 intenttags.py policy.json --verify solution.json
python3 -m unittest
```

## A conflict invisible to pairwise checks

Imagine a draft with three rotating reviewers, Ada, Bo and Cy. Each client
can privately rotate the owner by 0, 1 or 2 steps. Both still display
`draft`. At merge the server must appoint a reviewer **other than** the
combined owner, whose index is the sum of the two rotations modulo 3.

| Left rotation / right rotation | 0 | 1 | 2 |
|---|---|---|---|
| 0 | Bo, Cy | Ada, Cy | Ada, Bo |
| 1 | Ada, Cy | Ada, Bo | Bo, Cy |
| 2 | Ada, Bo | Bo, Cy | Ada, Cy |

Any two cells allow a common reviewer. Yet any two rows crossed with any
two columns exclude all three reviewers collectively. If both clients have
only two tags, each must collapse at least two rotations. The resulting
rectangle has no legal answer.

The demo finds an alphabet of **3**. Left sends tags `[0,0,1]`, right sends
`[0,1,2]`. If left sends 0 and right sends 0, the sole common choice is Cy.
The proof rejects all 16 distinct pairs of partitions possible with two tags.

## Describe a different policy

```json
{
  "left": [
    {"id": "untouched", "visible": "empty"},
    {"id": "explicit-clear", "visible": "empty"}
  ],
  "right": [{"id": "insert", "visible": "text"}],
  "allowed": [
    [["accept-insert"]],
    [["ask-user", "honor-clear"]]
  ]
}
```

Rows follow left histories and columns follow right histories. A nonempty
list in each cell specifies permitted outcomes. In this example the left
client needs two tags to distinguish an explicit clear from an untouched
field. At runtime look up each local history ID in `encoders`, transmit
`[visible, tag]`, then select the unique `merge` entry matching both messages.
The server never uses history IDs. Preserving this distinction might require
clients to retain extra local data.

## How to audit the minimum

An encoder partitions histories within each visible value. The solver assigns
tag numbers in first-use order to avoid searching equivalent renamings. It
tries common alphabet sizes in ascending order. For a pair of encoders, each
pair of messages defines a rectangle of possible histories. A merge exists
exactly when all those rectangles have nonempty intersections of outcomes.
The decoder chooses the lexicographically first valid outcome.

For alphabet size *k* greater than one, `lower_bound.rectangles` lists pairs
of zero-based index lists proving conflicts at *k − 1*. The verifier separately
enumerates raw tag assignments, canonicalizes them by first history index
and checks that the supplied conflicts cover every partition pair. Any smaller
alphabet could also be used with *k − 1* tags, so this excludes them too.
An alphabet of one needs zero additional bits.

The compiler drops a conflict whenever another recorded conflict fits inside
it. Any encoder collapsing the larger rectangle must also collapse the smaller
one. This pruning preserves coverage without guaranteeing the smallest
possible proof. The demo retains eleven rectangles to cover sixteen partition
pairs. Verification rejects duplicate rectangles, repeated indices, axes that
span visible values and encoder entries outside the declared histories.

This is a single simultaneous exchange with ordered roles and a finite,
complete policy. No multi-round convergence, privacy guarantee or automatic
extraction of user intent is implied. The objective minimizes the larger
alphabet, without optimizing the sum or average message length. The search
is exponential. Limits are six histories per client, 32 outcomes per cell,
80 characters per label and 1 MB per input file.

[Katara](https://arxiv.org/abs/2205.12425) synthesizes replicated data types
from sequential behavior. [Collaborative editing space bounds](https://www.sciencedirect.com/science/article/pii/S0304397520306952)
study storage across executions. This compiler focuses on exact finite
message minimization for set-valued resolutions, a problem in
[communication complexity](https://cs.uwaterloo.ca/~eblais/cs860/w25/communication).

## Can an offline pin be repaired without sending both versions?

Two clients independently select a FastAPI and a Starlette release.
[Eleven windows](../benchmarks/releases/versions.py) each use six
consecutive FastAPI versions from the [PyPI data](../benchmarks/releases/).
Start the other axis with the first accepted Starlette version for each row,
remove duplicates and fill to six with the earliest other releases.

The policy is modeled. Compatible pairs must produce `keep`. For a
conflicting pair the resolver may replace one pin with a named version
from this window as long as the resulting pair is compatible. The
receiver applies that one instruction. Each client exposes its package
name and a tag. Across all windows the minimum common alphabet was
**2, 2, 3, 3, 4, 5, 6, 6, 5, 4, 3**.

First try to collapse histories with intersecting choices at each fixed
opposite history. Representatives that cannot collapse form a set of
pairwise distinguishable histories. If every resulting rectangle has a
common outcome, its decoder matches that lower bound and certifies the
optimum immediately. Pairwise overlap alone can fail, as in the demo.
In that case the ordinary exhaustive partition search still runs.

[Six alternating trials](../benchmarks/releases/pins-arm64.json) on an
ARM64 Mac took a median **0.370 ms per eleven policies** with direct
certification versus 320.126 ms with the general solver alone, after a
discarded warmup. Both produce complete decoders and independently
verifiable certificates. Outside the timer the verifier checks both,
and [NetworkX maximal clique enumeration](https://networkx.org/documentation/stable/reference/algorithms/generated/networkx.algorithms.clique.find_cliques.html)
confirms the lower bound for each window. These policies have unusually
strong pairwise exclusions. The measured gain applies to this shortcut,
not arbitrary merge policies or the speed of a package manager.

Run `python3 benchmarks/releases/pins.py` from the repository root with
NetworkX installed.
