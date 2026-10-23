# Pace display — what's wrong and how to fix it

Working notes on the pace and SPM shown on the LCD. **The plan agreed on
19/10 is in section 6** (implemented on `dev`), and what changed after the
log 006 session in section 7.

**Updated after `rowing_log003.csv` (19/10)**: branch firmware, 67 min mostly
at 18–20 SPM, and one standing start to 39 SPM near the end (minute 54).
Also uses `rowing_log005.csv` (79 min, 16–21 SPM) and the G rows of
`rowing_log004.csv`.

Hardware: GY-NEO6MV2 board (u-blox **NEO-6M**, GPS only, ceramic patch
antenna), in a single racing shell. The prototype has no enclosure yet and
is strapped to the footrest with elastic bands. That is temporary, and the
mount adds some noise of its own (see README, Future development).

## Summary

- **First, a free fix: the board runs an old `gyro_stroke_detection.py`.**
  That is why the SPM stayed at 18 while you were stopped, and froze at 34
  for the last 13 minutes after the standing start. The repo version already
  fixes both. Re-upload the file (section 2.3).
- **The pace jumping at 18–22 SPM is GPS noise, and rowing more than doubles
  it.** Sitting still the GPS speed scatters by 0.16 m/s (close to the
  NEO-6M's 0.1 m/s spec). While rowing it is 0.36 m/s, with the same 12
  satellites and HDOP. The footrest is the prime suspect (section 2.1).
- **On the standing start the display was useless for the first ~5 s**:
  a dash, then 7:31, then 4:52, while the GPS already measured 3:38 and 2:51.
  It only matched the GPS after ~8 s. The cause is the averaging window
  (still full of the seconds at rest) combined with the old SPM detector. The
  GPS itself kept up: its speed agrees with its positions to within a second
  (section 2.2).
- **The SPM took 12 s to show the real rate** (38) after the start. A median
  of the last 3 strokes would have shown it at 7.5 s, and stays as steady as
  today in normal rowing (section 4).
- **Your proposal (Option A) holds on the new log.** Steady pace range within
  10 s: 13.6 → 9.2 s typical, 26 → 19 s worst 1 in 10.
- **5 Hz is possible on the NEO-6M**, even at the current 9600 baud
  (section 5, Option B).
- **The IMU columns really are shifted.** I re-checked straight from the raw
  CSV text; section 3 gives three checks you can do yourself.

## 1. What you saw on the water

1. At a steady 18–22 SPM the pace still moves around a lot.
2. On a standing start (30–40 SPM) the pace felt too slow to update.
3. The SPM is steady, but slow to follow big changes such as a start.

## 2. What the logs show

### 2.1 The jumping at low rate is GPS noise, and rowing doubles it

| | m/s |
|---|---|
| Real speed swing within a stroke (accelerometer, log005, ~3.4 m/s) | 1.33 peak-to-peak |
| The same swing as the GPS reports it | 0.18 peak-to-peak |
| GPS speed noise **while rowing** (log003) | 0.36 |
| GPS speed noise **sitting still / drifting**, same session | 0.16 |
| NEO-6M spec | 0.1 |

The receiver smooths away almost all of the real swing within the stroke.
What makes the pace jump is the receiver's own noise, and that noise is 2.3×
higher while rowing. Satellites used (12) and HDOP (1.0–1.1) are the same in
both cases, so it isn't the sky.

**Why the footrest matters** (you asked what the point was):

- **The antenna sits low, just above the water**, which reflects GPS signals.
- **Your legs and torso move right over and next to it on every stroke**, so
  the satellites behind you are blocked and unblocked every stroke, most of
  all at the catch. In log003 the noise is highest just after the catch
  (0.37 vs 0.26–0.33 m/s at other points of the stroke). The receiver's
  smoothing blurs such a pattern, so this is a hint, not proof.

If the antenna placement is the cause, moving it is the largest improvement
available, and no software can do the same. The current mount is
temporary, so this waits for the proper enclosure and mount. It is noted in
the README under Future development.

### 2.2 The standing start in log003, second by second

**Which start this is.** You gave the range 8256–8448 m. On the board's
distance (the one on the LCD, which skips drifting since this branch) that
range is minute 54.45–60.55: the end of the hard piece, a 4.4 min stop, and
a minute of light paddling at 19 SPM. That isn't a standing start.

Counted as the plain sum of every coordinate step (presumably how OpenCoxUI
shows distance), 8256–8448 m is minute 53.35–55.18. That contains exactly one
standing start: from 8287 m on that count (8171 m on the LCD) at minute 54.1,
to 38–40 SPM and 5.06 m/s. It's the one analysed below. Nothing in the
analysis changes.

**What the display showed** (t = 0 is the last fix at rest):

| t | Speed from GPS positions | GPS speed field | Shown on the board |
|---|---|---|---|
| 1 s | 5:24 | 4:29 | — |
| 3 s | 3:38 | 3:13 | 7:31 |
| 4 s | 2:51 | 3:27 | 4:52 |
| 5 s | 2:14 | 2:14 | 2:51 |
| 6 s | 2:11 | 2:11 | 2:30 |
| 8 s | 2:02 | 1:57 | 2:06 |
| 13 s | 1:48 | 1:46 | 1:55 |

The speed from positions and the GPS speed field are independent ways of
measuring speed, and they agree to within a second. So the GPS kept up with
itself, and the bad part is our display: useless for ~5 s, roughly right
after ~8 s. The SPM on the board meanwhile showed the stale 18, then "--",
then 33 from 5 s.

**The same start with Option A's 2-s start window** (pace from the GPS speed
field):

