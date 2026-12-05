# runScript.py
# Done by me (Callum):
#   - Structure
#   - Argument handling (original 4 positionals)
#   - Checks
#   - logger/pqcbench calls
# Done by Claude:
#   - Set-and-verify
#   - clock + cool-down waits
#   - idle marker
#   - pre-flight check for leftover processes
#   - SIGTERM handling
#   - --load / --lockMHz flag parsing, background load start/stop,
#     frequency lock + restore, idle-gap arguments, meta.txt (5 Dec 2026)
#
# usage: python3 runScript.py <board> <condition> <repeatNum> <durationS> [--load] [--lockMHz N]
#   e.g. python3 runScript.py pqcb C3L 1 2400 --load
#        python3 runScript.py pqcb LK1500L 1 2400 --load --lockMHz 1500

# imports
import subprocess
import sys
import signal
import os
import time

# if SIGTERM signal (e.g. pkill) -> raise KeyboardInterrupt so the finally block
# still runs and the logger gets stopped (same idea as in loggingv2.py)
def handleStop(signum, frame):
    raise KeyboardInterrupt

signal.signal(signal.SIGTERM, handleStop)

# fixed settings, recorded in meta.txt for every run
algNames = ["ML-KEM-768", "ML-DSA-65", "SLH_DSA_PURE_SHAKE_128F"]
blockS = "5"
gapS = "10"        # idle gap length (s) - pqcbench's own power = blocks minus gaps
gapEvery = "12"    # one gap every 12 cycles (~3 min with 5 s blocks)

# input: pull the optional flags out first, then whatever's left must be the 4 positionals
args = sys.argv[1:]

load = "--load" in args
if load:
    args.remove("--load")

lockMHz = None
if "--lockMHz" in args:
    i = args.index("--lockMHz")
    if i + 1 >= len(args):
        sys.exit("--lockMHz needs a value, e.g. --lockMHz 1500")
    lockMHz = int(args[i + 1])
    del args[i:i + 2]          # remove the flag and its value

if len(args) != 4:
    sys.exit("usage: python3 runScript.py <board> <condition> <repeatNum> <durationS> [--load] [--lockMHz N]")

board, condition, repeatNum, duration = args
seed = repeatNum

# identifies runs
runId = f"{board}_{condition}_r{repeatNum}"

def othersRunning(name):
    result = subprocess.run(["pgrep", "-f", name], capture_output=True, text=True)
    pids = [int(p) for p in result.stdout.split()]
    return [p for p in pids if p != os.getpid() and p != os.getppid()]

for name in ["pqcbench", "runScript.py", "loggingv2.py", "stress-ng"]:
    if othersRunning(name):
        sys.exit(f"{name} is already running - stop it first with: pkill -f {name}")

print(f"{time.strftime('%H:%M:%S')} starting {runId} (load={load}, lockMHz={lockMHz})", flush=True)

def setValue(path, value):
    subprocess.run(["sudo", "-n", "tee", path], input=value + "\n", text=True, stdout=subprocess.DEVNULL)
    with open(path) as f:
        return f.read().strip()

# checking if time is synchronised
waited = 0
while True:
    isClockSynced = subprocess.run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"], capture_output=True, text=True).stdout.strip()
    if isClockSynced == "yes":
        break
    if waited >= 120:
        sys.exit("Clock still isn't synced after 2 min - check the Pi is on the hotspot")
    time.sleep(5)
    waited += 5

# checking whether the throttle state was reset
getThrottled = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True).stdout.strip()
if getThrottled != "throttled=0x0":
    sys.exit("Reboot")

# setting the governor to performance
govPath = "/sys/devices/system/cpu/cpufreq/policy0/scaling_governor"
if setValue(govPath, "performance") != "performance":
    sys.exit("Couldn't set the governor to performance - check the sudoers rule")

# frequency policy: all 4 cores share policy0; values are in kHz
policyDir = "/sys/devices/system/cpu/cpufreq/policy0"
maxFreqPath = f"{policyDir}/scaling_max_freq"
minFreqPath = f"{policyDir}/scaling_min_freq"

# read the originals so they can be put back afterwards (.strip() removes the
# newline, otherwise the restore check would never match)
with open(maxFreqPath) as f:
    maxFreq = f.read().strip()
with open(minFreqPath) as f:
    minFreq = f.read().strip()

def setFrequencyPolicy(path, value):
    if setValue(path, value) != value:
        sys.exit(f"Couldn't set {path} to {value} - check sudoer rule")

# check the lock value is one the kernel allows, before anything starts
if lockMHz is not None:
    availPath = f"{policyDir}/scaling_available_frequencies"
    if os.path.exists(availPath):
        with open(availPath) as f:
            allowed = f.read().split()
        if str(lockMHz * 1000) not in allowed:
            sys.exit(f"{lockMHz} MHz isn't allowed - options (kHz): {' '.join(allowed)}")

