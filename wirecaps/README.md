# Two Packets, One Dictionary

Can one preinstalled dictionary squeeze **each** message into its frame? An average compression score can hide the one packet that no longer fits.

Run `python3 wirecaps.py demo` or `python3 wirecaps.py caps.json` with this file.

```json
{"atoms":["customer_id","customer_name"],
 "files":[{"text":"customer_name14","cap":6},{"text":"customer_id:79","cap":8}]}
```

On zlib 1.2.12 the two packets normally take 17 and 16 bytes. Concatenate the atoms in order and they take **6 and 8**. Reverse the dictionary and they take **7 and 7**. Equal total cost, different feasibility. Lower the second cap to 7 to see the minimum conflict and both possible one-byte concessions. Exact sizes depend on the compressor build. The runtime version travels with the result.

## Contract

* Raw DEFLATE at level 9. Frame headers and distribution of the dictionary are outside the model. Both endpoints must already know the same dictionary. Decode `dictionary_hex` with `bytes.fromhex`. Each measured stream is decompressed and compared byte for byte.
* Provide up to six distinct UTF-8 atoms totalling at most 32 KiB. The grammar permits every ordered subset, with no repetition or separators, including the empty dictionary. Up to ten payloads of 32 KiB each, specified as UTF-8 `text` or a local binary `path` relative to the trusted JSON file.
* Search all ≤1,957 orders. Among feasible orders minimize dictionary bytes, then total compressed bytes, then lexicographic index order. The search is exact only within this grammar.
* On failure bit i in a failure mask means file i exceeded its cap. A conflict must hit every distinct mask. Scan subsets by cardinality to find the smallest one. For each cap, `relax_one` reports the best achievable size while meeting **all other** caps, or null when changing that cap alone cannot work.

