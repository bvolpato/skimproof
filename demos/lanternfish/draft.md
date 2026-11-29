# Lanternfish: routing harbor sensor data by tide

## Answer

This article is fiction.
In a 12-week trial on 36 buoys in one harbor, Lanternfish cut median message delay from 48 to 9 minutes.
It is not recommended for safety alerts.

## How it works

Each buoy uses a stored tide table, not last known signal strength, to pick the neighbor with the earliest expected delivery.

```
eta = window(buoy, n, now) + n.backlog * 2
```

![At high tide, 38 of 40 messages are delivered and 2 expired at the breakwater](f02)

## Results

Against signal-strength routing in alternate weeks, delivery within one hour rose from 61% to at least 93% in every week; battery use rose by about 4%.

![The outer zone improved most: median delay fell from 96 to 15 minutes](f03)

## Limits

Storm surge, when the tide table is wrong, is untested.
The trial covers one radio and a 3-meter tidal range.
In week 7 a table refresh failed; delay rose to 70 minutes until noticed.

## Use it

Before buying hardware, load the simulator with your own tide table.
