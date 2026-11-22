# runscript.py
# Done by me (Callum):
#   - Structure
#   - Argument handling
#   - Checks
#   - logger/pqcbench calls
# Done by Claude:
#   - Set-and-verify
#   - clock + cool-down waits
#   -  idle marker

# imports
import subprocess
import sys
import signal
import os
import time

# input
if len(sys.argv) != 5:
    sys.exit("usage: python3 runScript.py <board> <condition> <repeatNum> <durationS>")

# using arguments from command line
board = sys.argv[1]
condition = sys.argv[2]
repeatNum = sys.argv[3]
duration = sys.argv[4]
seed = repeatNum

# identifies runs
runId = f"{board}_{condition}_r{repeatNum}"

def othersRunning(name):
    result = subprocess.run(["pgrep", "-f", name], capture_output=True, text=True)
    pids = [int(p) for p in result.stdout.split()]
    return [p for p in pids if p != os.getpid()]

for name in ["pqcbench", "runScript.py", "loggingv2.py"]:
    if othersRunning(name):
        sys.exit(f"{name} is already running - stop it first with: pkill -f {name}")

print(f"{time.strftime('%H:%M:%S')} starting {runId}", flush=True)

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

for probeId in ["28-000000dae6eb", "28-000000d1e62b"]:
    resPath = f"/sys/bus/w1/devices/{probeId}/resolution"
    if setValue(resPath, "10") != "10":
        sys.exit(f"Couldn't set {probeId} to 10-bit - check the sudoers rule")

# directory for where the logger should save its output
runDir = os.path.expanduser(f"~/yste/logs/{runId}")
os.makedirs(runDir)

# start the logger process
loggerProc = subprocess.Popen(["taskset", "-c", "0", "python3", "loggingv2.py", runDir], stdout=subprocess.DEVNULL)

time.sleep(3)
if loggerProc.poll() is not None:
    sys.exit("Logger stopped - check its output")

try:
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

    print(f"{time.strftime('%H:%M:%S')} pqcbench running for {duration} s", flush=True)
    with open(f"{runDir}/bench_stdout.txt", "w") as benchOut:
        pqcbench = subprocess.run(["taskset", "-c", "3", "./pqcbench", f"{runDir}/bench", duration, "5", seed], stdout=benchOut)
    print(f"{time.strftime('%H:%M:%S')} pqcbench finished, exit code {pqcbench.returncode}", flush=True)
finally:
    loggerProc.send_signal(signal.SIGTERM)
    loggerProc.wait(timeout=10)
