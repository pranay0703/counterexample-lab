# The Last Connection

A bus and a train leave now. One arrives at tick 10, the other at 22. You cannot tell which is faster. Waiting for a service bulletin sounds expensive. How many ticks does it actually cost in the worst case?

```sh
python3 connections.py demo > policy.json
python3 connections.py departure.json --replay policy.json
python3 -m unittest
```

The [four possible timetables](departure.json) give an informed traveler a trip arriving at 10 in every case. A rider at the Arcade should **wait**, read the bulletin at tick 4 and board the announced route at tick 5. Arrival is always 12. The worst regret is two ticks. Move the news to tick 6 and the optimum jumps to eight. No vehicle changed speed.

## Write a scenario

Copy the example. Times are integers from 0 to 1,000,000. Every world is a complete correlated realization of the network, chosen once for the entire journey. No probabilities are required.

* A trip is `[service, origin, destination, departure, arrival]`. Each service ID appears once per world. Trips have positive duration. Exact-time transfers are allowed.
* News is a list of `[time, message]` pairs. Riders retain every public report, including those received in transit. Reports at departure time are already available.
* At a decision the rider sees the stop, time, all reports so far and all departures **right now** with their IDs and destinations. Travel duration becomes visible on arrival. Waiting advances to the next possible departure time here across all scenarios. Deciding between departures cannot add a useful action.
* A policy node matches that observation and names a service in `board`, or null to wait. Children preserve previous observations and decisions. Replay uses observations alone to select each instruction. It validates reachable instructions and recomputes trips, without independently checking optimality.

## Lower and upper bounds

First scan departures in time order separately in each world. Keeping the earliest attainable arrival per stop suffices since waiting is free. These clairvoyant arrival times are the baseline.

Then solve the partially observed game backwards by memoization. Split the compatible worlds by the current observation. Within each group choose **one** action minimizing the largest future regret. Different arrival times and future observations may split the group further. At the destination subtract each world's own baseline. Every transition advances time. Worlds separated by previous decisions stay separated even when their current views happen to match again.

The emitted policy provides an upper bound by replay. To expose the lower bound, solve all scenario subsets by increasing size and retain the first with the same optimum. Any policy for all worlds must also handle that subset. The tests include three scenarios in which any two allow zero regret but all three force seven ticks of regret.

`unreachable` means even a fully informed rider cannot finish in some worlds. `no_common_policy` means every world is individually reachable but no observation-based strategy can guarantee arrival. The solver is deterministic and exponential in the number of worlds. Limits are seven worlds, 20 trips and 12 reports per world, with labels up to 80 characters. Python 3.11+ is sufficient.

[Robust timetable research](https://drops.dagstuhl.de/entities/document/10.4230/OASIcs.ATMOS.2019.4) and [online routing under delays](https://arxiv.org/abs/2201.05390) provide neighboring models. This experiment combines a finite set of correlated timetables, delayed announcements, information from departing vehicles, minimum worst-case arrival regret and a smallest scenario subset retaining that regret.

## How late can the bulletin arrive?

Run `python3 connections.py demo --delay-limit`. A one-tick delay still puts the tick-4 bulletin on screen by the tick-5 departure. At **two ticks** the best guaranteed regret rises from 2 to 8. The east-rail and west-road scenarios already force that higher value.

This experiment delays receipt of every bulletin by the same known, nonnegative integer. Original issue times remain visible. A rider receiving earlier reports can always emulate a slower feed by temporarily ignoring them, so optimized regret cannot improve as delivery gets slower. Since reports persist, the useful observation changes only when delivery slips past a departure. Binary search the distinct delays `departure − issue + 1` at those boundaries, recomputing the best adaptive policy each time.

If a plan initially exists, `first_loss` reports the earliest degradation and the smallest scenario subset forcing the new result. Its status can be `no_common_policy` if no rider can still guarantee arrival. A null `first_loss` means even withholding every report leaves the optimum intact. If the original trip cannot be guaranteed, the command returns only its baseline status. The tests compare this search with scanning every tick for 49 pairs of announcement times.

## When the board reveals nothing

If every service goes directly to the destination, every departure board
after the start is identical in all worlds, and there are no reports, each
policy selects a single service. Price the largest regret per service.
Then give each world a bit for every service costing at least that optimum.
A subset of worlds preserves the lower bound exactly when their combined
mask covers every service. The planner still emits and replays a full policy.
Transfers, different public boards or bulletins retain the general search.
The [recorded flight comparison](../benchmarks/timing/) checks both methods
on identical input, including the chosen smallest subset and all journeys.
