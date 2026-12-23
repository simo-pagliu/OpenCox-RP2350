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
The firmware's own SpmDetector (spm_detection.py) is replayed on each gyro
axis for a like-for-like cleanliness comparison with the accel detector.
"""

import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)  # the firmware's spm_detection.py, pure Python
from spm_detection import SpmDetector  # noqa: E402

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
    gsat = pd.to_numeric(g.sats, errors="coerce").to_numpy()
    ghdop = pd.to_numeric(g.hdop, errors="coerce").to_numpy()
    order = np.argsort(gt)
    gts, gss, gsats, ghdops = gt[order], gs[order], gsat[order], ghdop[order]
    # GPS fields on the A-row timeline (nearest fix within 300 ms)
    gspeed = np.full(len(t), np.nan)
    gsat_t = np.full(len(t), np.nan)
    ghdop_t = np.full(len(t), np.nan)
    if len(gts):
        idx = np.clip(np.searchsorted(gts, t), 1, len(gts) - 1)
        near = np.where(np.abs(t - gts[idx]) < np.abs(t - gts[idx - 1]), idx, idx - 1)
        gspeed, gsat_t, ghdop_t = gss[near], gsats[near], ghdops[near]
        gspeed[(t < gts[0] - 300) | (t > gts[-1] + 300)] = np.nan
    return t, fa, gyro, flag, gspeed, gsat_t, ghdop_t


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


# (name, signal, kind, phase window) -- kind: max/min search in the window
EVENTS = [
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


def gyro_detector_replay(t, gyro, flag_t):
    """The firmware's own SpmDetector replayed on each gyro axis:
    like-for-like with the accel detector that produced stroke_flag."""
    out = {}
    for ax in "xyz":
        det = SpmDetector(min_spm=14, max_spm=50)
        catch_t = np.array([t[i] for i in range(len(t)) if det.update(gyro[ax][i], int(t[i]))])
        offs = []
        for p in catch_t:
            d = np.abs(flag_t - p)
            j = int(np.argmin(d))
            if d[j] <= 700:
                offs.append(p - flag_t[j])
        offs = np.array(offs)
        ints = np.diff(catch_t)
        ints = ints[(ints >= MIN_STROKE_MS) & (ints <= MAX_STROKE_MS)]
        out[ax] = (len(catch_t), len(offs), offs, 60000 / np.median(ints) if len(ints) else 0.0)
    return out


def analyze(path):
    t, fa, gyro, flag, gspeed, gsat_t, ghdop_t = load(path)
    sig = {"fa": fa, "gx": gyro["x"], "gy": gyro["y"], "gz": gyro["z"]}
    wins = stroke_windows(t, flag)
    flag_t = t[flag == 1]

    ev_phase = {k: [] for k, _, _, _ in EVENTS}
    ev_amp = {k: [] for k, _, _, _ in EVENTS}
    ev_rel = {k: [] for k in ("gz_A", "gz_trough", "gz_B", "gz_tB", "flag")}
    gyro_mark_t, flag_ints = [], []
    drive_sp, rec_sp, drive_frac = [], [], []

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
        # per-stroke catch anchor: the accel dip; events in ms relative to it
        fas = cached["fa"]
        dip = argmin_in(fas, 0.35, 0.85)
        tcatch = seg_t[dip]
        gzs = cached["gz"]
        for name, kind, (p0, p1) in (("gz_A", "max", (0.0, 0.25)), ("gz_trough", "min", (0.15, 0.45)),
                                     ("gz_B", "max", (0.45, 0.72)), ("gz_tB", "min", (0.72, 0.98))):
            i = argmax_in(gzs, p0, p1) if kind == "max" else argmin_in(gzs, p0, p1)
            ev_rel[name].append(seg_t[i] - tcatch)
        ev_rel["flag"].append(seg_t[0] - tcatch)
        gyro_mark_t.append(seg_t[argmax_in(gzs, 0.0, 0.25)])
        flag_ints.append(seg_t[-1] - seg_t[0])
        drive_frac.append(1.0 - dip / n)  # drive = catch..flag(~finish)
        sv = gspeed[i0:i1 + 1]
        if not np.isnan(sv).all():
            drive_sp.append(np.nanmean(sv[dip:]))
            rec_sp.append(np.nanmean(sv[:dip]))

    gyro_ints = np.diff(gyro_mark_t)
    gi = gyro_ints[(gyro_ints >= MIN_STROKE_MS) & (gyro_ints <= MAX_STROKE_MS)]
    fi = np.array(flag_ints)

    print("=" * 96)
    print("%s  A rows=%d  flags=%d  bout strokes=%d" % (
        os.path.basename(path), len(t), len(flag_t), len(wins)))

    print("-- per-stroke events, phase %% of flag-to-flag (flag = drive rise, ~1 s after catch) --")
    for name, _, _, _ in EVENTS:
        v = np.array(ev_phase[name]); am = np.array(ev_amp[name])
        snr = abs(am.mean()) / (am.std() + 1e-9)
        print("  %-9s phase=%5.1f%% +- %4.1f   amp=%7.2f +- %5.2f  SNR=%4.2f" % (
            name, 100 * v.mean(), 100 * v.std(), am.mean(), am.std(), snr))

    print("-- events in ms relative to the per-stroke accel catch dip (negative = before the catch) --")
    for k, v in ev_rel.items():
        v = np.array(v)
        print("  %-9s mean %6.0f ms  std %5.0f  n=%d" % (k, v.mean(), v.std(), len(v)))
    print("  drive fraction of stroke: %.2f +- %.2f" % (np.mean(drive_frac), np.std(drive_frac)))

    print("-- SpmDetector (firmware's own, min_spm=14 max_spm=50) replayed on each gyro axis --")
    for ax, (nc, nm, offs, spm) in gyro_detector_replay(t, gyro, flag_t).items():
        print("  gyro_%s: %d catches vs %d flags, %d matched <=700 ms (%.0f%%), off mean %.0f ms std %.0f, SPM med %.1f" % (
            ax, nc, len(flag_t), nm, 100 * nm / max(1, len(flag_t)),
            offs.mean() if len(offs) else 0, offs.std() if len(offs) else 0, spm))
    print("-- gyro_z peak-A marker within flag windows vs the flag --")
    offs = np.array([g - t[i0] for g, (i0, _) in zip(gyro_mark_t, wins)])
    print("   offset mean %.0f ms std %.0f, |off|>300 ms: %.0f%%; interval med %.0f ms (cv %.1f%%) -> %.1f SPM | flag med %.0f ms (cv %.1f%%) -> %.1f SPM" % (
        offs.mean(), offs.std(), 100 * np.mean(np.abs(offs) > 300),
        np.median(gi), 100 * gi.std() / np.median(gi), 60000 / np.median(gi),
        np.median(fi), 100 * fi.std() / np.median(fi), 60000 / np.median(fi)))

    # rowing gate: 1 s RMS of high-passed gyro magnitude vs the GPS 1 m/s gate
    hp = np.sqrt(sum((gyro[ax] - smooth(gyro[ax], 101)) ** 2 for ax in "xyz"))
    hprms = np.sqrt(np.convolve(hp ** 2, np.ones(100) / 100, mode="same"))
    valid = ~np.isnan(gspeed)
    rowing = gspeed >= 1.0
    print("-- rowing gate: 1 s RMS of high-passed gyro magnitude vs GPS >= 1 m/s --")
    for thr in (1.5, 2.0, 2.5, 3.0):
        gate = hprms > thr
        print("  thr %.1f dps: agree %5.1f%%  still&gyro-active %5.1f%% of still  rowing&gyro-quiet %5.1f%% of rowing" % (
            thr, 100 * (gate == rowing)[valid].mean(),
            100 * (valid & ~rowing & gate).sum() / max(1, (valid & ~rowing).sum()),
            100 * (valid & rowing & ~gate).sum() / max(1, (valid & rowing).sum())))
    gate = hprms > 2.0
    dis = valid & ~rowing & gate
    quiet = valid & ~rowing & ~gate
    print("  still&gyro-active vs still&gyro-quiet: hdop med %.2f vs %.2f, sats med %.0f vs %.0f (not a GPS-quality artifact)" % (
        np.nanmedian(ghdop_t[dis]), np.nanmedian(ghdop_t[quiet]),
        np.nanmedian(gsat_t[dis]), np.nanmedian(gsat_t[quiet])))
    print("  hprms median: rowing %.2f dps, still %.2f dps" % (
        np.median(hprms[valid & rowing]), np.median(hprms[valid & ~rowing])))

    if drive_sp:
        print("-- per-phase pace (split at the accel catch dip): drive %.2f m/s (%.1f s/500m), recovery %.2f m/s (%.1f s/500m), n=%d" % (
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
