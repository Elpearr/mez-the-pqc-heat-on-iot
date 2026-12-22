# Second check on clockOffsets.csv: fits the offset to each idle gap on its own
# (shift where current is lowest inside the gap and highest around it), then
# reports how well the 12 per-gap answers agree with each other and with the whole-run fit.
import numpy as np, csv, glob, os, sys
offs={r["run"]:float(r["offsetS"]) for r in csv.DictReader(open("_data/clockOffsets.csv"))}
for run in sorted(offs):
    d=f"_data/{run}/"
    gaps=[(int(r["startWallNs"])/1e9, int(r["startWallNs"])/1e9+(int(r["endMonoNs"])-int(r["startMonoNs"]))/1e9) for r in csv.DictReader(open(d+"bench_blocks.csv")) if r["alg"]=="IDLE"]
    x=np.loadtxt(glob.glob(d+"log_FNB58_*.csv")[0],delimiter=",",skiprows=1,usecols=(1,2))
    est=[]
    for g0,g1 in gaps:
        w=(x[:,1]>g0-25)&(x[:,1]<g1+25); c,t=x[w,0],x[w,1]
        best=None
        for s in np.arange(-15,15.001,0.05):
            idle=((t+s)>=g0)&((t+s)<g1)
            if idle.sum()<100 or (~idle).sum()<100: continue
            # idle should be LOW: score = busy mean - idle mean
            sc=c[~idle].mean()-c[idle].mean()
            if best is None or sc>best[1]: best=(s,sc)
        est.append(best[0])
    est=np.array(est)
    print(f"{run:16s} whole-run {offs[run]:+.2f} | per-gap median {np.median(est):+.2f}, spread (IQR) {np.subtract(*np.percentile(est,[75,25])):.2f}, gaps within 0.3 s of median: {(abs(est-np.median(est))<0.3).sum()}/12")
