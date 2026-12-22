"""Gyro stroke-phase analysis on the water-test logs.

Answers, per log: where in the stroke the gyro marks the catch / finish /
exit, how clean those markers are versus the accelerometer-based SPM
detector (stroke_flag), and what the gyro adds (gyro stroke rate,
rowing/not-rowing gate, per-phase pace).

Usage:
    py analysis/gyro_stroke_phase.py rowing_log007.csv [rowing_log006.csv ...]

Paths are relative to this file's parent's parent (the firmware dir), or
absolute. The logs are gitignored local files pulled off the device.

Method: strokes are the flag-to-flag windows of the firmware's accel SPM
detector (stroke_flag on A rows), restricted to continuous rowing (1.2-5 s
between catches). Phase 0% is the flag, which the detector docstring places
at the drive's acceleration rise, ~1 s after the real catch at ~20 SPM.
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

# main.py SPM_AXIS_WEIGHTS, normalised: the boat's fore-aft acceleration in g.
W = np.array([0.0, 0.766, 0.643])
W /= np.linalg.norm(W)

MIN_STROKE_MS, MAX_STROKE_MS = 1200, 5000  # rowing bout = flag gap inside these


def smooth(x, k=5):
    return np.convolve(x, np.ones(k) / k, mode="same")


def load(path):
    df = pd.read_csv(path, names=COLS, header=0)
    a = df[df.record_type == "A"].reset_index(drop=True)
    for c in ["uptime_ms", "accel_x", "accel_y", "accel_z",
              "gyro_x", "gyro_y", "gyro_z", "stroke_flag"]:
        a[c] = pd.to_numeric(a[c], errors="coerce")
    a = a.dropna(subset=["uptime_ms"]).reset_index(drop=True)
    t = a.uptime_ms.to_numpy()
    fa = (W[0] * a.accel_x + W[1] * a.accel_y + W[2] * a.accel_z).to_numpy()
    gyro = {ax: a["gyro_" + ax].to_numpy() for ax in "xyz"}
    flag = a.stroke_flag.to_numpy()
    g = df[df.record_type == "G"]
    gt = pd.to_numeric(g.uptime_ms, errors="coerce").to_numpy()
    gs = pd.to_numeric(g.speed_mps, errors="coerce").to_numpy()
    order = np.argsort(gt)
    gts, gss = gt[order], gs[order]
    # GPS speed interpolated onto the A-row timeline (nearest fix within 300 ms)
    gspeed = np.full(len(t), np.nan)
    if len(gts):
        idx = np.clip(np.searchsorted(gts, t), 1, len(gts) - 1)
        gspeed = np.where(np.abs(t - gts[idx]) < np.abs(t - gts[idx - 1]),
                          gss[idx], gss[idx - 1])
        gspeed[(t < gts[0] - 300) | (t > gts[-1] + 300)] = np.nan
    return t, fa, gyro, flag, gspeed


def bouts_of(catch_idx, tc):
    """Groups of >=3 consecutive catches with 1.2-5 s gaps: continuous rowing."""
    bouts, cur = [], [0]
    for k in range(1, len(catch_idx)):
        if MIN_STROKE_MS <= tc[k] - tc[k - 1] <= MAX_STROKE_MS:
            cur.append(k)
        else:
            if len(cur) >= 3:
                bouts.append(cur)
            cur = [k]
    if len(cur) >= 3:
        bouts.append(cur)
    return bouts


def stroke_windows(t, flag):
    catch_idx = np.where(flag == 1)[0]
    return [(catch_idx[b[j]], catch_idx[b[j + 1]])
            for b in bouts_of(catch_idx, t[catch_idx])
            for j in range(len(b) - 1)
            if MIN_STROKE_MS <= t[catch_idx[b[j + 1]]] - t[catch_idx[b[j]]] <= MAX_STROKE_MS
            and np.all(np.diff(t[catch_idx[b[j]]:catch_idx[b[j + 1]] + 1]) > 0)]


def argmax_in(seg, p0, p1):
    n = len(seg)
    i0, i1 = int(p0 * n), max(int(p1 * n), int(p0 * n) + 1)
    return i0 + int(np.argmax(seg[i0:i1]))


def argmin_in(seg, p0, p1):
    n = len(seg)
    i0, i1 = int(p0 * n), max(int(p1 * n), int(p0 * n) + 1)
    return i0 + int(np.argmin(seg[i0:i1]))


EVENTS = [  # (name, signal, kind, phase window) -- kind: max/min search
    ("fa_dip",    "fa", "min", (0.35, 0.85)),  # real catch deceleration
    ("fa_rise",   "fa", "max", (0.80, 1.30)),  # drive rise the flag marks
    ("gz_A",      "gz", "max", (0.00, 0.25)),  # sharp spike just after the flag
    ("gz_trough", "gz", "min", (0.15, 0.45)),
    ("gz_B",      "gz", "max", (0.45, 0.72)),  # hump at the catch
    ("gz_tB",     "gz", "min", (0.72, 0.98)),  # strongest gyro feature, late drive
    ("gy_A",      "gy", "max", (0.00, 0.25)),
    ("gy_tB",     "gy", "min", (0.72, 0.98)),
    ("gx_A",      "gx", "max", (0.00, 0.25)),
    ("gx_tB",     "gx", "min", (0.72, 0.98)),
]


def analyze(path):
    t, fa, gyro, flag, gspeed = load(path)
    sig = {"fa": fa, "gx": gyro["x"], "gy": gyro["y"], "gz": gyro["z"]}
    wins = stroke_windows(t, flag)

    ev_phase = {k: [] for k, _, _, _ in EVENTS}
    ev_amp = {k: [] for k, _, _, _ in EVENTS}
    gyro_mark_t = []   # gz_A time per stroke: the gyro's own stroke marker
    flag_ints, gyro_ints = [], []
    drive_sp, rec_sp = [], []

    for i0, i1 in wins:
        seg_t = t[i0:i1 + 1]
        n = len(seg_t)
        ph = (seg_t - seg_t[0]) / (seg_t[-1] - seg_t[0])
        cached = {}
        for name, sk, kind, (p0, p1) in EVENTS:
            if sk not in cached:
                s = smooth(sig[sk][i0:i1 + 1])
                cached[sk] = s - np.median(s)
            s = cached[sk]
            i = argmax_in(s, p0, p1) if kind == "max" else argmin_in(s, p0, p1)
            ev_phase[name].append(ph[i])
            ev_amp[name].append(s[i])
        gyro_mark_t.append(seg_t[argmax_in(cached["gz"], 0.0, 0.25)])
        flag_ints.append(seg_t[-1] - seg_t[0])
        # drive = catch (fa dip) to flag (~finish); recovery = flag to catch
        fas = cached["fa"]
        dip = argmin_in(fas, 0.35, 0.85)
        sv = gspeed[i0:i1 + 1]
        if not np.isnan(sv).all():
            drive_sp.append(np.nanmean(sv[dip:]))
            rec_sp.append(np.nanmean(sv[:dip]))

    gyro_ints = np.diff(gyro_mark_t)
    print("=" * 96)
    print("%s  A rows=%d  flags=%d  bout strokes=%d" % (
        os.path.basename(path), len(t), len(flag[flag == 1]), len(wins)))
    print("-- per-stroke events, phase % of flag-to-flag (flag = drive rise, ~1 s after catch) --")
    for name, _, _, _ in EVENTS:
        v = np.array(ev_phase[name]); am = np.array(ev_amp[name])
        snr = abs(am.mean()) / (am.std() + 1e-9)
        print("  %-9s phase=%5.1f%% +- %4.1f   amp=%7.2f +- %5.2f  SNR=%4.2f" % (
            name, 100 * v.mean(), 100 * v.std(), am.mean(), am.std(), snr))

    # gyro-only marker vs accel flag, and independent gyro peak count
    offs = [g - f for g, f in zip(gyro_mark_t, [t[i0] for i0, _ in wins])]
    offs = np.array(offs)
    gi = gyro_ints[(gyro_ints >= MIN_STROKE_MS) & (gyro_ints <= MAX_STROKE_MS)]
    fi = np.array(flag_ints)
    print("-- markers: gz_A offset vs flag: mean %.0f ms, std %.0f ms, |off|>300 ms: %.0f%%" % (
        offs.mean(), offs.std(), 100 * np.mean(np.abs(offs) > 300)))
    if len(gi):
        print("   stroke interval: gyro med %.0f ms (cv %.1f%%) -> %.1f SPM | flag med %.0f ms (cv %.1f%%) -> %.1f SPM" % (
            np.median(gi), 100 * gi.std() / np.median(gi), 60000 / np.median(gi),
            np.median(fi), 100 * fi.std() / np.median(fi), 60000 / np.median(fi)))

    # independent gyro-only detection (peaks of detrended gyro_z, no flag windows)
    z = smooth(gyro["z"]) - smooth(gyro["z"], 201)
    peaks = []
    for i in range(1, len(z) - 1):
        if z[i] > z[i - 1] and z[i] >= z[i + 1] and z[i] > 2.5:
            lo, hi = max(0, i - 60), min(len(z), i + 60)
            if z[i] == z[lo:hi].max() and (not peaks or t[i] - t[peaks[-1]] >= MIN_STROKE_MS):
                peaks.append(i)
    pk_t = t[peaks]
    flag_t = t[flag == 1]
    matched = sum(1 for p in pk_t if np.min(np.abs(flag_t - p)) <= 600)
    print("   gyro-only peak detection (no flag windows): %d peaks vs %d flags, %d matched <=600 ms" % (
        len(pk_t), len(flag_t), matched))

    # rowing gate: 1 s RMS of high-passed gyro magnitude vs the GPS 1 m/s gate
    hp = np.sqrt(sum((gyro[ax] - smooth(gyro[ax], 101)) ** 2 for ax in "xyz"))
    hprms = np.sqrt(np.convolve(hp ** 2, np.ones(100) / 100, mode="same"))
    valid = ~np.isnan(gspeed)
    rowing = valid & (gspeed >= 1.0)
    still = valid & ~rowing
    thr = 2.0
    gate = hprms > thr
    print("-- gate: hprms > %.1f dps vs GPS >= 1 m/s: agree %.1f%% of valid time;" % (
        thr, 100 * (gate == (gspeed >= 1.0))[valid].mean()))
    print("   rowing&gyro-quiet %.1f%% of rowing; still&gyro-active %.1f%% of still;" % (
        100 * (rowing & ~gate).sum() / max(1, rowing.sum()),
        100 * (still & gate).sum() / max(1, still.sum())))
    print("   hprms median: rowing %.2f dps, still %.2f dps" % (
        np.median(hprms[rowing]), np.median(hprms[still])))

    if drive_sp:
        print("-- per-phase pace: drive %.2f m/s (%.1f s/500m), recovery %.2f m/s (%.1f s/500m), n=%d" % (
            np.mean(drive_sp), 500 / np.mean(drive_sp),
            np.mean(rec_sp), 500 / np.mean(rec_sp), len(drive_sp)))


def main():
    args = sys.argv[1:] or [f for f in sorted(os.listdir(ROOT))
                            if f.startswith("rowing_log") and f.endswith(".csv")]
    for arg in args:
        path = arg if os.path.isabs(arg) else os.path.join(ROOT, arg)
        analyze(path)


if __name__ == "__main__":
    main()
