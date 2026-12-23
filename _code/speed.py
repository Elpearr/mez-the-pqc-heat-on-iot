import pandas as pd
from pathlib import Path

# this file
dataDir = Path(__file__).parent.parent / "_data"

# specific data folder
runDir = dataDir / "pqca_C1_r1"

# use pandas to parse block and operation csvs
blocks = pd.read_csv(runDir / "bench_blocks.csv")
ops = pd.read_csv(runDir / "bench_ops.csv")

# columns
print(blocks.columns)
print(ops.columns)

# start of file
print(blocks.head())
print(ops.head())

opsRows = len(ops)
totalIterations = blocks["iterations"].sum()

print(opsRows)
print(totalIterations)

names = blocks[["blockId", "alg"]]
joined = ops.merge(names, on="blockId")
print(joined.head())

medians = joined.groupby("alg")[["op1Ns", "op2Ns", "op3Ns"]].median()/1000
print(medians)