"""Dev extract: per-stroke measurements behind the WebUI's stroke-shape view.

For every stroke (a pair of consecutive stroke_flag catches 1.2-5 s apart)
this writes one row with the raw anchors and the measured durations, so the
measurement can be checked by eye against the log's A rows:

  flag_ms          the firmware's catch flag (start of the window)
  catch_dip_ms     the fore-aft accel dip = real catch, inside the window
  entry_*_ms       catch transient: fore-aft accel below (dip + ENTRY_BAND_G)
  exit_*_ms        exit transient: fore-aft accel above (peak - EXIT_BAND_G)
                   around the drive peak at the window end (the flag ~ finish)
  drive_*_ms       drive = catch dip to window end
  shape_00..24     fore-aft accel at 0,4,...,100% of the whole stroke (catch
                   dip to the next stroke's catch dip = drive + recovery),
                   normalised by the stroke's peak |accel| (same curve the
                   WebUI plots)

Usage:
    py analysis/stroke_measure.py [rowing_log007.csv ...]
Writes <logname>_strokes.csv next to each log (gitignored like the logs).

The WebUI (OpenCox-WebUI js/stroke_shape.js) computes the same quantities in
the browser; keep the two in sync.
"""

import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

COLS = ["record_type", "date", "time", "uptime_ms", "accel_x", "accel_y", "accel_z",
        "gyro_x", "gyro_y", "gyro_z", "speed_mps", "spm", "gps_lat", "gps_lon",
        "distance_m", "stroke_flag", "sats", "hdop", "fix_quality", "course_deg"]

# main.py SPM_AXIS_WEIGHTS, normalised: fore-aft acceleration in g.
W = np.array([0.0, 0.766, 0.643])
W /= np.linalg.norm(W)

MIN_STROKE_MS, MAX_STROKE_MS = 1200, 5000
SMOOTH_K = 5
DIP_WINDOW = (0.35, 0.85)     # where in the flag-to-flag window the catch dip is searched
ENTRY_BAND_G = 0.15           # transient band around the dip
EXIT_BAND_G = 0.15            # transient band around the drive peak
EXIT_PEAK_WINDOW = 0.30       # drive peak searched in the last 30% of the window
SHAPE_POINTS = 25


def smooth(x, k=SMOOTH_K):
    return np.convolve(x, np.ones(k) / k, mode="same")


def measure(path):
    df = pd.read_csv(path, names=COLS, header=0)
    a = df[df.record_type == "A"].reset_index(drop=True)
    for c in ["uptime_ms", "accel_x", "accel_y", "accel_z", "stroke_flag"]:
        a[c] = pd.to_numeric(a[c], errors="coerce")
    a = a.dropna(subset=["uptime_ms"]).reset_index(drop=True)
    t = a.uptime_ms.to_numpy()
    fa = (W[0] * a.accel_x + W[1] * a.accel_y + W[2] * a.accel_z).to_numpy()
    flag = a.stroke_flag.to_numpy()

    catch_idx = np.where(flag == 1)[0]
    tc = t[catch_idx]
    sm = smooth(fa)  # globally smoothed fore-aft accel, for the whole-stroke shapes
    windows = []
    rows = []
    for k in range(len(catch_idx) - 1):
        i0, i1 = catch_idx[k], catch_idx[k + 1]
        if not (MIN_STROKE_MS <= t[i1] - t[i0] <= MAX_STROKE_MS):
            continue
        seg_t = t[i0:i1 + 1]
        if np.any(np.diff(seg_t) <= 0):
            continue
        n = len(seg_t)
        fas = smooth(fa[i0:i1 + 1])
        fas -= np.median(fas)

        dip = int(DIP_WINDOW[0] * n) + int(np.argmin(fas[int(DIP_WINDOW[0] * n):int(DIP_WINDOW[1] * n) + 1]))

        lo = dip
        while lo > 0 and fas[lo] < fas[dip] + ENTRY_BAND_G:
            lo -= 1
        hi = dip
        while hi < n - 1 and fas[hi] < fas[dip] + ENTRY_BAND_G:
            hi += 1

        pk0 = n - int(EXIT_PEAK_WINDOW * n)
        pk = pk0 + int(np.argmax(fas[pk0:]))
        lo2 = pk
        while lo2 > 0 and fas[lo2] > fas[pk] - EXIT_BAND_G:
            lo2 -= 1
        hi2 = pk
        while hi2 < n - 1 and fas[hi2] > fas[pk] - EXIT_BAND_G:
            hi2 += 1

        row = {
            "stroke_idx": len(rows),
            "flag_ms": int(seg_t[0]),
            "catch_dip_ms": int(seg_t[dip]),
            "entry_start_ms": int(seg_t[lo]),
            "entry_end_ms": int(seg_t[hi]),
            "entry_duration_ms": int(seg_t[hi] - seg_t[lo]),
            "exit_start_ms": int(seg_t[lo2]),
            "exit_end_ms": int(seg_t[hi2]),
            "exit_duration_ms": int(seg_t[hi2] - seg_t[lo2]),
            "drive_start_ms": int(seg_t[dip]),
            "drive_end_ms": int(seg_t[-1]),
            "drive_duration_ms": int(seg_t[-1] - seg_t[dip]),
        }
        windows.append((k, i0, dip))
        rows.append(row)

    # Whole-stroke shape: this stroke's catch dip to the next stroke's catch
    # dip (drive + recovery), from the globally smoothed signal, detrended
    # per stroke and normalised by the stroke's peak |accel| (the drive
    # peak — the recovery sits near zero). Strokes whose successor window was
    # dropped (gap outside the stroke limits) get no shape.
    for r in range(len(windows) - 1):
        k, i0, dip = windows[r]
        k2, j0, dip2 = windows[r + 1]
        if k2 != k + 1:
            continue
        c0, c1 = i0 + dip, j0 + dip2
        if c1 <= c0:
            continue
        seg = sm[c0:c1 + 1]
        seg = seg - np.median(seg)
        peak = np.max(np.abs(seg)) + 1e-9
        grid = np.linspace(0, len(seg) - 1, SHAPE_POINTS)
        shape = [float(np.interp(g, np.arange(len(seg)), seg) / peak) for g in grid]
        for i, v in enumerate(shape):
            rows[r]["shape_%02d" % i] = round(v, 4)
    return rows


def main():
    args = sys.argv[1:] or [f for f in sorted(os.listdir(ROOT))
                            if f.startswith("rowing_log") and f.endswith(".csv")]
    for arg in args:
        path = arg if os.path.isabs(arg) else os.path.join(ROOT, arg)
        rows = measure(path)
        out = os.path.splitext(path)[0] + "_strokes.csv"
        pd.DataFrame(rows).to_csv(out, index=False)
        ed = [r["entry_duration_ms"] for r in rows]
        xd = [r["exit_duration_ms"] for r in rows]
        dd = [r["drive_duration_ms"] for r in rows]
        print("%s -> %s  strokes=%d  entry med %d ms  exit med %d ms  drive med %d ms" % (
            os.path.basename(path), os.path.basename(out), len(rows),
            int(np.median(ed)), int(np.median(xd)), int(np.median(dd))))


if __name__ == "__main__":
    main()
