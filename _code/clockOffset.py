# Measures how far the FNB58 (laptop clock) is out from the Pi clock in each run.
#
# Idea: every ~3 min pqcbench stops for a 10 s idle gap (rows with alg = IDLE in
# bench_blocks.csv, timed on the Pi clock). The current measured by the FNB58 drops at
# the start of each gap and rises at the end, so it should rise and fall at the same
# moments. So we slide the FNB58 trace backwards
# and forwards in time and find the shift where its ups and downs line up best with the
# Pi's "busy / not busy" pattern (highest correlation).
#
# offsetS = Pi time - laptop time.  To put an FNB58 sample on the Pi clock: piTime = wallTimeS + offsetS
import csv, glob, os, sys
import numpy as np

dataDir = sys.argv[1]

def loadBusyIntervals(runDir):
    starts, ends = [], []
    with open(os.path.join(runDir, "bench_blocks.csv"), newline="") as f:
        for r in csv.DictReader(f):
            if r["alg"] == "IDLE": continue   # idle gaps are NOT busy time
            s = int(r["startWallNs"]) / 1e9
            starts.append(s)
            ends.append(s + (int(r["endMonoNs"]) - int(r["startMonoNs"])) / 1e9)
    return np.array(starts), np.array(ends)

def busyAt(t, starts, ends):
    # 1 if time t falls inside any block, else 0
    i = np.searchsorted(starts, t, side="right") - 1
    inside = (i >= 0) & (t < ends[np.clip(i, 0, None)])
    return inside.astype(float)

def bestShift(tLaptop, current, starts, ends, shifts):
    scores = []
    for s in shifts:
        busy = busyAt(tLaptop + s, starts, ends)
        scores.append(np.corrcoef(busy, current)[0, 1] if busy.std() > 0 else -1)
    scores = np.array(scores)
    return shifts[scores.argmax()], scores.max()

rows = []
for runDir in sorted(glob.glob(os.path.join(dataDir, "pqc[ab]_*_r[0-9]*"))):
    if not os.path.isdir(runDir) or "TEST" in runDir: continue
    fnbFiles = glob.glob(os.path.join(runDir, "log_FNB58_*.csv"))
    if not fnbFiles: continue
    starts, ends = loadBusyIntervals(runDir)
    data = np.loadtxt(fnbFiles[0], delimiter=",", skiprows=1, usecols=(1, 2))  # currentA, wallTimeS
    # only use samples from inside the benchmark (not the run edges, where the background
    # load switches on and off and would confuse the matching). 20 s margin > max shift.
    keep = (data[:, 1] > starts[0] + 20) & (data[:, 1] < ends[-1] - 20)
    current, tLaptop = data[keep, 0], data[keep, 1]
    coarse, _ = bestShift(tLaptop, current, starts, ends, np.arange(-15, 15.001, 0.1))
    fine, corr = bestShift(tLaptop, current, starts, ends, np.arange(coarse - 0.2, coarse + 0.201, 0.01))
    # how much the current changes between busy and idle, after the shift (sanity check)
    busy = busyAt(tLaptop + fine, starts, ends).astype(bool)
    step = current[busy].mean() - current[~busy].mean()
    rows.append([os.path.basename(runDir), f"{fine:+.2f}", f"{corr:.3f}", f"{step:.3f}"])
    print(*rows[-1], flush=True)

with open(os.path.join(dataDir, "clockOffsets.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["run", "offsetS", "correlation", "busyMinusIdleA"])
    w.writerows(rows)
