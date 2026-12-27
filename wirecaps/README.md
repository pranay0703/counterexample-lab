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