| t | Raw GPS | Shown on the board | Option A (2 s start window) |
|---|---|---|---|
| 1 s | 4:30 | — (below 1 m/s) | — |
| 3 s | 3:14 | 7:30 | 3:14 |
| 5 s | 2:14 | 2:52 | 2:43 |
| 6 s | 2:12 | 2:31 | 2:13 |
| 8 s | 1:57 | 2:07 | 2:04 |
| 12–23 s | 1:39–2:04 | 1:45–2:02 | same as board |

- **The first seconds were the worst.** The old detector still reported
  SPM 18 from before the stop, so the window was 7 s and mostly filled with
  zeros. The fixed detector would use 5 s, and Option A uses 2 s.
- **After ~6 s the display trailed the raw GPS by about 1 s.** That is the
  cost of a 4 s window at 33–39 SPM.
- **The boat needs ~13 s to reach full speed** (6–8 strokes), so part of the
  "slow" feeling is the real acceleration.
- **How far the receiver as a whole trails the boat is still open.** Its
  speed and its positions agree, but both come from the same receiver.
  Compared with the accelerometer integrated from rest it is ~0.5–2 s
  behind, and my integration drifts. With the IMU columns fixed and 5 Hz,
  the next log will let this be measured properly.
- **The first stroke from rest cannot be detected as a catch**, because there
  is no deceleration when the boat isn't moving. The first catch was found at
  2.5 s and the first SPM shown at ~4.5 s. That is inherent to catch-based
  detection.

### 2.3 The SPM on the board is an old version

Replaying log003 through the detector from commit `b0f528a` (before
`64f143b`) reproduces the logged SPM in **3766 of 3766** G rows. The repo
version matches only 2532. Commit `64f143b` added two safeguards the board is
missing:

- **Stale reset:** SPM goes to 0 after 4.3 s without a catch. Without it, the
  SPM stayed at 18 while you sat still before the start.
- **Starvation recovery:** if catches stop being recognised, the detector
  lowers its "big peak" level until they register again. Without it, the huge
  peaks of the start pushed that level so high that nothing counted
  afterwards, and the SPM froze at 34 for 13 minutes. The repo version shows
  0 when you stop, and 19–20 for the paddling after the start.

