# Lanternfish: routing harbor sensor data by tide

Source: index.html

## Lanternfish: routing harbor sensor data by tide [s0001]

![f01](figures/f01/view.png)
> [figure f01, image, static, maybe decorative: empty alt text]
> ocr:rapidocr: 
> ocr:apple-vision: 

[s0002] Lanternfish cut median message delay from 48 minutes to 9 minutes across a 12-week trial in one harbor.
[s0003] It does this by choosing a relay buoy from the predicted tide, not from the last known signal strength.
[s0004] This article is fiction, written to test skimproof.

[s0005] Buoys talk over short-range radio, and water level decides who can hear whom.
[s0006] At low tide a breakwater blocks two thirds of the direct paths.
[s0007] A buoy that waits for signal strength to recover can wait for most of a tide.

## How routing works [s0008]

[s0009] Each buoy stores a tide table and a small map of line-of-sight windows.
[s0010] When it has a message, it looks up the next window to each neighbor.
[s0011] It sends to the neighbor with the earliest expected delivery, which can be later than the earliest window.
[s0012] The table is computed on shore and refreshed once a day.

![f02](figures/f02/frame-2.png)
> [figure f02, svg, animated: frames at 50, 75, 90, and 97% of the loop; view is frame 2 of 2, animated: check that the view is the end state]
> frames, in time order: figures/f02/frame-1.png, figures/f02/frame-2.png
> alt: Animated relay of 40 messages
> caption: Figure 1. Messages move from the outer buoys to shore over one tide.
> svg: Relay over one tide / 38 of 40 delivered / high tide / 2 messages expired at the breakwater
> numbers that no sentence contains: 38, 40
> link candidates: s0013 (0.68), s0012 (0.43), s0009 (0.21)

[s0013] Figure 1. Messages move from the outer buoys to shore over one tide.

[s0014] The lookup is a few lines of code:

[s0015] code:
```
def next_hop(buoy, now):
    best = None
    for n in buoy.neighbors:
        eta = window(buoy, n, now) + n.backlog * 2
        if best is None or eta < best[0]:
            best = (eta, n)
    return best[1]
```

## Results [s0016]

[s0017] We ran Lanternfish on 36 buoys for 12 weeks and compared it with signal-strength routing on the same buoys in alternate weeks.
[s0018] Median delay fell from 48 to 9 minutes.
[s0019] Delivery within one hour rose from 61% to at least 93% in every week.
[s0020] Battery use rose by about 4%.

![f03](figures/f03/view.png)
> [figure f03, image, static]
> alt: Median delay by zone
> caption: Figure 2. Median delay by zone, before and after.
> ocr:rapidocr: Median delay by zone (minutes) / 22 signal / Inner (14 buoys) / 6 tide / 47 signal / Middle (11 buoys) / 9 tide / 96 signal / Outer (11 buoys) / 15 tide
> ocr:apple-vision: Median delay by zone (minutes) / 22 signal / Inner (14 buoys) / •6 tide / 47 signal / Middle (11 buoys) / 9 tide / 96 signal / Outer (11 buoys) / 15 tide
> numbers that no sentence contains: 6, 11, 14, 15, 22, 47, 96
> link candidates: s0021 (0.71), s0022 (0.24), s0018 (0.20), s0023 (0.14)

[s0021] Figure 2. Median delay by zone, before and after.

[s0022] The chart shows that the gain is uneven.
[s0023] The outer zone improved most, because it depends on relays.

| [s0024] Routing: Signal strength | Delivered in 1 h: 61% | Battery per day: 5.0%

| [s0025] Routing: Lanternfish | Delivered in 1 h: 93% | Battery per day: 5.2%

## What we do not know yet [s0026]

[s0027] The trial covers a single harbor with a 3-meter tidal range.
[s0028] We have not tested storm surge, when the tide table is wrong.
[s0029] In week 7 a table refresh failed, and delay rose to 70 minutes until we noticed.
[s0030] The design should work with any radio that has a stable range, but we tried only one.
[s0031] We do not recommend it for safety alerts.

[s0032] The field kit and the simulator are open source.
[s0033] To try it, load the simulator with your own tide table before you buy hardware.
