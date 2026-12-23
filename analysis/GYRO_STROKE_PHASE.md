# Gyro vs stroke phase on the water-test logs

Findings from `gyro_stroke_phase.py` on `rowing_log003/005/006/007.csv`
(the four water tests), plus what the gyro would add. Analysis only — the
firmware pipeline and the WebUI are untouched; the proposal is at the end.

## What the logger actually records (preflight)

The gyro **is** logged. Every `A` row (100 Hz, MPU6050 FIFO, DLPF cfg 3)
carries `accel_x/y/z` (g) and `gyro_x/y/z` (deg/s, ±250 dps range,
GYRO_SCALE 131) plus `stroke_flag`; every GPS fix is a `G` row at 5 Hz.
The WebUI parses the gyro columns but never uses them — all current
analysis is accel + GPS. Note from DEV_NOTES: until 26/10/2026 the SPM
detector was "gyro"-based but was actually tuned on a `gyro_x` column that
a FIFO overflow had filled with accel Y; the FIFO fix makes the gyro axes
genuine now.

## Where the gyro marks the stroke

Strokes are flag-to-flag windows (accel SPM detector), restricted to
continuous rowing (1.2–5 s gaps). Phase 0% = the `stroke_flag`, which the
detector docstring places at the drive's acceleration rise, ~1 s after the
real catch at ~20 SPM (measured: the flag sits 1.9–2.3 s before the catch
dip of its own window, i.e. ~1 s after the previous catch). Per-stroke
event positions, all four logs:

Phase % of flag-to-flag (mean ± std) and ms relative to the per-stroke
accel catch dip (the real catch; negative = before it):

| Event | Signal | Phase | Rel. to catch | Amp | SNR |
|---|---|---|---|---|---|
| Catch deceleration (real catch) | accel dip | 65–71% ± 3.5–4.7 | 0 (anchor) | −0.36…−0.46 g | 2.9–7.9 |
| Drive rise = the flag | accel peak | 95–100% ± 1.5–2.2 | −1.9…−2.3 s ± 0.2–0.3 | +0.21…+0.24 g | 3.0–4.6 |
| Spike just after the flag | gyro peak A (all axes, strongest y/z) | 5–8% ± 4–7 | −1.8…−2.1 s | +3…+12 dps | 1.5–2.6 |
| Mid-recovery trough | gyro trough | 29–31% ± 7–8 | ≈ −1.1…−1.4 s | −2.9…−4.1 dps | 2.0–2.9 |
| **Catch hump** | gyro peak B (z) | 61–62% ± 6.5–7.2 | **−0.1…−0.3 s ± 0.2–0.3** | +3.8…+6.4 dps | 1.4–1.8 |
| **Late-drive negative spike** | gyro trough B (z) | 78–82% ± 5–7.6 | **+0.3…+0.5 s ± 0.2–0.3** | −2.7…−7.3 dps | 1.6–2.1 |

Anchoring with physics: phase-averaged GPS boat speed is maximal at
78–98% of the stroke — the finish/blade exit sits at the flag (0%), and
the catch (blade entry) is the accel dip at ~65–70%. Per-stroke GPS speed
is too coarse (5 Hz) to anchor events per stroke (min/max std 0.6–1.2 s).
So in stroke terms:

- **Catch (entry)**: gyro peak B fires 0.1–0.3 s *before* the accel dip —
  the entry pitch leads the braking. Both mark it; the accel dip is the
  tighter of the two.
- **Finish (exit)**: at the flag (~0%, speed max). Whether the blade-exit
  pitch is gyro peak A (just after the flag) or trough B (+0.3–0.5 s after
  the catch, late drive) cannot be settled from these logs alone — that
  needs on-water ground truth (camera or a footstretcher load cell).
- Drive fraction of the stroke: 0.29–0.35 ± 0.03–0.05 — the expected ~1:2
  drive:recovery ratio, measurable from the accel dip alone.
- Gyro y/z carry the largest stroke-locked amplitude (roll-dominated: the
  40° mount puts fore-aft in the Y–Z plane, so X is the pitch axis and
  shows the smaller, cleaner peak A).

## How clean vs the accel-based SPM detection

- Within flag-defined strokes, the gyro peak A is found in 100% of bout
  strokes, offset from the flag by 138–269 ms ± 155–184 ms; stroke
  interval med agrees with the flag interval to <0.1 SPM on every log
  (19.6 vs 19.6 on log003), interval cv comparable (accel 8–13.6%, gyro
  9–16.5%).
- Like-for-like: the firmware's own `SpmDetector` (same adaptive
  big/small classification) replayed on each gyro axis over-detects —
  1.2–2.9x more catches than flags, only 56–80% matched within 700 ms,
  median SPM 25–33 instead of ~19. The gyro has 2+ comparable peaks per
  stroke that the classifier cannot separate as cleanly as the accel's
  single dominant peak. **The accel signal is the cleaner stroke-rate
  source; the gyro adds phase events, not precision.**

## What the gyro adds

1. **Rowing/not-rowing gate without GPS.** 1 s RMS of the high-passed
   gyro magnitude separates rowing (median 3.3–4.9 dps) from still
   (0.95–1.4 dps). Against the firmware's GPS ≥1 m/s gate, a 1.5–2.0 dps
   threshold agrees on 79–89% of valid time and almost never misses real
   rowing (2.9–13.9% rowing&quiet); the disagreements are mostly
   "GPS-still but gyro-active" (33–43% of still time at 2 dps) with
   identical hdop/sats medians — i.e. real boat motion while the GPS
   speed reads <1 m/s (wave rocking, drifting, maneuvering), not a GPS
   artifact. The real value: the current gate needs a GPS fix; the gyro
   gate works before the first fix or under cover.
2. **Per-phase pace.** Splitting each stroke at the accel catch dip:
   drive 3.06–3.36 m/s vs recovery 2.84–3.34 m/s — a real 0.2–0.5 m/s
   difference, i.e. per-500 m pace per phase (drive ~149–163 s, recovery
   ~150–176 s) is measurable from data already logged.
3. **Stroke-rate cross-check from an independent sensor** (rotation vs
   translation), robust to a mounting change that would blind the accel
   axis weights — as a check, not as the primary detector.

## Proposal (not implemented — for agreement)

- **WebUI**: new `js/gyro.js` module (no changes to the existing
  pipeline): per-stroke phase profile from gyro + accel, catch/finish
  markers as above, per-phase pace next to the current per-stroke pace,
  and a gyro activity chart. The `stroke_flag`-based strokes stay as
  they are.
- **Firmware**: optionally a gyro-RMS rowing gate (threshold ~2 dps) as
  fallback when there is no GPS fix (distance/rowing time today need GPS
  speed). On-boat validation required before it gates anything real;
  SPM detection stays accel-based — it is measurably the cleaner source.
- **Validation**: confirm which gyro event is the true blade exit with
  one filmed session before labelling peak A / trough B as "finish" in
  the UI.