for probeId in ["28-000000dae6eb", "28-000000d1e62b"]:
    resPath = f"/sys/bus/w1/devices/{probeId}/resolution"
    if setValue(resPath, "10") != "10":
        sys.exit(f"Couldn't set {probeId} to 10-bit - check the sudoers rule")

# background load command (defined even without --load, so meta.txt can record it)
loadCmd = ["taskset", "-c", "0-2", "stress-ng", "--cpu", "3",
           "--cpu-method", "int64", "--timeout", f"{int(duration) + 300}s"]

benchCmd = ["taskset", "-c", "3", "./pqcbench", "", duration, blockS, seed] + algNames + [gapS, gapEvery]

# directory for where the logger should save its output
runDir = os.path.expanduser(f"~/yste/logs/{runId}")
os.makedirs(runDir)
benchCmd[3] = f"{runDir}/bench"

# meta.txt: everything needed to know later exactly how this run was set up
stressVersion = subprocess.run(["stress-ng", "--version"], capture_output=True, text=True).stdout.strip()
kernel = subprocess.run(["uname", "-r"], capture_output=True, text=True).stdout.strip()
with open(f"{runDir}/meta.txt", "w") as meta:
    meta.write(f"runId: {runId}\n")
    meta.write(f"startLocal: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    meta.write(f"board: {board}\ncondition: {condition}\nrepeat: {repeatNum}\nseed: {seed}\n")
    meta.write(f"durationS: {duration}\nblockS: {blockS}\ngapS: {gapS}\ngapEvery: {gapEvery}\n")
    meta.write(f"algs: {' '.join(algNames)}\n")
    meta.write(f"load: {load}\nloadCmd: {' '.join(loadCmd) if load else 'none'}\n")
    meta.write(f"lockMHz: {lockMHz if lockMHz is not None else 'none'}\n")
    meta.write(f"originalMinMaxKHz: {minFreq} {maxFreq}\n")
    meta.write(f"benchCmd: {' '.join(benchCmd)}\n")
    meta.write(f"stressNg: {stressVersion}\nkernel: {kernel}\n")

# start the logger process
loggerProc = subprocess.Popen(["taskset", "-c", "0", "python3", "loggingv2.py", runDir], stdout=subprocess.DEVNULL)

time.sleep(3)
if loggerProc.poll() is not None:
    sys.exit("Logger stopped - check its output")

loadProc = None
try:
    # lock the clock (controls only). Inside the try, so the finally always undoes it.
    # Going down: max first, then min (the kernel won't let min go above max).
    if lockMHz is not None:
        setFrequencyPolicy(maxFreqPath, str(lockMHz * 1000))
        setFrequencyPolicy(minFreqPath, str(lockMHz * 1000))
        print(f"{time.strftime('%H:%M:%S')} clock locked at {lockMHz} MHz", flush=True)

    print(f"{time.strftime('%H:%M:%S')} cooling down to under 45 C", flush=True)
    waited = 0
    while True:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            chipC = int(f.read().strip()) / 1000
        if chipC < 45:
            break
        if waited >= 1200:
            print(f"warning: still {chipC} C after 20 min, starting anyway", flush=True)
            break
        time.sleep(10)
        waited += 10

    print(f"{time.strftime('%H:%M:%S')} idle marker (60 s)", flush=True)
    time.sleep(60)

    # start background load on cores 0-2
    if load:
        loadProc = subprocess.Popen(loadCmd, stdout=subprocess.DEVNULL)
        time.sleep(2)
        if loadProc.poll() is not None:     # not None = it has already exited
            sys.exit("stress-ng stopped straight away - check loadCmd")
        print(f"{time.strftime('%H:%M:%S')} background load running on cores 0-2", flush=True)

    print(f"{time.strftime('%H:%M:%S')} pqcbench running for {duration} s", flush=True)
    with open(f"{runDir}/bench_stdout.txt", "w") as benchOut:
        pqcbench = subprocess.run(benchCmd, stdout=benchOut)
    print(f"{time.strftime('%H:%M:%S')} pqcbench finished, exit code {pqcbench.returncode}", flush=True)
finally:
    # 1. stop the heat source first
    if loadProc is not None:
        loadProc.terminate()
        try:
            loadProc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            loadProc.kill()
        # stress-ng runs its 3 workers as child processes; a hard kill of the
        # parent can leave them orphaned and still heating, so sweep them up
        subprocess.run(["pkill", "-f", "stress-ng"])

    # 2. stop the logger
    loggerProc.send_signal(signal.SIGTERM)
    try:
        loggerProc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        loggerProc.kill()

    # undo the lock - warn, don't exit, so nothing above gets skipped. (thank you claude)
    # Going up: max first, then min.
    if lockMHz is not None:
        for path, value in [(maxFreqPath, maxFreq), (minFreqPath, minFreq)]:
            if setValue(path, value) != value:
                print(f"warning: couldn't restore {path} - reboot before the next run", flush=True)

    print(f"{time.strftime('%H:%M:%S')} done - logs in {runDir}", flush=True)