import pandas as pd
from pathlib import Path

# this file
dataDir = Path(__file__).parent.parent / "_data"

def getSpeedSummary(runName):
    # get directory
    runDir = dataDir / runName

    # get block and operations tables
    blocks = pd.read_csv(runDir / "bench_blocks.csv")
    ops = pd.read_csv(runDir / "bench_ops.csv")

    # print run name and whether no. operations and total iterations match
    print(runName)
    opsRows = len(ops)
    totalIterations = blocks["iterations"].sum()

    print(f"Do row counts match?\t {opsRows == totalIterations}")

    # merge block and operation tables
    names = blocks[["blockId", "alg"]]
    joined = ops.merge(names, on="blockId") # they both share blockId

    # get medians, then divide by 1000 to get microseconds
    medians = joined.groupby("alg")[["op1Ns", "op2Ns", "op3Ns"]].median()/1000
    # rename columns to show the nanosecond to microsecond change
    medians.columns = ["op1Us", "op2Us", "op3Us"]

    # get means as well, as median isn't great for showing slowdown
    means = joined.groupby("alg")[["op1Ns", "op2Ns", "op3Ns"]].mean()/1000
    means.columns = ["op1MeanUs", "op2MeanUs", "op3MeanUs"]
    medians = medians.join(means)

    # add a column for the run name
    medians["run"] = runName

    return medians

runNames = [
    "pqca_C1_r1", "pqca_C1L_r1", "pqca_C2L_r1", "pqca_C3L_r1",
    "pqca_LK1500_r1", "pqca_LK1500L_r1",
    "pqcb_C1_r1", "pqcb_C1_r2", "pqcb_C1L_r1", "pqcb_C1L_r2",
    "pqcb_C2L_r1", "pqcb_C2L_r2", "pqcb_C3L_r1", "pqcb_C3L_r2",
    "pqcb_LK1500_r1", "pqcb_LK1500L_r1",
]

results = []
for runName in runNames:
    results.append(getSpeedSummary(runName))

allMedians = pd.concat(results)
print(allMedians)
print(f"Num medians: {len(allMedians)}")
allMedians.to_csv(dataDir / "speedSummary.csv")