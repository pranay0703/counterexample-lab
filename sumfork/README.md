# Before You Quote the Total

**Which questions do you need to ask the sender before reporting a total?** One CSV file can admit several valid interpretations. Some change the sum. Others change individual rows but cancel out. This experiment finds a minimum-cost *fixed* set of questions sufficient to settle the sum.

```sh
python3 sumfork.py demo
python3 sumfork.py demo --answers '[true, "1.25"]'
python3 sumfork.py analyze demo.csv demo.json
python3 -m unittest
```

Python 3.11+ with no dependencies. Start with [the example](demo.json) and [three records](demo.csv).

```text
1,000;2018
1,250;2019
2,500;2020
```

Is the first row a header? Does the comma indicate thousands or a decimal fraction? Five candidate pipelines yield four totals.

| First row | Comma means thousands | Comma means decimal |
|---|---:|---:|
| Header | 3750 | 3.75 |
| Data | 4750 | 4.75 |

The result chooses questions **[1, 3]**, indexed from zero. Ask whether the first row is a header (cost 1), then ask the normalized value of the second record (cost 2). Asking about the decimal convention directly costs 4 in this example. Asking about encoding would distinguish two pipelines that agree on the sum. The response `[true, "1.25"]` selects 3.75. Pass `--answers` to either command with a JSON array in the order of `chosen`. Record values are strings, even for integers. The result names the sum and all compatible original pipeline IDs. For example, `[true, "1250"]` leaves both 0 and 4. The resolver rejects a numeric 1 in place of a Boolean, inconsistent replies and plans with no sufficient questionnaire. Use `[]` when the plan needs no questions.

## Model your file

List explicit `pipelines` in the JSON specification. The defaults are UTF-8, no Unicode normalization, semicolon delimiter, no header, column 0 and decimal point. Overrides are independent.

| Setting | Accepted values |
|---|---|
| encoding | utf-8, utf-8-sig, utf-16 (byte order mark required), latin-1, cp1252 |
| normalize | none, NFC, NFKC |
| delimiter | semicolon, comma, vertical bar or tab |
| header | true or false |
| column | zero-based integer |
| decimal | period or comma, with the other allowed for three-digit groups |

Decoding and normalization precede strict Python CSV parsing with double quotes and universal newline handling. Records must have identical widths. The amount field accepts a signed fixed-point ASCII decimal up to 64 characters after trimming. Empty amounts, scientific notation and malformed grouping invalidate the pipeline. Decimal precision covers the longest allowed integer plus fraction and the maximum row count.

Each question has a positive integer `cost` and either a `field` setting to confirm or a one-based `record` to ask about. Record answers are normalized decimal strings, `header`, or `missing`. Count logical CSV records, including any header. Ask only questions the sender can answer.

## Why the plan suffices

Every pair of surviving pipelines with unequal totals must disagree on at least one chosen answer. Each question covers a subset of these pairs. For each pair form the mask of questions that separate it. A mask contained in another makes the latter redundant. Search branches on one still unresolved mask and tries each of its questions. Every sufficient extension must take at least one. The search visits each question subset at most once and prunes by positive cost. Ties use question count and then index order. If even all questions fail, `unresolved` gives two original pipeline IDs with identical answers and different totals. A `determined` result needs no questions.

The guarantee is conditional on the supplied candidates and truthful answers. No probabilities are inferred. If no pipeline matches the actual responses, revise the candidate list. Costs are additive. Adaptive questioning could cost less. Limits are 1 MiB, 32 pipelines and 16 questions. The Python CSV field-size limit also applies (normally 131,072 characters per field).

[Multi-hypothesis CSV parsing](https://ir.cwi.nl/pub/26416/SSDM1111.pdf) and [DuckDB's sniffer](https://duckdb.org/2023/10/27/csv-sniffer) explore potential interpretations. Here the target is the cheapest evidence for one aggregate, even when parsing remains ambiguous.

See [the NOAA export comparison](../benchmarks/signals/) for an independent integer program using the same parsed answers.
