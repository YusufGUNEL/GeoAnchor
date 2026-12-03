# GeoAnchor — GNSS-Denied Absolute Visual Localization for UAVs

*[Türkçe sürüm için: **[README.tr.md](README.tr.md)**]*

![GeoAnchor](figures/00_hero.png)

A UAV whose GPS is jammed does not know where it is. Visual odometry gives
relative motion but **drifts** — on this 74 km flight it ends up **2.8 km**
off. Matching the camera against a satellite map gives absolute position but
is **unreliable frame to frame** — on this flight it fails outright on **23%**
of frames (water, uniform farmland, repeating building patterns).

GeoAnchor fuses the two in a particle filter. Neither is sufficient alone;
together they give continuous, drift-free, metre-level positioning with **no
GNSS of any kind**.

![Comparison](figures/10_karsilastirma.png)

![Demo](figures/demo.gif)

*Left: the UAV camera. Right: live position on the satellite map — cyan is truth, green is the estimate, red is odometry-only. Bottom: error against distance flown. This 12-second clip deliberately includes one of the segments where satellite matching collapses entirely: the green error curve spikes, the filter coasts on odometry, and then re-anchors.*

---

**Try it in the browser:** [interactive results](https://huggingface.co/spaces/MANOROMAN/GeoAnchor) — ten flights, the
deployability law and the night measurements, all precomputed, no install.

**Paper:** [arXiv:2612.00042](https://arxiv.org/abs/2612.00042) (cs.CV, cs.RO). Source in [`paper/`](paper/) —
*Knowing When You Do Not Know: Sequential Map-Anchored Visual Localization for
GNSS-Denied UAV Flight*, IEEE conference format, built from the same result
files quoted below. See [`paper/ARXIV.md`](paper/ARXIV.md) for submission
metadata.

---

## Headline result

Evaluated on **ten real UAV survey flights** (UAV-VisLoc) spanning
**406 m to 2572 m altitude**, 9 to 103 km per flight, seven terrain types,
and acquisition dates from 2016 to 2023. Ground truth is post-processed GNSS
(measured cross-track scatter on straight legs: **1.5 m**, so the reference
itself is clean). Everything below is fully automatic — scale and camera
boresight are calibrated per flight from that flight's first 20%, and
evaluated on the remaining 80%.

| Flight | Frames | Altitude | Distance | Match rate | Coverage | Median | p90 |
|---|---|---|---|---|---|---|---|
| 03 | 768 | 466 m | 74 km | 93% | 100.0% | **8.35 m** | 20.03 m |
| 09 | 766 | 546 m | 77 km | 70% | 100.0% | **14.94 m** | 59.33 m |
| 06 | 344 | 834 m | 24 km | 76% | 99.7% | **15.06 m** | 365.32 m |
| 04 | 738 | 544 m | 83 km | 90% | 100.0% | **15.44 m** | 54.64 m |
| 05 | 473 | 2313 m | 30 km | 50% | 99.8% | **16.69 m** | 182.51 m |
| 01 | 817 | 406 m | 66 km | 77% | 100.0% | **22.51 m** | 114.60 m |
| 11 | 590 | 2572 m | 84 km | 90% | 99.8% | **24.79 m** | 424.41 m |
| 02 | 1071 | 406 m | 86 km | 37% | 99.7% | 53.45 m | 343.39 m |
| 10 | 144 | 773 m | 9 km | 13% | 84.7% | 126.88 m | 324.98 m |
| 08 | 1033 | 551 m | 103 km | 33% | 79.7% | 648.49 m | 3785.02 m |

**The results split cleanly into two groups, and a single measurable property
predicts which group a flight falls into.** That property is the *match rate*:
the fraction of frames that match the satellite map when the true position is
already known — a property of the data, not of the algorithm.

| | Flights | Median error | Coverage |
|---|---|---|---|
| Match rate **≥ 50%** | 7 | **8.35 – 24.79 m** (median 15.44 m) | ≥ 99.7% |
| Match rate **< 50%** | 3 | 53 – 648 m | 80 – 85% |

Correlation between match rate and log error: **−0.764**.

Altitude is *not* the discriminator — flight 11 at 2572 m works (24.79 m)
while flight 08 at 551 m fails. What matters is whether the drone imagery and
the satellite basemap depict a recognisably similar world. This is
operationally useful: **the match rate can be measured on a planned route
before flying, so you know in advance whether the system will work there.**

![Flight difficulty](figures/15_ucus_zorlugu.png)

### Second dataset: VPAIR (Germany)

To check that none of this is specific to one dataset, the same pipeline was
run unchanged on [VPAIR](https://github.com/AerVisLoc/vpair): one 106 km
flight south of Bonn into the Eifel, 2706 frames, ~310 m above ground, a
different camera, autumn foliage. The basemap is the German states' open
0.5 m orthophoto (NRW DOP, Rheinland-Pfalz DOP20 ©GeoBasis-DE / LVermGeoRP
2026), not VPAIR's own per-frame reference images, which would leak position.
Calibration on the first 20%, as above.

| Matcher | Match rate | Coverage | Median | p90 | Within 10 m | Within 20 m |
|---|---|---|---|---|---|---|
| xfeat-lg | 70% | 100.0% | **7.70 m** | 437.51 m | 58.7% | 72.8% |
| LoFTR | 70% | 100.0% | **8.53 m** | 562.63 m | 54.0% | 65.3% |

The median is at the level of the best UAV-VisLoc flight (03, 8.35 m). The
match rate, measured beforehand at the true position, is 70%, which puts the
flight in the "works" group, and it does work. Adding it to the ten flights
changes the correlation from −0.764 to −0.749. The law also holds *within*
the flight: on 300 evenly spaced frames, those with fewer than 40 inliers at
the true position (32%, mostly dense autumn forest) have a median error of
**120 m**, the rest **5.5 m**. The p90 comes from those forest stretches,
where the filter coasts on odometry and then re-anchors by itself (the worst
error, 19.9 km with xfeat-lg, comes from one false acceptance there); re-acquisition after a loss is slow. Details:
[`ILERLEME.md`](ILERLEME.md) phases 36–37, `results/20_multiflight_vpair_*.json`,
`results/52_vpair_zorluk.json`.

### Flight 03 as a detailed case study

The rest of this document dissects flight 03 (768 frames, 74 km, 77 minutes,
466 m AGL, over an 8.8 × 7.3 km orthophoto of Taizhou). With the boresight
hand-calibrated rather than derived automatically:

| | Coverage | Median error | p90 | Within 10 m | Match calls / frame |
|---|---|---|---|---|---|
| Visual odometry only | 100% | drifts to **2798 m** | — | 0% | 0 |
| Single-frame map matching | **76.6%** | 5.46 m | 10.71 m | 66.1% | 3.80 |
| **GeoAnchor (fusion)** | **100%** | **6.20 m** | 14.76 m | **76.8%** | **1.52** |

Excluding the four segments where satellite matching collapses entirely
(5.7% of frames — see *Honest limitations*), the fused system holds
**median 5.97 m, p90 11.97 m, 99.9% within 20 m**.

The gap between 6.20 m here and 8.35 m in the multi-flight table is the price
of full automation: the automatic per-flight boresight calibration is about
2 m worse than one tuned by hand. That is the honest cost, and it is reported
rather than hidden by quoting the better number.

![Error CDF](figures/13_dagilim.png)

The fusion is not only more accurate than either input — it is **2.5×
cheaper** than searching the map every frame, because knowing roughly where
you are turns a global search into a single local check.

---

## Why this is not just "image retrieval on a satellite map"

The published literature on UAV cross-view geo-localization is dominated by
**single-image** retrieval, and the standard benchmark is saturated
(University-1652 sits at 97.5% Recall@1 as of March 2026). But a real UAV does
not take one photograph — it flies a **trajectory**, and frames that cannot
be matched sit between frames that can.

Fusing the two over time is not new, and this project does not claim it.
Several 2025–2026 papers do the same thing on UAVs with learned matchers:

| Work | Approach | Evaluated on | Reported error |
|---|---|---|---|
| [Li et al., *Satellite Navigation* 2026](https://doi.org/10.1186/s43020-026-00232-w) | VO + zero-shot GIM_DKM matcher in a particle filter | 12 trajectories (9 real, 3 synthetic), initial position given | 5.02 m mean |
| [CPFL, *Drones* 2026](https://doi.org/10.3390/drones10060437) | homography motion + learned cross-view network in a particle filter | MAFS campus flights | 5.28 m mean |
| [SWA-PF, arXiv 2025](https://arxiv.org/abs/2509.13795) | particle filter weighted by semantic map agreement | MAFS, 150–500 m | 6.65 m median |
| [TRACE-Loc, *Drones* 2026](https://doi.org/10.3390/drones10110794) | motion-consistent path selection over retrieval candidates | UAV-VisLoc, initial localization | 93.75 m median |

Their errors are lower than GeoAnchor's 8–25 m, and the numbers are not
directly comparable. GeoAnchor:

- runs on a **public** benchmark (UAV-VisLoc) at **406–2572 m**, not a private
  collection at a few hundred metres,
- starts each flight **with no position prior** — the first fix comes from a
  search over the whole map,
- **keeps the flights it fails on** in the results and measures why.

What that setting turns up is the actual contribution: the self-calibrating
compass, the pre-flight predictor of where the system works, and a stronger
matcher that makes localization worse (all below).

GeoAnchor is built around the sequence:

1. **Visual odometry** supplies the motion model.
2. **Satellite matching** supplies absolute fixes — and is allowed to fail.
3. **A particle filter** carries multiple hypotheses, rejects outlier fixes,
   and coasts through blackouts.
4. **The map calibrates the aircraft's own sensors, online** (see below).

---

## The part I did not expect: the system calibrates its own compass

The homography that aligns a north-up UAV frame to a north-up satellite tile
has a rotation component. If that residual rotation is not zero, the
**heading angle itself is wrong by exactly that much**.

Measuring it across the flight showed the heading error depends on which way
the aircraft is pointing — **−1.93°** on the northwest legs, **−7.08°** on the
southeast legs. That direction-dependent signature is the classic fingerprint
of magnetometer hard-iron error, the thing aircraft fix with a "compass swing".

Cross-checking against ground truth confirmed it: the odometry direction bias
computed from GNSS was **+1.65°** and **+7.22°** — same magnitudes, opposite
sign, exactly as the geometry predicts.

| | Measured from the map (no GNSS) | Computed from ground truth |
|---|---|---|
| Northwest legs | −1.93° (σ 0.86) | +1.65° |
| Southeast legs | −7.08° (σ 1.73) | +7.22° |

So the aircraft can measure and correct its own compass deviation against the
map, with no GNSS at all. Feeding this back into the odometry cut its drift
from **3.789%** to **0.877%** of distance travelled — 2798 m → 648 m over
74 km. The same trick recovers scale (terrain elevation changes the true
ground sampling distance) from the homography's scale component.

---

## Two other things the data was hiding

**The dataset's own metadata is wrong in two places.** Both were found by
measurement, not by reading the documentation.

1. *The attitude channels are swapped.* The dataset states "Omega = pitch,
   Kappa = roll". Regressing the localization error in the body frame gives
   along-track ~ Kappa with coefficient **+0.981** (R² 0.677) and cross-track
   ~ Omega with coefficient **−0.972** (R² 0.765). Coefficients landing on ±1
   mean the physics (ground offset = altitude × tan θ) is exactly right and
   only the labels are reversed.

2. *Phi1, not Phi2, is the camera heading.* Phi2 matches the flight's ground
   course to a median of 0.00°, which looks convincing — but LoFTR matching
   against the satellite leaves ~0° residual with Phi1 and ~12° with Phi2. The
   12° gap is the wind crab angle: Phi1 is where the nose points, Phi2 is
   where the aircraft actually goes.

**The camera is mounted 2° nose-down.** At 466 m altitude, a 2° tilt puts the
image centre **16 m** ahead of the aircraft on the ground. This was the single
largest error source. Calibrating it on the first 20% of the flight and
evaluating on the remaining 80%:

| | Before | After |
|---|---|---|
| Median error | 16.82 m | **6.12 m** |
| Within 5 m | 2.6% | **40.0%** |
| Within 10 m | 17.4% | **80.9%** |

---

## How it works

```
UAV frame ──rotate by −heading, scale by altitude──► north-up, metric crop
                                                          │
                    ┌─────────────────────────────────────┤
                    ▼                                     ▼
        DINOv2 global descriptor                 LoFTR dense matching
        (2709 satellite tiles indexed)           against a 400 m crop
                    │                                     │
                    │ candidate regions                   │ homography
                    ▼                                     ▼
              ┌───────────────────────────────────────────────┐
              │  attitude correction: image centre → aircraft  │
              │  online calibration: compass bias, scale       │
              └───────────────────────────────────────────────┘
                                    │
   visual odometry ────────────────►│ PARTICLE FILTER ──► position + uncertainty
   (SIFT, consecutive frames)       │  motion + multi-hypothesis measurement
                                    └───────────────────────────────────────
```

**Why a particle filter and not a Kalman filter.** Satellite-matching error is
not Gaussian. Most of the time it is right to a few metres; occasionally it
confidently points at a completely different place (a similar field, the same
building pattern one block over). That distribution is multi-modal and
heavy-tailed. A Kalman filter assumes a single Gaussian mode and one such
outlier drags it permanently off. The particle filter keeps several hypotheses
alive and decides over time which one is consistent with the flight, and a
flat outlier floor in the likelihood stops any single bad fix from wiping out
the belief.

**Why LoFTR and not SIFT for map matching.** The satellite imagery is from a
different season than the flight — autumn golden fields against dark green
ones, different sun angle, buildings that were not there yet. Measured on the
same four frames: SIFT yielded 12/4/24/7 inliers; LoFTR yielded
**104/21/280/140**. Detector-free dense matching survives the appearance gap;
classical keypoints do not. (SIFT *is* used for odometry between consecutive
UAV frames, where no appearance gap exists — it is faster and runs on the CPU,
leaving the GPU to the map matching.)

---

## Ablation — which parts actually earn their place

Each row removes one component from the full system. Same 300 frames, same seed.

| Removed | Median | p90 | Within 20 m | Match calls |
|---|---|---|---|---|
| *nothing (full system)* | **6.62 m** | 16.17 m | **92.7%** | 1.73 |
| Online scale calibration | 7.03 m | 17.18 m | 91.7% | 1.74 |
| Particle injection | 7.62 m | 19.50 m | 90.7% | 1.73 |
| Online compass calibration | 7.85 m | 18.53 m | 90.7% | 1.73 |
| Visual odometry (measurement only) | 9.98 m | **367.66 m** | 77.7% | 1.99 |
| **Attitude / boresight correction** | **17.13 m** | 29.93 m | **67.3%** | 1.75 |

**Two components do not earn their place, and saying so matters more than
claiming everything was essential:**

| Variant | Median | Within 20 m |
|---|---|---|
| 100 particles (vs 600) | 7.08 m | 92.7% |
| 2000 particles (vs 600) | 6.80 m | 92.7% |
| **No outlier floor in the likelihood** | **6.76 m** | **93.3%** |

The filter is not particle-starved — 100 particles is nearly as good as 2000,
so the state space is small enough that sampling is not the bottleneck. And
removing the outlier floor changes nothing measurable, because the measurement
gate and the injection mechanism already handle bad fixes before the
likelihood ever sees them. It stays in the code as a cheap safety net, but on
this data it is dead weight.

The two rows that matter most are worth restating: **the boresight correction
is by far the largest single contributor** (17.13 → 6.62 m), and **removing
odometry does not hurt the median much but destroys the tail** (p90 goes from
16 m to 368 m) — which is exactly what a motion model is for.

---

## Robustness — 20 conditions

Two questions: what happens when satellite matching is unavailable, and what
happens when the image itself degrades. 300 frames per condition.

**Measurement outage** (satellite fixes forcibly discarded):

| Fixes discarded | Median | Within 10 m | Match calls / frame |
|---|---|---|---|
| 0% | 6.62 m | 73.3% | 1.73 |
| 25% | 7.23 m | 70.7% | 1.26 |
| 50% | 7.38 m | 66.7% | 0.85 |
| 75% | 10.76 m | 46.7% | 0.45 |
| 90% | 41.55 m | 17.0% | 0.22 |

Half the map fixes can be thrown away for a cost of 0.8 m. That is the motion
model doing its job.

**Image degradation** — the pattern is sharper than I expected:

| Harmless (all around 7 m) | Breaks the system |
|---|---|
| Fog, even at maximum severity — 7.21 m | Motion blur, moderate — 58.31 m |
| Occlusion covering a third of the frame — 7.20 m | Heavy JPEG compression — 186.71 m |
| Resolution loss — 7.54 m | Motion blur, heavy — 500.19 m |
| Moderate JPEG, moderate darkness, mild blur | Extreme darkness — **never initializes** |

**The system does not care about brightness or contrast. It cares about
texture.** Fog flattens contrast but leaves the road a road and the building a
building, so matching still works. Motion blur and heavy compression destroy
fine structure, and then there is nothing left to match against.

The extreme-darkness row is worth stating plainly: the system produces no
position at all, because the very first frame cannot be located on the map.
For night operation this design needs a thermal or low-light sensor, not a
software fix.

![Robustness](figures/14_dayaniklilik.png)

---

## Fixing the blur weakness

Motion blur was the one real failure mode, so I went after it. Two ideas,
tested separately because they address different situations.

**Idea 1 — a sharpness gate.** Skip matching entirely on frames much blurrier
than their neighbours; let odometry carry them. The counter-intuitive part is
that a blurry frame does not simply fail to match — it produces a
*confidently wrong* match, which is worse than no match at all, because the
filter can coast through a missing measurement but is dragged off by a wrong one.

**Idea 2 — domain equalisation.** Blur the satellite tile by the same amount.
Matching works when both sides look alike. The problem is measuring "how
blurred am I" with no sharp reference — a camera that has only ever seen blur
cannot know it is blurred. The reference turned out to be already in hand:
**the satellite tile itself is sharp**, and it shows the same ground at the
same scale, so the sharpness gap between them *is* the blur.

Results (300 frames):

| Every frame blurred (moderate) | Median | p90 | Within 20 m |
|---|---|---|---|
| Uncorrected | 44.47 m | 214.31 m | 22.7% |
| Sharpness gate only | 27.06 m | 208.08 m | 38.8% |
| **Domain equalisation only** | **20.00 m** | **90.88 m** | **50.2%** |
| Both | 20.00 m | 90.88 m | 50.2% |

| Occasional blur (every 6th frame, heavy) | Median | Match calls / frame |
|---|---|---|
| Uncorrected | 6.83 m | 2.11 |
| **Sharpness gate** | 6.83 m | **1.46** |

**Domain equalisation is the real fix**: median halved, p90 down from 214 m to
91 m. **The sharpness gate did not do what I predicted.** I expected it to
improve accuracy on intermittent blur; it did not, because the filter's
outlier rejection was already handling those frames. What it does is cut
matching work by 31% — it stops wasting effort on frames that cannot be
matched. A real benefit, just not the one I was aiming for.

Neither costs anything on clean frames (6.62 m to 6.60 m).

Honest verdict: blur is **mitigated, not solved**. 44 m down to 20 m is a real
improvement, but the clean-frame baseline is 6.6 m. Heavy vibration remains
this system's genuine limit.

---

## The stronger matcher that made things worse

The nine-flight analysis pointed at one bottleneck: match quality. So the
obvious next move was a stronger matcher — RoMa, the current state of the art
in dense matching, and far more robust to appearance change than LoFTR.

**At first it looked like a clear win.** Measured at the known true position,
on the same frames:

| Flight | LoFTR inliers / match rate | RoMa inliers / match rate |
|---|---|---|
| 03 | 468 / 100% | 4342 / 100% |
| 01 | 118 / 75% | 1766 / 96% |
| 05 | 65 / 54% | 1658 / 100% |
| 02 | 12 / 42% | 704 / **100%** |
| 08 | 14 / 29% | 2935 / **100%** |
| 10 | 0 / 12% | 160 / **96%** |

All three failing flights jumped above the threshold. It fit in 2.7 GB VRAM.
I was ready to report it as the fix.

**Then the end-to-end run gave 1669 m on flight 01, where LoFTR gives 22 m.**

The bake-off had asked the wrong question. It only ever showed each matcher
the *correct* satellite tile. A localization system spends most of its effort
on the opposite question — *is this the right place at all?* So I measured
that: match each drone frame against a satellite crop from a random, unrelated
part of the map.

| | Inliers at the CORRECT place | Inliers at a WRONG place | Ratio |
|---|---|---|---|
| **LoFTR** | 709 | **0** | **709x** |
| **RoMa** | 4598 | **341** | 13.5x |

**LoFTR returns nothing on unrelated imagery. RoMa invents 341 matches.**
RoMa's "100% match rate" was never a capability — it matches everything,
including things that are not there. Its apparent advantage was an artifact of
a metric that only ever measured the easy direction.

Recalibrating the acceptance threshold for RoMa does not rescue it. Testing
every criterion on correct-vs-wrong pairs:

| Criterion | LoFTR | RoMa |
|---|---|---|
| Raw inlier count | **100% clean separation** | 98.1%, distributions overlap |
| Inlier ratio | **100% clean separation** | 98.1%, distributions overlap |
| Matcher confidence | 96.2% | 96.2% |

LoFTR separates the two cases perfectly — there exists a threshold with zero
errors. For RoMa no threshold exists that does: some wrong places outscore
some correct ones.

End-to-end, with thresholds tuned in RoMa's favour:

| Flight | Config | Coverage | Median error |
|---|---|---|---|
| 01 | LoFTR | 100% | **21.82 m** |
| 01 | RoMa, raw threshold 3050 | 99.5% | 39.71 m |
| 01 | RoMa, ratio threshold 0.61 | 100% | 40.53 m |
| 08 | LoFTR | **4.5%** | 582 m |
| 08 | RoMa, raw threshold 3050 | 95.5% | **6250 m** |
| 08 | RoMa, ratio threshold 0.61 | 95.5% | 3689 m |

Flight 08 is the whole argument in one row. LoFTR produces a position on 4.5%
of frames — it is *saying it does not know*. RoMa produces one on 95.5% of
frames, and is on average **6 kilometres wrong**. In the air, the first system
reports loss of fix and hands over to inertial navigation. The second flies
the aircraft six kilometres off course and never mentions it.

**RoMa stays out.** Not because it is a weaker matcher — by conventional
metrics it is clearly stronger — but because this task needs something those
metrics do not measure:

> A matcher's value here is not how much it matches, but whether it can stay
> silent where it should not match at all.

The code keeps `RomaMatcher` and the `--matcher roma` switch so the result is
reproducible, and `accept_ratio` was added to the localizer during this
investigation. The default remains LoFTR.

---

## Night: what happens when you actually bring a thermal sensor

The robustness study ends by saying the extreme-darkness case needs a different
sensor, not a software fix. That is easy to write and easy to leave there, so I
went and measured it, on a **different dataset**:
[Boson-nighttime](https://huggingface.co/datasets/xjh19972/boson-nighttime) —
26,568 aligned thermal/satellite pairs, 512×512 over desert, farmland and
roads, ground truth by construction. It is gated, granted instantly, and its
terms restrict use to non-commercial research. The 85 GB is not in this
repository — the scripts download it, and access is something each user accepts
at the source.

**The daylight system does not degrade at night. It stops.** LoFTR on raw
thermal returns zero inliers on 100 frames out of 100. Not a worse position — no
position.

The reason is visible in one picture. Thermal and optical share almost nothing
about brightness, and almost everything about structure:

![Why night matching fails](figures/30_gece_neden.png)

So the fix is to throw appearance away. A CLAHE + difference-of-Gaussians
band-pass, applied identically to both sides, is enough to move the needle off
zero. Same pair, three configurations:

![Night evidence](figures/31_gece_kanit.png)

| Arm | Correctly located | Precision |
|---|---|---|
| LoFTR, raw | **0%** | — |
| RoMa, raw | 2% | 2% — accepts every frame |
| LoFTR, Sobel | 12% | 86% |
| **RoMa, CLAHE+DoG** | **16%** | 16% |

Note the RoMa row repeats the daylight lesson exactly: it answers on every
frame and is wrong on almost all of them.

### The real problem at night is not matching. It is knowing.

The correct answer is already found on 9–16% of frames. What was missing was a
way to tell those from the rest. Four verification measures, scored by AUC over
**1000 frames** (0.5 is a coin flip):

| Measure | AUC |
|---|---|
| gradient orientation agreement, cos 2Δ | **0.878** |
| inlier count | 0.803 |
| −NCC of band-passed images | 0.781 |
| mutual information | 0.489 — useless |

The inlier count is worth a note. I had written that it stops working at night;
my own measurement refuted that. What broke was the daylight *threshold*, not
the signal.

### Turning that into a gate, honestly

A particle filter survives silence — GeoAnchor already coasts through 23% of
daylight frames. It does not survive a confident wrong fix. So the operating
point is chosen for precision.

The first version of this gate reported **100% precision at 45% recall**, on
five accepted frames, with the threshold chosen on the very frames it was
scored against. Both problems are now fixed: 1000 frames, and the threshold is
fitted on half and measured on the other half over 400 random splits.

| | Precision | Recall |
|---|---|---|
| as first reported (n=5, in-sample) | 100% | 45% |
| **held-out, 1000 frames** | **92%** | **28%** |

### Which 8.6%? The daylight law, again

That leaves the real bottleneck: not the gate, but how few correct fixes exist
to gate. So which frames produce one?

First, a measurement that narrows the options. Do the representations succeed
on the same frames or on different ones? Per-frame records over 150 frames:
Sobel 9%, CLAHE+DoG 9%, DoG 7%, **union 11%**. Repeated on 1000 frames with
DoG and Sobel: 103 and 101 correct, 71 of them the same frames, **union 13%
against 10% for the best single one**. The successes overlap only about half
the time, but each representation's unique wins are traded against its unique
losses, so the union barely moves. **This family of methods is at its
ceiling.** Either the shared structure is there and no untrained matcher can
see it, or on those frames there is nothing shared to find.

Those two have very different price tags, so it is worth an hour to tell them
apart. Score each frame for structure using measures that need no matching and
no ground truth, and see whether that predicts the verdict:

![The night law](figures/32_gece_yasa.png)

| Measure | AUC | |
|---|---|---|
| structure score, weaker of the two sides | **0.872** | before matching |
| **structure score, satellite tile alone** | **0.852** | **before matching** |
| high-frequency energy fraction, satellite | 0.799 | before matching, *inverted* |
| Canny edge density, satellite | 0.746 | before matching |
| inlier count | 0.803 | after matching |
| gradient orientation agreement | 0.878 | after matching |

**A number read off the basemap alone — no flight, no thermal frame, no
matching — predicts night localizability better than the inlier count measured
after the match.** Sorted into deciles, the least structured tenth of tiles
produces no correct fix at all; the most structured tenth produces 43%.

One assumption of mine was backwards, and the data said so plainly. I expected
high-frequency energy to mean structure; it scored AUC 0.201, which is a strong
predictor pointing the other way. Sand speckle and scrub are fine texture, not
structure: they fill a tile without giving a matcher anything to hold. The
structure score is therefore edge density *minus* high-frequency fraction.

So the daylight law holds at night too, in a stronger form. In daylight the
predictor is the match rate, which needs a trial match along the planned route.
At night it needs only the map.

### The law is also a component

A score computed before matching can decline before the cost is paid, and it is
statistically independent of everything the matcher reports — it never saw the
thermal frame.

| Pre-filter passes | Correct fixes kept | Matching skipped |
|---|---|---|
| 70% of tiles | 98% | 30% |
| **50% of tiles** | **90%** | **50%** |
| 30% of tiles | 77% | 70% |

| Gate (held-out) | Precision | Recall |
|---|---|---|
| post-match only | 92% | 28% |
| pre-match only | cannot reach 90% | — |
| **product of the two** | **93%** | **34%** |

Half the matcher's work can be skipped for 10% of the fixes, and the combined
gate strictly beats the tuned single-score one: same precision, a fifth more
recall, and the pre-match half costs nothing.

### The best operating point: agreement, filtered by the map

One more signal, and it needs no threshold at all: accept a fix when two
band-passed representations independently land within 20 px of each other — 20
px being the accuracy tolerance itself, not a number fitted to anything. On
1000 frames DoG + Sobel agreeing gives **82% precision at 57% recall** (93
accepted, 76 correct). That first showed up on 11 accepted frames and
reproduced almost exactly with eight times the data.

82% is not enough on its own: a confident wrong fix is the one thing a particle
filter cannot absorb. But the pre-match tile score never saw the thermal frame,
so its mistakes are uncorrelated with the matcher's, and it lifts precision
exactly where agreement is weak:

| Pre-filter passes | Accepted | Precision | Recall | Frames with a correct fix | Cost |
|---|---|---|---|---|---|
| — | 93 | 82% | 57% | 7.6% | 2.0× |
| top 70% | 84 | 89% | 56% | 7.5% | 1.4× |
| top 50% | 78 | 91% | 53% | 7.1% | 1.0× |
| **top 30%** | 65 | **95%** | 47% | **6.2%** | **0.6×** |

Cost is RoMa calls per frame of flight; the baseline — one representation, every
frame — is 1.0×. Agreement needs two calls per frame it looks at, and the
pre-filter decides how many frames that is.

| | Precision | Frames with a correct fix | Cost |
|---|---|---|---|
| tuned single-score gate | 92% | 2.4% | 1.0× |
| **agreement + pre-filter (top 30%)** | **95%** | **6.2%** | **0.6×** |

**2.6× the reliable anchor rate, three points more precision, 40% less
compute** — and neither component has a threshold fitted to the labels.

### Where it stands

A trustworthy anchor on **6.2%** of frames, against 70–100% in daylight. That
is a measured finding and a predictor, not a working night system, and it comes
from one dataset.

### Is training a matcher worth it? Measured, not guessed

The obvious next step, once the failure looked content-shaped, was to conclude
that a trained cross-modal matcher would not help. That was reasoning, and this
project's own lesson is that reasoning from an intermediate observation is how
you get the answer backwards. So it was measured, from the cached scores, with
no GPU.

Most failures really are content: correct fixes have a mean thermal structure
score of 1.44, while failures in the richest satellite decile average 0.64. The
map has the structure; the thermal sensor never captured it, so no
correspondence exists for any matcher to find.

But not all of them. Where **both** sides are in the top 30% by structure:

| | Frames | Correctly located | Still failing |
|---|---|---|---|
| both sides top 30% | 154 | 37% | **97** (9.7% of all frames) |
| both sides top 20% | 99 | 44% | 55 |
| both sides top 10% | 41 | **63%** | 15 |

On those 97 frames the structure is present on both sides and the alignment is
correct by construction. The correspondence exists and is not being found —
which is exactly what training fixes.

**The ceiling is 8.6% → at most 18.3%.** So the earlier conclusion was wrong in
one direction and right in the other: training could roughly *double* the
correct-fix rate, and it can never approach the 70–100% the daylight flights
supply, because on most frames one side simply has nothing to match.

That turns the decision into arithmetic. Going from 6.2% reliable anchors to
around 13% is worth days of GPU if doubling matters; it is not worth it if what
you need is a working night system, and then the honest answer is a different
sensor or more frequent anchors.

`night/DURUM.md` is the working log for this half of the project.

---

## Running live: raw frame in, position and confidence out

Everything above was measured by batch scripts that read cached, preprocessed
frames. `src/live.py` is the same system behind a single call, with no cache:

```python
live = LiveLocalizer(sat, tile_lat, tile_lon, tile_emb, attitude_model,
                     drone_gsd, lat0, lon0)            # matcher="xfeat-lg" by default
out = live.push(frame_bgr, {"yaw": .., "pitch": .., "roll": .., "height": ..}, t)
out["lat"], out["lon"], out["cov"]                     # 2x2 covariance, metres
out["saglik"]["sigma_m"], out["saglik"]["guvenilir"]   # reported sigma, reliable flag
```

North-up rotation, visual odometry, the DINOv2 descriptor, satellite matching
and the particle filter all run inside. Matching runs on its own thread at its
own pace; odometry publishes a position on every frame, and a match result is
applied at the frame it belongs to (`src/realtime.py`). Replaying flight 03
through `push` in synchronous mode reproduces the batch result exactly
(6.21 m median, 14.54 m p90).

**A faster matcher.** LoFTR takes 320–385 ms per call. Four alternatives were
compared on the same frames of six flights at the true position, plus a new
check: the same frame matched against a satellite crop 800 m away, where any
match is false (`results/25_matcher_bakeoff_hizli.json`):

| matcher | ms | VRAM | false matches 800 m away |
|---|---|---|---|
| LoFTR | 320–385 | 1411 MB | 0% |
| XFeat (mutual NN) | 43–51 | 152 MB | 0% |
| **XFeat + LighterGlue** | **76–94** | **490 MB** | **0%** |
| SuperPoint + LightGlue | 194–232 | 876 MB | 0% |
| DISK + LightGlue | 585–660 | 2654 MB | 0% |

XFeat + LighterGlue holds as many frames as LoFTR or more on five of the six
flights and is now the default.

**Latency.** Frames replayed at 2 Hz from raw JPEG on the laptop above. The
dataset's frames are ~95 m apart, so a 2 Hz replay compresses time ~14×: the
matcher gets 14× less time per metre than a real 2 Hz camera would give it.

| | position latency median / p95 | frames matched | median | p90 |
|---|---|---|---|---|
| LoFTR | 160 / 236 ms | 71% | 9.07 m | 86.88 m |
| XFeat + LighterGlue | 87 / 134 ms | 98% | 7.15 m | 19.35 m |

Over the ten flights the faster matcher gives the same accuracy on six of the
seven successful ones and is clearly better on the failing ones (flight 08:
637 m → 62 m median); flight 06 is 16% worse once its corrupted ground-truth
segment is excluded (see limitations).

**Knowing how wrong it is.** The particle filter alone is overconfident: its
own 2σ covers the true error on fewer than 90% of frames in nine of ten
flights. `src/health.py` reports
σ = √((σ_pf)² + b² + (c_vo·d_vo)² + (c_dr·d_dr)²), where d_vo and d_dr are the
distances flown since the last accepted match on odometry and on dead reckoning.
Coefficients are chosen leaving one flight out (`scripts/42_saglik.py`); on the
held-out flights 2σ covers **94.8%** of frames, and the unreliable flag catches
94.8% of frames whose error exceeds 50 m.

## Closing the loop in simulation: feeding an autopilot

Everything above stops at a position estimate. The next question is whether an
autopilot can fly on it once GPS is gone. This runs in ArduPilot's Windows SITL
(ArduCopter, no camera simulation yet), driven from `sitl/`. GeoAnchor reaches
the autopilot as a second GPS over MAVLink `GPS_INPUT`, with the calibrated σ
from `src/health.py` sent as the horizontal accuracy. Instead of rendering
frames, the real signed error that the live path produced on flights 03 and 09
is replayed along the simulated route. The camera bridge itself (roadmap 2.3/2.4)
needs Gazebo and is not done.

**The mission.** Take off with GPS, fly 1 km north, then GPS is switched off
(`SIM_GPS1_ENABLE=0`). A 2 km survey, return to launch and land follow, at
15 m/s and 120 m. Success means every waypoint is reached, the vehicle lands and
disarms, and it touches down within 30 m of home.

**Without GeoAnchor** the EKF gives up 8 s after GPS is lost and the vehicle
lands where it is, 1018 m from home (`results/sitl_03_yok.json`).

**With GeoAnchor, the result depends on the velocity, not the position.**
`GPS_INPUT` also carries velocity, and the EKF weighs it heavily. Each row below
uses the same replayed position errors over five start windows on two routes:

| velocity sent with the position | strict success | touched down ≤ 30 m from home |
|---|---|---|
| truth + slowly varying error, σ = 5%·\|v\| (assumed model) | 5/10 | 9/10 |
| the flight's measured odometry velocity (2–2.5 m/s error) | 0/10 | 0/10 |
| measured, EKF velocity gate widened 500 → 1000 | 2/9 | 4/9 |
| measured, gate 1000, harness fix below (20 windows) | 15/20 | 15/20 |
| none: EKF velocity source off, default gate (20 windows) | 17/20 | 17/20 |
| **none, plus a landing gate on GeoAnchor's σ (20 windows)** | **20/20** | **20/20** |

The first row is a model I chose, not a measurement. With the velocity that
GeoAnchor's own odometry actually produces, 8 of 10 runs end in an EKF failsafe.
`EKF_STATUS_REPORT` shows that only the velocity innovation ratio crosses the
limit; the position and compass ratios stay low. Widening the velocity gate
removes the failsafe (1 of 9 runs) but not the problem: the EKF then follows
the bad velocity and drifts hundreds of metres mid-route before GeoAnchor's
position pulls it back. So the bottleneck for flying on GeoAnchor is the
velocity measurement, not the absolute position.

**A test-harness bug, found and fixed.** Several runs touched down near home
but never disarmed. The error model added its velocity error even when the
vehicle was standing still. The EKF saw a drift that was not there, the
position controller commanded ~27° of roll on the ground, and the land detector
treated that as still flying. A stationary camera would report ~0 velocity, so
`--durgun` scales the error with speed (below 1 m/s, which also covers corners).
With it, measured velocity and the widened gate, **9 of 10 runs succeed**,
landing and disarming within 18.2 m of home. The tenth disarms 329 m away: the
EKF drifted during the return, as it did without the fix.
The EKF still drifts 200–270 m (p95) mid-route in four of them before
GeoAnchor's position pulls it back, so the landing is good and the path is not.

**Sending no velocity at all works best.** If `GPS_INPUT` carries position only
and the EKF's velocity source is switched off (`EK3_SRC1_VELXY=0`, `--hizsiz`),
the EKF derives velocity from the IMU and the position fixes. Over 10 start
windows on each route, with the default gate, **17 of 20 runs succeed and none
hits an EKF failsafe**: route 03 10/10, route 09 7/10, landing 4.8–20.9 m from
home. The three misses are all on route 09 and all the same: the mission
completes, then the EKF drifts on the way home and the vehicle lands 41–195 m
away. With measured velocity the default gate fails 9 of 10 runs. A bad
velocity measurement is worse than none. The mid-route error is unchanged: in
12 of 20 runs the EKF still drifts 216–324 m (p95), following GeoAnchor's
re-anchoring jumps.

**Do not land until GeoAnchor is confident again.** In those three misses the
EKF was not at fault: it followed the replayed GeoAnchor error faithfully, and
in the last minute before touchdown that error was 40–360 m, with no match
and the health model's σ at 70–330 m. The vehicle had simply landed while GeoAnchor knew it was lost. So
the companion now replaces the mission's final RTL (`--inis-kapisi 25`): fly
home in GUIDED; if σ is above 25 m or the last frame had no match, fly a 400 m
square around home and check again at each corner; land once σ ≤ 25 m (at most
4 laps, then land anyway). With the same 20 windows, **20 of 20 runs succeed**,
landing 1.5–21.1 m from home. Route 09 needed the extra loop in exactly the
three windows that failed before (1.0–2.0 km extra); the other 17 landed
straight away, at σ 17–23 m. A caveat on the replay: the error sequence is
indexed by distance flown, so circling "sees" frames from further along the
recorded flight, not the area around home. A real camera circling home sees
home's surroundings, and whether those match is a property of that map.
A third route (flight 05) gives 8 of 9 with the gate and 6 of 9 without; the
one gated miss is a window where the recorded sequence runs out before the
mission ends. The gate also needs a time limit (`--kapi-sure`, 300 s from the
first arrival home): when σ hovers around the threshold the vehicle otherwise
shuttles between a corner and home until the battery would run out.
The threshold has to sit above the σ GeoAnchor reports when healthy (17–23 m):
at 40 m route 09 is still 10/10, at 15 m the gate never opens (0/10). The
mid-route drift is unchanged (p95 up to ~325 m), and it is GeoAnchor's own
error on those stretches: the EKF tracks the replayed error to within 1–2 m
(median).

A second harness fix came with it: with 16–18 SITL copies in parallel the
simulator runs slower than the wall clock, and the replay computed speed against
the wall clock, so it sent velocities ~20% too low. Speed is now measured
against the simulator's own clock (`SYSTEM_TIME`); two earlier runs repeated
with the fix land 9.0 and 19.6 m from home (before: 9.2 and 16.0).

**When GeoAnchor is lost, say so and let the autopilot's failsafe act.** The
three routes above all match well. The fourth is chosen to be bad: flight 08,
with the lowest match rate of the ten (36%). The companion now declares itself
lost when the health model's σ stays above 100 m over 2 km of flight
(`--kayip-yol 2000`), and from then on sends `fix_type 0` for good. The
threshold was set offline on the recorded sequences: it never fires on routes
03, 05 or 09 (29 windows, to the end of each recording, so those results are
unchanged), and it does fire on the weak flights. Ten start windows on flight
08, same settings as above, with and without the rule
(`results/sitl_03_08*_kapi25[_kayip2000].json`):

| | rule fires | EKF failsafe | disarms | strict success | mid-route EKF error p95 |
|---|---|---|---|---|---|
| without the rule | — | 0/10 | 4/10 | 2/10 | 0.9–3.7 km (9 runs) |
| with the rule | 9/10 | 9/9 | 10/10 | 1/10 | 0.3–0.8 km (lower only because the flight ends sooner) |

Every time the rule fires, ArduPilot switches to LAND ("EKF Failsafe") within
55–85 m (about 5 s). The one window that never triggers it starts in 08's
well-matched stretch and succeeds both ways (18 and 20 m from home). Without the
rule no run fails safe: the vehicle keeps flying on an error of kilometres and
six of ten never disarm. The rule has a cost and a weakness. The cost: in two
windows the vehicle would have recovered on its own (one lands 11 m from home,
one 10 m but still airborne at the 1800 s limit); the rule lands them
mid-route. The weakness: it is late. When it fires, the position error is
already 63–808 m, because σ had to stay high for 2 km and the health model is
sometimes over-confident on this flight (in one window the error is ~1.5 km
while σ is still below 100 m). Windows whose very first replayed error is
large (100 m to 5 km) are excluded: the autopilot refuses to arm, as for the
excluded windows on routes 03 and 05.

The details, including every dead end, are in `ILERLEME.md` (phases 27–35).

---

## Honest limitations

Written down first, so nothing here is oversold.

- **Satellite matching collapses over featureless terrain.** Four segments
  (5.7% of frames, longest 21 frames ≈ 2 km of flight) produced zero inliers.
  There the filter coasts on odometry and degrades to a maximum of 338 m
  before re-anchoring. This is real and visible as red dots in the figure — it
  is not smoothed away.
- **Not flown.** The live path (`src/live.py`) runs from raw JPEG at 2 Hz on a
  laptop RTX 3050 Ti, but only on replayed recordings. It has not been run on
  embedded hardware. Its output has been fed to an autopilot only in
  simulation, with replayed errors instead of a camera (see above).
- **Attitude and altitude are assumed available** from the IMU and a
  barometric/radar altimeter. Neither depends on GNSS, and this matches the
  pose-prior protocol used by the AnyVisLoc benchmark — but it is an
  assumption, and the compass bias result above shows those sensors are not
  perfect either.
- **The boresight calibration uses the first 20% of the flight.** Real systems
  do this once at installation; here it is done from data, and everything
  reported is evaluated on the held-out remainder.
- **Ten flights from one dataset in China, plus one flight in Germany.**
  Altitudes span 406–2572 m and dates span 2016–2023, but the ten flights use
  the same capture system and the same class of satellite basemap. The VPAIR
  flight adds a second country, camera and basemap source, but it is a single
  flight at a single altitude. Nothing here demonstrates behaviour over
  mountains or in winter. The night section does use a
  different sensor, country and terrain, but it is a second single dataset,
  not a survey.
- **The night results are per-frame, never sequential.** Every night number
  above — the gate, the law, the operating point — is measured one frame at a
  time. The thermal dataset is a grid of aligned tiles from several regions
  and nights, not a trajectory, so there is nothing for a motion model to
  integrate over and the particle filter was never run on it. That matters
  more here than it would elsewhere, because this project's own central claim
  is that per-frame results do not predict sequential ones. The night work
  therefore establishes a predictor and an operating point; it does not show
  a UAV flying at night.
- **Three of the ten flights fail** (match rate below 50%: flights 02, 08,
  10 — median error 53 m, 648 m, 127 m). The cause is measured and reported
  rather than excluded: those flights' imagery barely matches the satellite
  basemap even at the known true position. That is a data property, but it is
  also a real operational limit — the system cannot be deployed on a route
  without first checking that the map and the sensor agree there.
- **The reference itself has errors in places.** In flight 06, frames 92–183,
  the dataset's GPS track is displaced by ~360 m: the track jumps 1884 m and
  1387 m between consecutive frames on the way in and 377 m on the way out,
  the timestamp runs backwards, and the satellite map at the recorded position
  matches none of those 92 frames (it matches 10–12 of every 12 frames
  elsewhere). The system's error is a constant ~355 m over exactly that span.
  All tables keep these frames; excluding them, flight 06's median is 11.0 m
  (LoFTR) and 12.9 m (XFeat + LighterGlue).
- **Flight 07 was excluded outright**: its metadata contains no attitude or
  heading columns, which this system requires. The loader rejects it with an
  explicit error rather than silently producing wrong numbers.
- **The automatic calibration costs about 2 m** versus hand tuning (8.35 m vs
  6.20 m on flight 03), and on two flights it declined to apply any correction
  at all because it could not verify the correction helped on held-out frames.
- **The compass deviation curve is fitted at only two headings**, because the
  survey pattern only flies two. The physical model (hard-iron error) predicts
  a sinusoid in heading, but this flight cannot identify it — with two
  headings it is effectively a two-point lookup.
- **Planar homography assumption.** Valid for near-nadir frames (pitch and
  roll stay within ±5° here); it degrades for oblique views. Building relief
  displacement is the main residual error source and is why ~6 m, not ~1 m, is
  the floor.

---

## Reproducing

```bash
pip install -r requirements.txt

# 1. data (2.04 GB sample of UAV-VisLoc, flight 03)
python -m gdown "https://drive.google.com/uc?id=16tY7tPZiNIoyAhknvyXnp0jAfccIcHtL"
# unzip into $GEOANCHOR_DATA/raw so that raw/03/03.csv exists
# (GEOANCHOR_DATA defaults to D:\GeoAnchorData, see src/paths.py)

python scripts/00_inspect.py          # verify geo-referencing, estimate GSD
python scripts/01b_convention.py      # determine yaw convention empirically
python scripts/02_build_tiledb.py     # DINOv2 descriptors for 2709 tiles
python scripts/03a_cache_northup.py   # cache north-up UAV crops
python scripts/03b_cache_tiles.py
python scripts/03c_retrieval_sweep.py # retrieval quality sweep
python scripts/04f_oracle2.py         # matching accuracy ceiling
python scripts/05_single_frame.py     # PHASE 1 baseline
python scripts/06_odometry.py         # PHASE 2 odometry + drift
python scripts/06b_vo_calibrate.py    # odometry calibration, read by 07
python scripts/06c_yaw_from_map.py    # compass bias measured from the map
python scripts/07_sequential.py       # PHASE 3 fusion  ← main result
python -m pytest tests                # regression: first 150 frames of 07 + async equivalence (~3 min)
python scripts/08_robustness.py       # PHASE 4 degradation + outage
python scripts/11_ablation.py         # PHASE 5 ablation
python scripts/09_figures.py          # figures (add --tr for the Turkish set)
python scripts/12_robustness_figure.py
python scripts/13_blur_fix.py             # blur mitigation
python scripts/00b_download_full.py      # full set: 11 flights, ~24 GB (Hugging Face), read by 20
python scripts/20_multiflight.py          # 9-flight evaluation
python scripts/21_why_flights_differ.py   # why flights differ
python scripts/23_difficulty_figure.py
python scripts/22_summary.py
python scripts/10_demo_video.py       # demo video

# live path (src/live.py): matcher bake-off, 2 Hz replay, health calibration
python scripts/25_matcher_bakeoff.py --matchers "loftr xfeat xfeat-lg lg-superpoint lg-disk" --tag hizli
python scripts/41_gercek_zaman.py --hz 2 --matcher xfeat-lg
python scripts/20_multiflight.py --matcher xfeat-lg --tag xfeatlg_cov
python scripts/20_multiflight.py --matcher xfeat-lg --tag xfeatlg_m2 --esleme-araligi 2
python scripts/20_multiflight.py --matcher xfeat-lg --tag xfeatlg_m4 --esleme-araligi 4
python scripts/42_saglik.py --tag "xfeatlg_cov xfeatlg_m2 xfeatlg_m4" --out 42_saglik_karma

# autopilot in the loop (ArduPilot Windows SITL, see sitl/ortak.py for its path)
python sitl/03_gps_kesintisi.py --kaynak 03 --bas 0.4 --hiz olcum --durgun 1 --hizsiz --inis-kapisi 25

# second dataset, VPAIR: queries + poses.csv into $GEOANCHOR_DATA/vpair/full,
# Copernicus GLO-30 tiles (Copernicus_DSM_*.tif) into $GEOANCHOR_DATA/vpair/dem
python scripts/50_vpair_harita.py         # basemap: NRW DOP + RLP DOP20 over WMS, ±2 km corridor
python scripts/51_vpair_ucus.py --yon-ofset 0 --egim-isaret 1 --yalpa-isaret 1
python scripts/20_multiflight.py --veri $GEOANCHOR_DATA/vpair/ucus --flights vp --matcher xfeat-lg --tag vpair_xfeatlg
python scripts/20_multiflight.py --veri $GEOANCHOR_DATA/vpair/ucus --flights vp --matcher loftr --tag vpair_loftr
python scripts/52_vpair_zorluk.py --veri $GEOANCHOR_DATA/vpair/ucus   # match-rate law, across and within the flight

# manuscript: English figures at IEEE column width, then the arXiv tarball
python scripts/30_paper_figures.py
python scripts/31_arxiv_bundle.py

# do the documents still say what results/ says, and do their paths resolve?
python scripts/32_tutarlilik.py
python scripts/33_baglanti.py
```

The night half needs its own dataset (74 GB) and runs separately:

```bash
python night/indir.py             # download + stream-extract Boson-nighttime
python night/00_olcek.py          # grid unit in pixels, same-modality ceiling
python night/01_taban.py          # three arms: ceiling / LoFTR / RoMa
python night/02_kopru.py roma     # representation sweep
python night/03_dogrulama.py 1000 # which measure separates right from wrong
python night/04_kapi.py           # operating point, held-out
python night/05_kanit.py          # evidence figures
python night/06_uzlasma.py 150    # do the representations find the same frames?
python night/07_yasa.py           # is the failure content or matcher?
python night/08_birlesik.py       # pre-match filter plus post-match gate
```

Hardware used: Windows 11 laptop, **NVIDIA RTX 3050 Ti, 4 GB VRAM**. Peak
usage 1.4 GB — nothing here needs a datacentre GPU.

## Layout

```
src/geo.py              geo-referencing, windowed GeoTIFF access, metric crops
src/flight.py           flight sequence loading
src/features.py         DINOv2 global descriptors (CLS + GeM)
src/tiles.py            satellite tile grid and descriptor database
src/matching.py         LoFTR, XFeat(+LighterGlue), LightGlue, RoMa behind one interface
src/live.py             LiveLocalizer: raw frame + attitude in, position + covariance + health out
src/realtime.py         matching on its own thread, odometry-propagated live filter
src/health.py           calibrated sigma and the unreliable flag
src/geometry.py         attitude-induced offset model, boresight calibration
src/localize.py         single-frame localization (retrieval → verify → correct)
src/odometry.py         visual odometry between consecutive frames
src/particle_filter.py  particle filter with measurement-driven injection
src/sequential.py       the fused sequential system + online calibration
src/degrade.py          six realistic image degradations
```

```
scripts/                every measurement, numbered in the order it was run
sitl/                   ArduPilot SITL: GeoAnchor as a GPS over MAVLink, GPS-loss missions
night/                  thermal night localization (separate dataset, see night/DURUM.md)
paper/                  the manuscript, its figures and the arXiv bundle
space/                  Hugging Face Space that serves the results interactively
results/                the JSON every number in this README comes from (the NPZ
                        arrays behind them are regenerated by the scripts, not committed)
```

`ILERLEME.md` is the full working log — every measurement, every dead end,
every bug found and what it cost. Written as the work happened, in Turkish.

## Data

UAV-VisLoc (Xu et al., 2024, arXiv:2405.11936) — released for non-commercial
research. Satellite basemaps ship with the dataset.

The night section uses Boson-nighttime v1 (`xjh19972/boson-nighttime` on
Hugging Face), released by Xiao et al. with the STHN paper (arXiv:2405.20470).
It is gated but granted instantly; the terms accepted at the gate restrict use
to non-commercial research and education, and the satellite half is Bing
imagery under Microsoft's own terms. The data itself is not committed here —
only the figures needed to show what the measurements mean.

The second daylight dataset is VPAIR (Schleiss et al., 2022,
[AerVisLoc/vpair](https://github.com/AerVisLoc/vpair)), released for academic
use. Its basemap is not VPAIR's own: it is built from the German states' open
orthophotos, NRW DOP (Datenlizenz Deutschland – Zero 2.0) and Rheinland-Pfalz
DOP20 (©GeoBasis-DE / LVermGeoRP 2026, dl-de/by-2-0, data modified), and
ground height comes from the Copernicus GLO-30 DEM. None of it is committed.

## Licence

MIT for the code. The dataset keeps its own terms.