`main.py` and `gps.py` on the board are current: the distance gate worked.
Re-upload all the `.py` files so the board matches the branch.

## 3. The IMU columns are shifted (and how to check it yourself)

You don't think the columns are misplaced, so here is how I checked, and how
you can.

**It isn't a CSV-reading problem.**

- In log003 every row has exactly 28 fields, the same as the header:
  436,621 A rows, 3,766 G and 1,767 S.
- The checks below use `awk` on the raw text, A rows only, with no CSV
  library involved.
- S rows have their own columns and never share a row with A data, so they
  can't move anything (what they are is explained at the end of this section).

**Check 1 — gravity (any spreadsheet).** An accelerometer always reads about
1 g, even at rest, because gravity never switches off.

| Formula on every A row | log003 | log005 |
|---|---|---|
| √(accel_x² + accel_y² + accel_z²) | 0.083 g, never 0.9–1.1 g | 0.091 g |
| √(accel_z² + (gyro_x·0.008)² + (gyro_y·0.008)²) | **0.986 g**, inside 0.9–1.1 g in 98% of rows | **0.992 g** |

(0.008 = 131/16384, which undoes the gyro scaling and converts to g.)

**Check 2 — gyro averages.** `gyro_x` and `gyro_y` average −71.5 and
+97 °/s over the whole of log003. A real gyro averaging −71.5 °/s would mean
the boat turned around about 875 times in that hour. A real gyro averages
near 0, like `gyro_z` does (−2.3 °/s).

**Check 3 — bench, 1 minute.**

1. Put the device flat on a table, start `main.py`, and stop it with Ctrl-C.
2. In the REPL, run `mpu.get_accel_data(g=True)`. It reads the accelerometer
   registers directly and shows about 1 g on one axis.
3. Run `mpu.read_fifo()[-1]` (what gets logged). It shows nearly 0 g on all
   three "accel" values.

The FIFO overflows again while you type, so its shift may differ from the
log's, but it won't show gravity on `accel_x/y/z`.

**Why it looks consistent:** the values are real sensor data under the wrong
names. Every session overflows the FIFO exactly once at startup, so the
shift is always the same. The SPM detector works because it was tuned on
these columns.

**Cause:**

- The MPU6050 FIFO holds 1024 bytes and fills in 0.85 s at 100 Hz × 12 bytes.
- Startup takes longer than that: SD init plus ~1.7 s of GPS config sleeps.
- On overflow the chip drops the oldest bytes. Because 1024 isn't a multiple
  of 12, every packet read afterwards is misaligned by 2 values.
- `read_fifo()` has no overflow handling.

| Logged column | Is actually |
|---|---|
| `accel_x`, `accel_y` | gyro Y, gyro Z (in the wrong units) |
| `accel_z` | accel X |
| `gyro_x`, `gyro_y` | accel Y, accel Z (in "°/s", i.e. g × 125) |
| `gyro_z` | gyro X |

**Consequences:**

- **The "gyro" SPM detector really runs on accelerometer Y.** It works, but a
  second overflow during a session (an SD stall of ~0.85 s) would rotate the
  columns again and silently break the SPM until reboot.
- **`PicoStrokeDetector` and the S rows get two gyro axes plus one accel
  axis as "accel"**, so their values mean nothing so far. It also probably
  explains why the accelerometer approaches in `CHANGES_GYRO_SPM.md` failed.
- **Every logged A row has the same shift.** OpenCoxUI can remap old logs with
  the table above.

**The fix is small:**

- Reset the FIFO right before the main loop.
- Detect an overflow during the session, reset the FIFO and accept a gap.
- Keep feeding the SPM detector the same physical signal: accel Y × 16384/131,
  the same numbers it was tuned on. Otherwise the fix silently changes its
  input.
