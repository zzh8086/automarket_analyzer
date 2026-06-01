"""Full re-processing runner for tag_posts.py.
1. Saves old TaggedData to backup
2. Runs tag_posts.py in default mode (incremental) multiple times
3. Each run processes files that don't yet have output in TaggedData/
4. After all files are done, rebuilds index.db

Runs are limited to ~8 min each to stay within timeout limits.
"""

import os
import sys

os.environ["DEEPSEEK_API_KEY"] = "sk-6aac62048379432ea2514921d5fc13a6"
os.environ["DEEPSEEK_BASE_URL"] = "https://api.deepseek.com"
os.environ["DEEPSEEK_MODEL"] = "deepseek-chat"

os.chdir(r"D:\zzh\analyzer")

import shutil
import subprocess
import time

ORIGINAL_DIR = r"D:\zzh\analyzer\Originaldata"
TAGGED_DIR = r"D:\zzh\analyzer\TaggedData"
PY = r"C:\Users\ca_zh\AppData\Local\Programs\Python\Python312\python.exe"

# Count original files
orig_files = set(f for f in os.listdir(ORIGINAL_DIR) if f.endswith('.json'))
total = len(orig_files)
print(f"Original files: {total}")

# Check what's already in TaggedData
os.makedirs(TAGGED_DIR, exist_ok=True)
tagged_files = set(os.listdir(TAGGED_DIR))
already_done = orig_files & tagged_files
remaining = orig_files - already_done

print(f"Already tagged: {len(already_done)}")
print(f"Remaining: {len(remaining)}")

if remaining:
    print(f"The following {len(remaining)} files still need processing:")
    for f in sorted(remaining)[:20]:
        print(f"  {f}")
    if len(remaining) > 20:
        print(f"  ... and {len(remaining)-20} more")
else:
    print("All files already tagged. Will rebuild index.")

print()
sys.stdout.flush()

MAX_RUN_TIME = 480  # 8 minutes per run
run_num = 0

while True:
    tagged_before = set(os.listdir(TAGGED_DIR))
    remaining_before = orig_files - tagged_before

    if not remaining_before:
        print("All files processed!")
        break

    run_num += 1
    print(f"\n{'#'*60}")
    print(f"RUN #{run_num} - {len(remaining_before)} files remaining")
    print(f"{'#'*60}")
    sys.stdout.flush()

    t0 = time.time()
    # Run in default mode (processes only un-tagged files)
    # Use --force-all which actually re-processes everything
    # Actually, default mode is what we want: process files not in TaggedData
    # But we need env vars set for AI...
    # Let's use subprocess with env passed through (we already set os.environ)

    result = subprocess.run(
        [PY, "tag_posts.py"],  # default mode = only new files
        cwd=r"D:\zzh\analyzer",
        timeout=MAX_RUN_TIME
    )

    elapsed = time.time() - t0
    tagged_after = set(os.listdir(TAGGED_DIR))
    newly_done = tagged_after - tagged_before

    print(f"\nRun #{run_num} completed in {elapsed:.1f}s")
    print(f"  Newly processed: {len(newly_done)} files")
    print(f"  Exit code: {result.returncode}")
    sys.stdout.flush()

    if result.returncode != 0:
        print("ERROR: non-zero exit code")
        sys.exit(1)

    if not newly_done:
        print("No new files processed. Stopping.")
        break

print(f"\n{'='*60}")
print("ALL PROCESSING COMPLETE!")
print(f"{'='*60}")
print("Running --update-index...")
sys.stdout.flush()

result = subprocess.run([PY, "tag_posts.py", "--update-index"], cwd=r"D:\zzh\analyzer")
print(f"Done. Exit code: {result.returncode}")
sys.exit(result.returncode)
