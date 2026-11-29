# Lanternfish: routing harbor sensor data by tide

## Answer

This article is fiction. [u01]
In a 12-week, 36-buoy, one-harbor trial, Lanternfish cut median delay **from 48 to 9 minutes**. [u02]
Only one radio and one 3-meter tidal range were tried. [u12]
Storm surge, when the tide table is wrong, is **untested**. [u11]
**Not recommended for safety alerts**. [u03]

## How it works

Each buoy uses a tide table, not last known signal strength, to pick the neighbor with the earliest expected delivery. [u04 u05]

``` [u06]
eta = window(buoy, n, now) + n.backlog * 2
```

![At high tide, 38 of 40 messages are delivered and 2 expired at the breakwater](f02)

## Results

Against signal-strength routing in alternate weeks, one-hour delivery rose from 61% to **at least 93%** every week; battery use rose about 4%. [u08 u09]
In week 7 a table refresh failed; delay rose to 70 minutes until noticed. [u13]
The outer zone improved most. [u10]

![In the outer zone, median delay fell from 96 to 15 minutes](f03)

## Use it

Before buying hardware, load the simulator with your own tide table. [u14]

## Check yourself

- How much did median delay fall, and in what trial? => From 48 to 9 minutes, in a 12-week trial on 36 buoys in one harbor. [u02]
- How does a buoy choose the next hop? => It sends to the neighbor with the earliest expected delivery, from a stored tide table, not the last known signal strength. [u04 u05]
- What was not tested? => Storm surge, when the tide table is wrong. [u11]
- What happened in week 7? => A table refresh failed, and delay rose to 70 minutes until the authors noticed. [u13]