[FemtoZip](https://github.com/gtoubassi/femtozip) explores shared dictionaries for small documents. [Zstandard](https://github.com/facebook/zstd/blob/dev/programs/README.md) supports dictionary training. This tool instead audits a bounded DEFLATE vocabulary against simultaneous packet limits.

Run `python3 -m unittest` in this directory.

## When no single concession works

On failure, `minimum_extra_bytes` gives an exact joint repair. It minimizes the sum of all cap increases, then the largest individual increase, then the number of changed frames. Remaining ties use the same dictionary ordering as a feasible search. For each dictionary the only increases worth considering are the positive differences between measured sizes and current caps. Any feasible vector for that dictionary must cover each difference.

For example, set both demo limits to one byte. Neither limit can fix the problem alone. The two best orders both need twelve extra bytes in total. The reversed dictionary wins because increasing both limits by six is more balanced than increasing one by five and the other by seven. Use the returned `dictionary_hex` and the corresponding `sizes` to replay the proposal. Caps are independent and the tool leaves the specification unchanged.

## Can a shorter dictionary fit more messages?

The solver orders candidates by **dictionary bytes** before compression,
then finishes the first feasible size layer. At equal length it keeps the
lowest payload total and breaks ties by atom indices. No longer dictionary
can improve the primary objective. Failure still examines the entire
grammar. `candidates` counts the grammar and `measured` counts the orders
actually compressed.

[Public packet replay](../benchmarks/releases/packets.py) uses all 149
[USGS catalog rows](../watermarks/catalog/README.md) in file order.
The first six records become candidate atoms. Serialize each as compact
JSON in CSV column order. Group the remaining 143 messages into 14 batches
of ten and one batch of three. Frame budgets of 48 and 64 bytes are
modeled constraints. Dictionaries are selected **after** seeing each batch,
so this is an offline packing problem. The USGS does not use this protocol.

| Frame budget | Orders measured out of 29,355 | Exact layered search | Exhaustive zlib | Oversize packets, chosen / fixed six |
|---|---:|---:|---:|---:|
| 48 bytes | 2,455 | 97.43 ms | 985.99 ms | 2 / 5 |
| 64 bytes | 75 | 10.44 ms | 993.61 ms | 0 / 0 |

The [six paired trials](../benchmarks/releases/packets-arm64.json) cover
all fifteen batches, alternating first runner after one discarded warmup.
Both methods use the same raw DEFLATE implementation with byte-for-byte
replay. The independent control ranks every permutation by concession and
dictionary cost. Every selected order and every size must agree. The
48-byte result includes minimum concessions where no candidate fits.

The fixed concatenation actually uses **fewer total payload bytes** than
the chosen plans (4,694 versus 4,869 at the tighter budget). It requires
all six atoms at every receiver. With no dictionary all 143 frames miss
both caps. A secondary control using Python 3.14's Zstandard level 9 with
the same raw six-atom dictionary missed 59 and 2 packets respectively.
Zstandard includes frame overhead and uses a different format. Only the
two exact zlib searches have comparable timings. Provisioning and selecting
the shared dictionary are outside the wire-byte totals.

Run `python3 benchmarks/releases/packets.py` from the repository root.
Python 3.11–3.13 skip the optional Zstandard control. The compressor build
can change sizes, winners and the number of orders measured.

### Who pays for the dictionary?

`--objective payload` minimizes total compressed bytes when receivers
already know the dictionary. `--objective total` adds one complete
dictionary transmission per batch. Ties prefer shorter dictionaries,
then index order. Both keep the original cap rules, including the
concession priorities on infeasible batches. The default is
`--objective dictionary`.

[An exhaustive audit](../benchmarks/releases/budgets.py) prices every
dictionary over the same fifteen batches. [Results](../benchmarks/releases/budgets-arm64.json)
are in bytes. The last column charges a new dictionary each batch.

| 48-byte cap | Payload | Dictionaries | Combined |
|---|---:|---:|---:|
| All six, fixed | 4,694 | 9,120 | 13,814 |
| Shortest feasible dictionary | 4,869 | 3,237 | 8,106 |
| Minimum payload | 4,609 | 7,290 | 11,899 |
| Minimum combined | 4,808 | 3,241 | 8,049 |

At either cap the payload objective saves 85 bytes compared with all six
atoms. At 48 bytes, the three optimized plans have two misses and four
total excess bytes. At 64 they fit every message. A fixed dictionary
installed **once across all batches** costs just 608 bytes, so the fixed
plan then costs 5,302 bytes including provisioning. It still misses
five packets at the 48-byte cap. The right objective depends on the
distribution protocol.

### What if the receiver installs one dictionary for the entire run?

`python3 wirecaps.py caps.json --objective shared` accepts up to 256
messages with individual caps and charges for one copy of the dictionary.
The `plan` minimizes, in order, the number of oversized frames, total
excess bytes, payload plus dictionary bytes, dictionary length and atom
index sequence. A nonzero `misses` count means some frames **still do not
fit**. This policy prefers fewer misses even when fixing them would cost
more bytes. It omits the ten-message solver's minimum conflict search.

Every ordered subset is considered. Once a partial score cannot beat the
incumbent, the remaining frames are skipped. Future messages cannot reduce
misses or excess and every complete raw DEFLATE stream needs at least
two bytes. `streams` counts actual compressions. Every measured stream
is decoded and compared with its input. The selected plan contains all
sizes in input order and the dictionary as hex.

On the [same 143 messages](../benchmarks/releases/provision-arm64.json)
the shared plan uses atom indices `1, 4, 5, 0` at 48 bytes and `2, 5, 0`
at 64 bytes, counting from zero. Both are **offline** choices. All plans
charge for every payload, including oversize frames, and one dictionary
per installation. Headers, identifiers and any fragmentation costs are
excluded. The per-batch policy installs a fresh dictionary fifteen times,
even if an order repeats.

| Cap | Policy | Misses | Excess | Payload | Installed | Combined |
|---|---|---:|---:|---:|---:|---:|
| 48 | Fixed six once | 5 | 7 | 4,694 | 608 | 5,302 |
| 48 | Best of 720 six-atom orders once | 2 | 4 | 4,627 | 608 | 5,235 |
| 48 | Any ordered subset once | 2 | 4 | 4,664 | 405 | **5,069** |
| 48 | Any ordered subset per batch | 2 | 4 | 4,808 | 3,241 | 8,049 |
| 64 | Fixed six once | 0 | 0 | 4,694 | 608 | 5,302 |
| 64 | Best of 720 six-atom orders once | 0 | 0 | 4,627 | 608 | 5,235 |
| 64 | Any ordered subset once | 0 | 0 | 4,714 | 304 | **5,018** |
| 64 | Any ordered subset per batch | 0 | 0 | 5,239 | 1,515 | 6,754 |

The best full-length order (`2, 1, 3, 4, 5, 0`) still wins on payload
alone. Charging for installation reverses that result. The two 48-byte
misses are unavoidable in this grammar on zlib 1.2.12. Even choosing a
different dictionary per message, held-out packets 89 and 90 (one-based)
require at least 49 and 51 bytes respectively.

Run `python3 benchmarks/releases/provision.py --check` from the root to
verify the archive. Omit `--check` to report results on another build.
The [control](../benchmarks/releases/provision.py) independently visits
the dictionary prefix tree and compresses all 279,851 dictionary-message
pairs directly with zlib. It checks every chosen order and packet size in
both the single-install and per-batch plans. The single-install solver
measures 172,159 streams at 48 bytes and 265,549 at 64. All optimized
plans in this table use the same misses-first policy. The per-batch
totals happen to match the earlier `total` objective on these messages.
