# Four Calendars, Three Invitations

Two workers agree on the current time. Will they expand the same recurring invitation into the same UTC instants? Find a smallest set of weekly invitations that distinguishes every distinguishable pair of time-zone database releases.

Run `python3 tzprobe.py demo` or `python3 tzprobe.py panel.json`. The [offline panel](panel.json) contains four real IANA versions.

| Local series | What a worker would see |
|---|---|
| Mexico City, 6 April 2025 at 02:30 | 2022a skips the first occurrence. The other three have one UTC instant. |
| Almaty, 29 February 2024 at 23:30 | 2024b and 2025b each see two possible UTC instants. |
| Asunción, 6 April 2025 at 09:00 | 2025b gives 12:00 UTC. The older three give 13:00 UTC. |
| New York, 2 November 2025 at 01:30 | All four agree. This probe can be dropped. |

Probe indices 0, 1 and 2 are necessary and sufficient for this panel. Compare the ordered `observations` to the set of possible UTC instants reported by an unknown worker. An unmatched fingerprint is outside this model. A matching one identifies a class **among the supplied releases**.

## Supply a panel

Map 2–12 arbitrary labels to local TZif roots relative to your JSON file. Each of 1–18 candidate series specifies a relative zone path, a naive ISO local start and 1–104 weekly occurrences including the start. Use trusted files. Dates must remain within Python's datetime range.

For each wall time try both folds, convert to UTC and back, discard mismatches and deduplicate. This models all possible instants before a scheduler applies its own gap or overlap policy. A release pair is separated if any week differs. Search subsets in increasing cardinality until their union covers every separable pair. Ties prefer earlier input indices. Even an exhaustive panel may leave identical signatures, listed under `indistinguishable`.

[IANA lists tools for comparing rules](https://www.iana.org/time-zones/tz-link.html). [Moment Timezone](https://momentjs.com/timezone/docs/#/using-timezones/guessing-user-zone/) estimates the user's zone. Here the zone is given and the experiment selects calendar queries to disambiguate rule releases.

## Fixture provenance

The 16 unmodified TZif files come from [tzdata](https://pypi.org/project/tzdata/) wheels 2022.1, 2023.3, 2024.2 and 2025.2. See [notice](fixtures/NOTICE) and [license](fixtures/LICENSE_APACHE). To regenerate, download these wheels into a directory and run `python3 extract.py /path/to/wheels`. The extractor checks each wheel digest before reading the four listed zones. Run `python3 -m unittest` for deletion tests, gaps and overlaps.
