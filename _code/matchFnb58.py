# Lines up each benchmark run folder with the FNB58 power log that covers it.
# Run window = first Pi logger sample -> end of last pqcbench block (Pi wall clock).
# FNB58 window = first -> last sample (laptop wall clock). Both are Unix time.
import csv, glob, os, sys
from datetime import datetime, timezone
dataDir = sys.argv[1]
def fmt(t): return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
def firstLast(path, col):
    with open(path, newline="") as f:
        r = csv.reader(f); hdr = next(r); i = hdr.index(col)
        first = next(r)[i]
    with open(path, "rb") as f:
        f.seek(0, 2); size = f.tell(); f.seek(max(0, size - 4096))
        last = f.read().decode().strip().splitlines()[-1].split(",")[i]
    return float(first), float(last)
fnb = []
for p in sorted(glob.glob(os.path.join(dataDir, "_FNB58", "*.csv")) + glob.glob(os.path.join(dataDir, "pqc*", "log_FNB58_*.csv"))):
    try: s, e = firstLast(p, "wallTimeS"); fnb.append((p, s, e))
    except Exception: pass
rows = []
for d in sorted(glob.glob(os.path.join(dataDir, "pqc[ab]_*_r*"))):
    if not os.path.isdir(d): continue
    run = os.path.basename(d)
    piLogs = glob.glob(os.path.join(d, "log_pqc-*.csv"))
    blocks = os.path.join(d, "bench_blocks.csv")
    if not piLogs or not os.path.exists(blocks): rows.append([run, "", "", "", "", "no bench data"]); continue
    runStart, _ = firstLast(piLogs[0], "wallTimeS")
    with open(blocks, newline="") as f:
        b = list(csv.DictReader(f))
    if not b: rows.append([run, "", "", "", "", "empty bench_blocks"]); continue
    benchStart = int(b[0]["startWallNs"]) / 1e9
    last = b[-1]
    runEnd = int(last["startWallNs"]) / 1e9 + (int(last["endMonoNs"]) - int(last["startMonoNs"])) / 1e9
    hits = [(p, s, e) for p, s, e in fnb if s < runEnd and e > runStart]
    if not hits: rows.append([run, fmt(runStart), fmt(runEnd), "", "", "NO FNB58 FILE"]); continue
    p, s, e = max(hits, key=lambda h: min(h[2], runEnd) - max(h[1], runStart))
    notes = []
    if s > runStart: notes.append(f"logger started {s - runStart:.0f} s after run start ({'before' if s < benchStart else 'AFTER'} pqcbench started)")
    if e < runEnd: notes.append(f"logger stopped {runEnd - e:.0f} s BEFORE run end")
    if len(hits) > 1: notes.append(f"{len(hits)} files overlap")
    rows.append([run, fmt(runStart), fmt(runEnd), os.path.basename(p), f"{fmt(s)} -> {fmt(e)}", "; ".join(notes) or "covers whole run"])
w = csv.writer(sys.stdout)
w.writerow(["run", "runStartUTC", "runEndUTC", "fnb58File", "fnb58RangeUTC", "notes"])
w.writerows(rows)
