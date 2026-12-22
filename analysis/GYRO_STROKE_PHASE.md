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
real catch at ~20 SPM. Per-stroke event positions (mean ± std of phase,
all four logs):

| Event | Signal | Phase | Amp (per stroke) | SNR |
|---|---|---|---|---|
| Catch deceleration (real catch) | accel dip | 65–71% ± 3.5–4.7 | −0.36…−0.46 g | 2.9–7.9 |
| Drive rise = the flag | accel peak | 95–100% ± 1.5–2.2 | +0.21…+0.24 g | 3.0–4.6 |
| Spike just after the flag | gyro peak A (all axes, strongest y/z) | 5–8% ± 4–7 | +3…+12 dps | 1.5–2.6 |
| Mid-recovery trough | gyro trough | 29–31% ± 7–8 | −2.9…−4.1 dps | 2.0–2.9 |
| **Catch hump** | gyro peak B | 61–62% ± 6.5–7.2 | +3.8…+6.4 dps | 1.4–1.8 |
| **Late-drive negative spike** | gyro trough B | 78–82% ± 5–7.6 | −2.7…−7.3 dps | 1.6–2.1 |

Anchoring with physics: boat speed (GPS) is maximal at 78–98% of the
stroke — the finish/blade exit sits at the flag (0%), and the catch
(blade entry) is the accel dip at ~65–70%. So in stroke terms:

- **Catch (entry)**: gyro peak B at ~61% leads the accel dip at ~67% —
  the pitch spike at blade entry precedes the deceleration. Both mark it.
- **Finish (exit)**: at the flag (~0%/100%, speed max); the sharp gyro
  peak A at ~5–8% fires right after it. Whether the blade-exit pitch is
  peak A or trough B (~80%) cannot be settled from these logs alone —
  that would need on-water ground truth (camera or a footstretcher load
  cell).
- Gyro y/z carry the largest stroke-locked amplitude (roll-dominated:
  the 40° mount puts fore-aft in the Y–Z plane, so X is the pitch axis
  and shows the smaller, cleaner peak A).

## How clean vs the accel-based SPM detection

- Within strokes, the gyro peak A is found in 100% of bout strokes, offset
  from the flag by 138–269 ms ± 155–184 ms. The accel dip is tighter:
  phase std 3.5–4.7% vs gyro 4–8%, SNR 3–8 vs 1.4–3. **The accel markers
  are the cleaner per-stroke markers; the gyro adds phase events the
  accel doesn't separate (peak A / trough B), not precision.**
- Stroke rate from the gyro: median flag-to-flag interval agrees with the
  gyro-marker interval to <0.1 SPM on every log (e.g. 19.6 vs 19.6 on
  log003); interval cv is comparable (accel 8–13.6%, gyro 9–16.5%).
- A gyro-only detector without the flag windows over-detects 1.6–2.4x
  (two candidate peaks per stroke, A and B; naive thresholding reads
  28–33 SPM instead of ~19). It needs the same adaptive big/small
  classification the accel detector already has — the gyro is not a
  free simpler SPM.

## What the gyro adds

1. **Rowing/not-rowing gate without GPS.** 1 s RMS of the high-passed
   gyro magnitude separates rowing (median 3.3–4.9 dps) from still
   (0.95–1.4 dps) on all logs; agreement with the firmware's GPS ≥1 m/s
   gate is 79–89% at a 2 dps threshold. The disagreements are mostly
   "GPS-still but gyro-active" (32–41% of still time — wave rocking,
   maneuvering, GPS speed noise around 1 m/s). The real value: the
   current gate needs a GPS fix; the gyro gate works in tunnels/bridges
   or before the first fix.
2. **Per-phase pace.** Splitting each stroke at the catch (accel dip):
   drive 3.06–3.36 m/s vs recovery 2.84–3.34 m/s — a real 0.2–0.5 m/s
   difference, i.e. per-500 m pace per phase (drive ~149–163 s, recovery
   ~150–176 s) is measurable from data already logged.
3. **Stroke rate cross-check from an independent sensor** (rotation vs
   translation), robust to a mounting change that would blind the accel
   axis weights.

## Proposal (not implemented — for agreement)

- **WebUI**: new `js/gyro.js` module (no changes to the existing
  pipeline): per-stroke phase profile from gyro + accel, catch/finish
  markers as above, per-phase pace next to the current per-stroke pace,
  and a gyro activity chart. The `stroke_flag`-based strokes stay as
  they are.
- **Firmware**: optionally a gyro-RMS rowing gate as fallback when there
  is no GPS fix (distance/rowing time today need GPS speed). On-boat
  validation required before it gates anything real; SPM detection
  stays accel-based — it is at least as clean and is already tuned.
- **Validation**: confirm which gyro event is the true blade exit with
  one filmed session before labelling peak A / trough B as "finish" in
  the UI.
