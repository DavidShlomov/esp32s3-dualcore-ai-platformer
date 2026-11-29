import subprocess
import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
import os
BENCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bench")


def run_seed(seed):
    cmd = [BENCH, str(seed)]
    result = subprocess.run(cmd, text=True, capture_output=True)
    result_lines = result.stdout.splitlines()

    for line in result_lines:
        if line.startswith("RESULT"):
            words = line.split()
            fields = {}
            for word in words[1:]:
                key, val = word.split("=")

                if "." in val:
                    num_val = float(val)
                else:
                    num_val = int(val)

                fields[key] = num_val
            return fields

parser = argparse.ArgumentParser(description="Receive a number n from user and run seeds 1...n, outputs run summary.")
parser.add_argument("-s", "--seeds", type=int, default=20, help="number of seeds to run, starting from seed 1 (default: %(default)s)", metavar="N")
parser.add_argument("-j", "--jobs", type=int, default=os.cpu_count(), help="number of threads to run (default: %(default)s)")
args = parser.parse_args()
if args.seeds < 1:
    parser.error("--seeds must be at least 1")

if args.jobs < 1:
    parser.error("--jobs must be at least 1")

with ThreadPoolExecutor(max_workers=args.jobs) as pool:
    results = list(pool.map(run_seed, range(1, args.seeds + 1)))

runs = []

for index, result in enumerate(results, start=1):
    if result is None:
        print(f"No fields in seed {index}")
    else:
        runs.append(result)
        print(f"seed: {result['seed']}\tfitness: {result['fitness']}\tDead: {result['dead']}")

num_of_seeds = len(runs)
num_of_failed = 0
num_of_map_ok = 0
total_run_time = 0

for run in runs:
    if run["dead"] == 1:
        num_of_failed += 1
    if run["map_ok"] == 1:
        num_of_map_ok += 1
    total_run_time += run["train_ms"]

try:
    average_train_ms = total_run_time / num_of_seeds
    fail_percentage = num_of_failed / num_of_seeds
except ZeroDivisionError:
    print("Error, no seeds ran.")
    sys.exit(1)
else:
    print(f"num_of_seeds: {num_of_seeds}\tnum_of_failed: {num_of_failed}\tnum_of_map_ok: {num_of_map_ok}\tfail_percentage: {fail_percentage*100:.2f}%\taverage_train_ms: {average_train_ms:.2f}ms")
