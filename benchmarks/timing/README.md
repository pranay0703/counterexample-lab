# Flight schedules, browser timing and changing calendars

## Rebuild the public observations

`python3 derive.py` verifies the [local projection](observations.json) against
the immutable inputs below. It needs curl and about 11 MB of downloads. Supply
`--source DIR` for an offline directory containing `nyc.tgz`, `amp.gz`,
`cnn.gz`, `intercom-widget.gz` and `video-embed.gz`. No software from the
archives is executed. All benchmark commands use only local data.

* [US Bureau of Transportation Statistics flight records](https://nycflights13.tidyverse.org/reference/flights.html)
  via [nycflights13 0.0.3](https://pypi.org/project/nycflights13/0.0.3/) (CC0).
  For each seven-day period beginning January 1, 8, 15 and 22 of 2013, keep
  every JFK–LAX flight with a scheduled departure before noon, the same
  carrier, flight number and scheduled departure minute on all seven days,
  and a recorded arrival delay each day. Each row contains the ID,
  scheduled departure and seven actual arrival minutes in New York time.
  Convert the LAX schedule to Eastern time with the January three-hour
  offset and add the observed delay. There are 161 completed flights.
* [GoogleChrome Lighthouse](https://github.com/GoogleChrome/lighthouse/tree/f4d6ae061d5d8110794ab450d1e9957be8b9edea/core/test/fixtures/artifacts)
  (modified timing projection, [Apache 2.0](../../tzprobe/fixtures/LICENSE_APACHE)).
  The four captures are the [same source logs](../../scrapetwins/lighthouse/)
  as the histogram experiment. Keep 945 completed HTTP(S) intervals,
  relative to each capture's earliest successful request, sorted by start
  then finish. Round each endpoint to the nearest millisecond, ties upward.
  A redirect replaces the previous start and a failure removes that request.
  Original IDs, URLs, content and headers are omitted. These are recorded
  page-loads. Clocks, barriers, queues and rate limits below are models.
