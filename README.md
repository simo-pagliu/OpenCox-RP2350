# OpenCox RP2350

MicroPython firmware for the OpenCox rowing telemetry logger. Runs on a
Raspberry Pi Pico 2 W (RP2350) and records synchronised accelerometer, GPS and
stroke data to a microSD card as CSV.

Part of [OpenCox](https://github.com/simo-pagliu/OpenCox):

| Repo | Contents |
|------|----------|
| **OpenCox-RP2350** (this one) | Pico 2 W firmware |
| [OpenCoxUI](https://github.com/simo-pagliu/OpenCoxUI) | Web app and analysis pipeline for the logs |

## Hardware

- Raspberry Pi Pico 2 W (RP2350)
- MPU6050 accelerometer / gyroscope
- u-blox NEO-6M GPS (GY-NEO6MV2 board) on UART, run at 5 Hz
- microSD card breakout (SPI), card 32 GB or smaller
- 20x4 I2C character LCD (optional — the firmware runs without it)

## Wiring

All signals are on the left-hand side of the board (physical pins 1–20).
Power comes from pins 36 and 38 on the right, feeding a 3V3 rail and a GND
rail that every module connects to.

| Module | Module pin | Pico physical pin | GPIO |
|--------|-----------|-------------------|------|
| GPS | RX | 1 | GP0 (UART0 TX) |
| GPS | TX | 2 | GP1 (UART0 RX) |
| microSD | MISO | 11 | GP8 (SPI1 RX) |
| microSD | CS | 12 | GP9 |
| microSD | CLK | 14 | GP10 (SPI1 SCK) |
| microSD | MOSI | 15 | GP11 (SPI1 TX) |
| LCD | SDA | 16 | GP12 (I2C0) |
| LCD | SCL | 17 | GP13 (I2C0) |
| MPU6050 | SDA | 19 | GP14 (I2C1) |
| MPU6050 | SCL | 20 | GP15 (I2C1) |
| all | VCC | 36 | 3V3(OUT) |
| all | GND | 38 | GND |

### Pull-up resistors

The SD breakout has no pull-up resistors of its own. Fit 10k from each of
these lines to the 3V3 rail:

- **MISO** (GP8) — the card releases this line whenever CS is high
- **CS** (GP9) — holds the card deselected while the Pico boots and GP9 is
  still an input

Do **not** fit one on CLK. It is host-driven, the SD specification does not
call for it, and it only adds load once the SPI clock is raised.

### Notes

- Physical pin 13 is GND, sitting between SD CS (pin 12) and SD CLK (pin 14).
  Leave it empty; a wire one row off lands on ground and fails silently.
- GPS RX goes to the Pico's TX and vice versa.
- On the Pico 2 W, GP23/24/25/29 belong to the CYW43 wireless chip. Nothing
  here touches them.

## Mounting and the SPM axis

The board sits on the footrest tilted ~40° about the accelerometer's X axis.
X points across the boat (side to side), so the boat's direction of travel
lies in the sensor's Y-Z plane. At rest, gravity reads about
(0.06, −0.57, 0.78) g on X, Y and Z (rowing_log003).

SPM is detected from the acceleration along the direction of travel: every
stroke shows one deep deceleration dip at the catch, then a sharp rise in
the drive. Which accelerometer axes make up that direction is set in
`main.py` by `SPM_AXIS_WEIGHTS`, one weight per axis (x, y, z). The detector
reads `wx·ax + wy·ay + wz·az`. The weights are normalised, so only their
proportions matter.

| Mounting | `SPM_AXIS_WEIGHTS` |
|---|---|
| Current: tilted ~40° about X, X across the boat (default) | `(0.0, 0.766, 0.643)` = (0, cos 40°, sin 40°) |
| Y and Z, angle unknown | `(0, 1, 1)` (45°) |
| Flat, Y along the boat | `(0, 1, 0)` |
| Flat, X along the boat | `(1, 0, 0)` |
| Any other | the direction of travel in sensor axes, e.g. `(0.2, 0.7, 0.6)` |

A negative weight flips an axis. Choose the signs so that the catch shows up
as a dip, as it does with the current mount; the detector was tuned that
way. All-zero weights are rejected at startup.

To find the weights for a new mounting:

- **From gravity:** with the boat still and level, and X across the boat,
  the tilt is `atan2(−ay, az)` (36° in rowing_log003), and the weights are
  `(0, cos tilt, sin tilt)`.
- **From a log:** plot a minute of rowing. Use the axes that show the deep
  dip at every catch, weighted by how deep the dip is on each.

Why Y and Z together, against an offline reference of every catch
(zero-phase filtered, whole-signal search):

| Detector input | Strokes missed, rowing_log003 | rowing_log005 |
|---|---|---|
| Y only (used until Oct 2026) | 5.4% | 3.9% |
| Y and Z at 40° (default) | 0.3% | 1.5% |
| Z only | 14.8% | 24.4% |
| X only | ~100% | 96% |

No version counted extra strokes, and none counted strokes during a 4 min
stop. With Y and Z, each stroke's main peak also stands out 3–4× more from
the rest of the stroke.

## Layout

| File | Purpose |
|------|---------|
| `main.py` | Entry point: hardware init, main loop, logging cadence |
| `sdcard.py` | Official MicroPython SD card driver (micropython-lib) |
| `gps.py` | NMEA parsing, UBX configuration, distance and rowing time |
| `pace.py` | LCD pace: mean GPS speed over the last 2 strokes, updated at each catch |
| `mpu6050.py` | Accelerometer/gyro driver with FIFO sampling |
| `gyro_stroke_detection.py` | SPM: stroke detection from the boat's fore-aft acceleration (axes set by `SPM_AXIS_WEIGHTS`, see above). Named "gyro" because the logs mislabelled its original input, see below |
| `stroke_detection.py` | Catch/exit durations and stroke shape for `S` rows (currently disabled in `main.py`) |
| `logger.py` | CSV row builders and log-file naming |
| `display.py` | LCD text formatting helpers |
| `i2c_lcd.py`, `lcd_api.py` | HD44780-over-PCF8574 LCD driver |
| `flash_logs.py` | Utility: list and delete fallback logs from Pico flash |
| `gps_baud_scan.py` | Utility: find the GPS module's baud rate |

## Deploying

Copy every `.py` file to the root of the Pico's filesystem. With
[mpremote](https://docs.micropython.org/en/latest/reference/mpremote.html):

```bash
mpremote cp *.py :
```

Or open the folder in Thonny and upload each file to the device. `main.py`
runs automatically on boot.

## Log format

One CSV per session, written to `/sd` as `rowing_logNNN.csv`. If the SD card
is unavailable the firmware falls back to Pico flash as
`/pico_fallback_logNNN.csv`.

Rows are tagged by `record_type` in the first column:

| Type | Rate | Carries |
|------|------|---------|
| `A` | 100 Hz | Accelerometer, gyroscope, stroke flag |
| `G` | 5 Hz (every GPS fix) | Position, speed, SPM, distance, satellites, HDOP |
| `S` | Per stroke | **Not written at the moment.** Stroke duration, SPM, catch/exit transient durations, stroke shape |

Every row is the full width of the header; each type fills the columns that
belong to it and leaves the rest empty. No column means two different things
depending on the row type, so `record_type` is the only thing you need to
switch on.

The firmware computes SPM only. `stroke_flag` on `A` rows marks the sample
on which the SPM detector found a catch; any further stroke analysis is done
in OpenCoxUI from the raw `A` rows. The detector finds the sharp rise in the
drive, so the flag sits ~1 s after the real catch (the deceleration dip), by
the same amount every stroke.

`S` rows are disabled (commented out in `main.py`, kept to revisit). They
came from `PicoStrokeDetector`, which only ever ran on the shifted IMU
columns described below, so they never meant anything. When they were
written, an `S` row came when a stroke completed: because a stroke's period
is only known once the *next* catch arrives, `uptime_ms` on an `S` row is the
catch that ended the stroke — the stroke covers
`uptime_ms - stroke_duration_ms` to `uptime_ms`.

### Logs recorded before the IMU FIFO fix

Until October 2026 the MPU6050 FIFO overflowed during startup, and every
`A` row after it was read two values off:

| Logged column | Actually is |
|---|---|
| `accel_x`, `accel_y` | gyro Y, gyro Z (scaled as g) |
| `accel_z` | accel X |
| `gyro_x`, `gyro_y` | accel Y, accel Z (scaled as °/s, i.e. g × 125) |
| `gyro_z` | gyro X |

To tell an old log from a new one, look at the three logged accelerometer
columns. In a correct log their magnitude is ~1 g. In a shifted log it is
~0.1 g, and `accel_z`, `gyro_x × 131/16384` and `gyro_y × 131/16384`
together make the ~1 g instead. The `S` rows of old logs were computed from
the shifted columns and carry no meaning, and their `stroke_flag` came from
that same detector, not from the SPM detector.

The SPM detector ("gyro") was always fed the logged `gyro_x` column, which
in these logs was accelerometer Y. That is the signal it was found and tuned
on. The fixed firmware feeds it the fore-aft acceleration instead (Y and Z,
see "Mounting and the SPM axis"), in the same units, which misses fewer
strokes. With the boat still, the logged `gyro_x` and `gyro_y` read a steady
−76 and +96 °/s (rowing_log003). A gyro on a still boat reads ~0, but
converted to g those values are −0.61 and +0.77 g, which with `accel_z` make
gravity.

## Future development

- **Proper mounting and enclosure.** The prototype has no enclosure yet and
  was tested strapped to the footrest with elastic bands, so the logs so far
  include some noise from the board moving on that mount. Test again with a
  rigid mount fixed to the boat.
- **GPS antenna placement.** On the footrest the antenna sits low, close to
  the water, and the rower's body passes over it on every stroke. In
  `rowing_log003` the GPS speed was 2.3× noisier while rowing than while
  sitting still. Try the antenna behind the rower or higher up once there is
  a proper mount.
- **Compute the SPM axis instead of setting it.** `SPM_AXIS_WEIGHTS` is set
  by hand for one mounting, and has to be changed whenever the mounting
  changes. The board could work it out:
  - gravity, read while the boat is still, gives the tilt;
  - the direction of travel is the horizontal direction with the strongest
    acceleration while rowing, signed so that the catch shows as a dip (or
    so that it agrees with the GPS speed changes).

  Offline, this gave 36° in the Y-Z plane for rowing_log003, close to the
  nominal 40°.
- **Pass the board's settings to the analysis software.** OpenCoxUI keeps
  its own copy of `SPM_AXIS_WEIGHTS` that must match `main.py`, and it tells
  log versions apart by inspecting the data (the gravity check for the IMU
  column fix, point spacing for the GPS rate). If the saving or transmission
  of the data is revised, the log should carry this itself: firmware
  version, `SPM_AXIS_WEIGHTS` (or the computed axis), GPS rate, IMU column
  layout. OpenCoxUI checks the CSV header strictly, so that change has to be
  made in both repos together.

## License

MIT