- Update `CHANGES_GYRO_SPM.md`.

**What the S rows are:** one row per completed stroke, written by the
original accelerometer stroke detector (`PicoStrokeDetector`, added in
commit `f53ae88`). Each holds the stroke duration, SPM, catch/exit
"durations" and five stroke-shape numbers, timestamped at the catch that
ends the stroke. log003 has 1,767 of them for 918 real strokes, the double
counting that `CHANGES_GYRO_SPM.md` describes. With the shifted input that is
no surprise.

## 4. Making the SPM react faster

Now the SPM is 60 / the mean of the last 5 stroke intervals. On the log003
start (real rate 38–40 SPM, strokes 1.51–1.59 s apart):

| Rule | Shows ≥38 from | Steady rowing: jumps of 3+ SPM |
|---|---|---|
| Mean of last 5 (now) | 12.2 s | 1.0–1.3% of strokes |
| **Median of last 3** | **7.5 s** | 1.2–1.9% of strokes |
| Restart the average when a stroke is >10% off | 5.9 s | 2.8–7.8% of strokes |

**Recommendation: median of the last 3.** It is 5 s faster on a start, about
as steady as today in normal rowing, and a single wrong catch can't move it.
The restart rule is faster still, but too jumpy.

## 5. Options for the pace

### Option A — window that shrinks with SPM, plus start mode (your idea)

**How it works:**

- The window depends on the SPM:

  | SPM | ≤20 | 24 | 28 | 30 | 32+ | unknown |
  |---|---|---|---|---|---|---|
  | Window | 10 s | 8 s | 5 s | 4 s | 3 s | 5 s |

- **Start mode:** for 15 s after any fix below 1 m/s, the window is 2 s. A
  start changes the speed far more than the noise does, and the seconds at
  rest are kept out of the average.

| | Current branch | Option A |
|---|---|---|
| Steady 16–23 SPM, pace range within 10 s, typical (log003 / log005) | 13.6 s / 12.8 s | 9.2 s / 8.7 s |
| Same, worst 1 in 10 | 26.0 s / 31.2 s | 19.0 s / 19.7 s |
| After a stop, display behind raw GPS (median, log005) | 6 s | 3 s or less |
| Standing start (log003), pace at 3 s / 6 s | 7:30 / 2:31 | 3:14 / 2:13 |

**Limits:**

- It can't remove the receiver's noise or delay.
- At 30+ SPM the short window shows more noise.
- A rate change while already rowing is only picked up as fast as the SPM
  moves, so it should come with the median-of-3 SPM.

**Cost:** ~20 lines in `main.py`.

### Option B — 5 Hz GPS on the NEO-6M

**Decided: do it, provided accuracy holds (section 6).**

**What the module can do:** 5 Hz is its maximum. The spec accuracy is the
same at 1 and 5 Hz. GY-NEO6MV2 boards are often clones or recycled chips,
though, so the test session must confirm that it really delivers 5 fixes a
second.

**The simplest way, keeping 9600 baud and the NMEA parser:**

- Set the navigation rate to 200 ms.
- **RMC on every fix (5 Hz).** It carries time with hundredths, position and
  speed: ~350 bytes/s.
- **GGA once a second.** The CFG-MSG rate counts fixes, so 5 = once per
  second. GGA also carries HDOP, so GSA can go.
- **VTG off**: it repeats RMC's speed. **GSV** once every few seconds, or off.
- In total ~450 bytes/s of the 960 that 9600 baud carries, so no baud change
  is needed.

**Alternative: binary UBX-NAV-VELNED at 5 Hz** (44 bytes each), next to NMEA
at 1 Hz.

- It adds the receiver's own **speed accuracy estimate** for every fix. That
  would show directly when you shadow the antenna, and a filter could use it.
