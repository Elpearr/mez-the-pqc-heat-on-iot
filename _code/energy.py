import pandas as pd
from pathlib import Path
import numpy as np

# data folder
dataDir = Path(__file__).parent.parent / "_data"
offsets = pd.read_csv(dataDir / "clockOffsets.csv").set_index("run")["offsetS"]

def getEnergySummary(runName):
    runDir = dataDir / runName
    powerFile = list(runDir.glob("log_FNB58_*.csv"))[0]

    # get block and FNB58 log tables
    blocks  = pd.read_csv(runDir / "bench_blocks.csv")
    power   = pd.read_csv(powerFile)
    clock   = pd.read_csv(list(runDir.glob("log_pqc-*.csv"))[0])

    # power in watts is given by amperes * volts
    power["powerW"] = power["voltageV"] * power["currentA"]

    # the PC recording data with the FNB58 and the Pi didn't have exact synced times
    power["piTimeS"] = power["wallTimeS"] + offsets[runName]

    # convert from nanoseconds to seconds
    blocks["startS"]    = blocks["startWallNs"] / 1e9
    blocks["durationS"] = (blocks["endMonoNs"] - blocks["startMonoNs"]) / 1e9
    blocks["endS"]      = blocks["startS"] + blocks["durationS"]

    # we cant really count on the beginning and ending second of each block to be entirely one algorithm, but we do know the middle 3 are safe
    trimS = 1
    blockPowers = []
    blockClocks = []
    for i in range(len(blocks)):
        block = blocks.iloc[i] # row num at i
        # asking each meter reading whether it was taken after this block started AND before it ended
        inBlock = (power["piTimeS"] >= block["startS"] + trimS) & (power["piTimeS"] <= block["endS"] - trimS)
        blockPowers.append(power[inBlock]["powerW"].mean())

        inClock = (clock["wallTimeS"] >= block["startS"]) & (clock["wallTimeS"] <= block["endS"])
        blockClocks.append(clock[inClock]["clockHz"].mean() / 1e6)

    blocks["powerW"]    = blockPowers
    blocks["clockMHz"]  = blockClocks

    blocks["midS"] = (blocks["startS"] + blocks["endS"]) / 2
    gaps = blocks[blocks["alg"] == "IDLE"]
    blocks["idleW"] = np.interp(blocks["midS"], gaps["midS"], gaps["powerW"])

    algRows = blocks[blocks["alg"] != "IDLE"].copy()

    # watts * seconds = joules
    algRows["algJ"] = (algRows["powerW"] - algRows["idleW"]) * algRows["durationS"]
    algRows["boardJ"] = algRows["powerW"] * algRows["durationS"]

    totals = algRows.groupby("alg")[["algJ", "boardJ", "iterations"]].sum()
    totals["algMj"] = totals["algJ"] / totals["iterations"] * 1000
    totals["boardMj"] = totals["boardJ"] / totals["iterations"] * 1000
    totals["clockMHz"] = algRows.groupby("alg")["clockMHz"].mean()

    print(runName)
    totals["run"] = runName
    return totals

runNames = [
    "pqca_C1_r1", "pqca_C1L_r1", "pqca_C2L_r1", 
    "pqca_C3L_r1",
    "pqca_LK1500_r1", "pqca_LK1500L_r1",
    "pqcb_C1_r1", "pqcb_C1_r2", "pqcb_C1L_r1", "pqcb_C1L_r2",
    "pqcb_C2L_r1", "pqcb_C2L_r2", "pqcb_C3L_r1", "pqcb_C3L_r2",
    "pqcb_LK1500_r1", "pqcb_LK1500L_r1",
]

results = []
for runName in runNames:
    results.append(getEnergySummary(runName))

allEnergy = pd.concat(results)
print(allEnergy)
print(f"Num rows: {len(allEnergy)}")
allEnergy.to_csv(dataDir / "energySummary.csv")