- It needs a small binary parser alongside the NMEA one.
- (NAV-PVT, which I mentioned before, doesn't exist on the NEO-6.)

**Code changes:**

- Write a G row on every new fix instead of on the 1-s timer. That also
  fixes the 2–7% of fixes missing from the logs today. Files grow ~5%.
- Keep the distance on one fix per second: summing 5 short steps a second
  adds the position jitter into the distance.

**What 5 Hz would fix:**

- At a start, the wait for the next fix drops from up to 1 s to 0.2 s.
- Each window holds 5× more fixes. That reduces noise somewhat, but not 5×,
  because close fixes are correlated by the receiver's filter.
- Each stroke is covered by 8–15 fixes, so averaging exactly one stroke
  becomes possible.

**What it won't fix:** the noise from rowing (2.1). Worth testing, but
moving the antenna probably matters more.

### Option C — receiver settings and antenna placement

#### Dynamic platform models on the NEO-6M (UBX-CFG-NAV5, `dynModel`)

The receiver's internal filter assumes a type of motion. The model sets
those assumptions and the limits outside which it rejects a fix. u-blox 6
has these:

| # | Model | Max altitude / horizontal / vertical speed | What it assumes |
|---|---|---|---|
| 0 | Portable (default) | 12000 m / 310 / 50 m/s | Low accelerations; general purpose |
| 2 | Stationary | 9000 m / 10 / 6 m/s | Antenna doesn't move; speed forced to 0 — timing use |
| 3 | Pedestrian | 9000 m / 30 / 20 m/s | Low acceleration and speed — heavier smoothing |
| 4 | Automotive | 6000 m / 100 / 15 m/s | Car-like dynamics, low vertical acceleration |
| 5 | Sea | 500 m / 25 / 5 m/s | Zero vertical speed; sea level |
| 6 | Airborne <1g | 50000 m / 100 / 100 m/s | Higher dynamics, least smoothing; no 2D fixes |
| 7 | Airborne <2g | 50000 m / 250 / 100 m/s | As above |
| 8 | Airborne <4g | 50000 m / 500 / 100 m/s | As above |

Which to test:

- **Sea (5)**: there is no vertical movement on water. Check that positions
  don't get worse, since it assumes sea level and the lake is above it.
- **Automotive (4)**: low vertical acceleration, without the sea-level
  assumption.
- **Pedestrian (3)** would probably be calmer but slower at starts.
- **Airborne (6)** would probably be faster but noisier.

#### Other settings

- **Elevation mask** (`minElev` in the same message, default 5°): raise it
  to 10–15° to drop low satellites, which suffer most from water reflections
  and from your body.
- **SBAS/EGNOS** (UBX-CFG-SBAS): small gain for position, little for speed.
- The NEO-6 is GPS only, so GLONASS or Galileo can't be added.

#### Antenna placement — probably the biggest lever

Most GY-NEO6MV2 boards connect the ceramic patch through a short cable with a
small IPEX/u.FL plug. That means the antenna can be moved without moving the
device, using an extension cable, or replaced by an active antenna if the
board powers one (check yours).

Place it behind you (stern deck, behind the seat) or as high as possible,
away from your body. In log003, sitting still gave 0.16 m/s of noise against
0.36 while rowing. If rowing with the antenna moved gets close to 0.16, that
alone halves the noise, and every window could be shorter for the same
steadiness.

#### Test session (no log format change)

- Switch the dynamic model every 5 minutes on a fixed schedule, sending
  CFG-NAV5 at runtime. The analysis knows the schedule, so the conditions
  are the same for every model.
- Ideally, a second session with the antenna moved and everything else equal.

### Option D — combine GPS with the accelerometer

**The idea:**

- The accelerometer sees the real surge immediately.
- The GPS keeps the long-term average right.
- Show the average over the last stroke.

This is the only option that removes both the noise and the receiver's
delay. It needs the FIFO fix first, plus calibration of the forward axis,
scale and bias; my integration drifted both on log005 and on the log003
start.

A first prototype was not better than Option A. It is the biggest piece of
work, and only worth it if A–C aren't enough.

## 6. Plan (agreed 19/10)

The goal stays a **stable** pace. "It's GPS noise" explains it, but doesn't
excuse it.

**Already decided:**

- You re-upload all `.py` files to the board, so the SPM detector is the
  current one (2.3).
- Mounting and antenna placement wait for a proper enclosure. They are noted
  in the README under Future development.

**Implemented on `dev` (20/10), not yet tested on the water:** 5 Hz in `cb534ff`, the IMU fix in `a2c59a4`, the SPM median in `3aec041`.

1. **5 Hz GPS** (Option B):
   - Navigation rate 200 ms. RMC on every fix, GGA once a second, GSV every
     5 s, GSA and VTG off. About 480 bytes/s, so 9600 baud stays.
   - A G row on every new fix instead of on a 1-s timer (README log table
     updated to say 5 Hz).
   - Distance still built from one-second steps.
   - Pace window still in seconds, so each window simply holds 5× the fixes.
2. **IMU column fix** (section 3):
   - Reset the FIFO before the main loop, and handle an overflow during the
     session.
   - The SPM detector keeps getting the same physical signal (accel Y in
     its old units). Later changed to the fore-aft acceleration from Y and Z
     (`SPM_AXIS_WEIGHTS`), which misses fewer strokes: see the README,
     "Mounting and the SPM axis".
   - From then on the logged A columns are correct, so OpenCoxUI has to
     tell old (shifted) logs from new ones. The gravity check in section 3
     does that automatically.
   - Update `CHANGES_GYRO_SPM.md`.
3. **SPM: median of the last 3 strokes** (section 4).

Steps 2 and 3 are small and independent of 1. I'd do all three, as separate
commits, before the next session, so one outing tests everything.

**Next session — what to check:**

- **5 Hz is real:** 5 G rows per second with distinct times. GY-NEO6MV2
  boards are often clones.
- **Accuracy holds:** speed noise while sitting still close to log003's
  0.16 m/s, and the track and distance consistent with 1 Hz sessions. If 5 Hz
  is worse, go back to 1 Hz.
- **A standing start and a few minutes at 18–22 SPM**, to measure the pace
  stability and the delay at the start again. Also how far the receiver
  trails the boat, now that the accelerometer data will be right.

**If the pace still isn't stable enough after that:** re-tune the pace window
for 5 Hz (Option A: long at low rate, short at high rate, a short window
right after a stop). Or change approach: GPS + accelerometer (Option D),
which becomes realistic once the IMU data is correct.

## 7. After log 006 (23/10): pace per stroke

Firmware `dev` at `2a6b937`: 5 Hz, fixed IMU columns, SPM from the median of
3 strokes along the fore-aft axis, pace from a 2-stroke time window.

- **SPM: right as it is.** Leave it.
- **5 Hz is real** (93% of fixes arrive), and it shows the boat surging
  within every stroke: a median 0.46 m/s peak to peak, against ~0.18 at 1 Hz.
- **The LCD pace was readable but distracting**: the time window slid with
  every fix and the shown value changed 116 times a minute in steady rowing.
- **Now (`pace.py`)**: the mean GPS speed over the last 2 strokes, catch to
  catch, set at each catch and shown to the half second. ~20 changes a
  minute, and the 28 SPM piece in log 006 shows up as fast as before. With no
  catch for a stroke at 14 SPM, the plain 5 s average, once a second.
- **The LCD time counts rowing only**, on the same steps as the distance.
- **OpenCoxUI** gets the same per-stroke pace (one value per stroke, not
  averaged over 2) in place of pace from position steps, which at 5 Hz were
  mostly position jitter.

## 8. Branches

- `main` has the distance gate (tested on the water and working).
- `dev` is where new features are tested. It holds everything above plus
  the 2-stroke pace average, which the next session will test alongside the
  three changes.
