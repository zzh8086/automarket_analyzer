"""Batch runner for tag_posts.py.
Processes files in batches to stay within timeout limits.
Usage: python _batch_runner.py
"""

import os
import sys

os.environ["DEEPSEEK_API_KEY"] = "sk-6aac62048379432ea2514921d5fc13a6"
os.environ["DEEPSEEK_BASE_URL"] = "https://api.deepseek.com"
os.environ["DEEPSEEK_MODEL"] = "deepseek-chat"

os.chdir(r"D:\zzh\analyzer")

import json
import subprocess
import time
import shutil

ORIGINAL_DIR = r"D:\zzh\analyzer\Originaldata"
TAGGED_DIR = r"D:\zzh\analyzer\TaggedData"
PY = r"C:\Users\ca_zh\AppData\Local\Programs\Python\Python312\python.exe"

# Get all files and sort by size (small first = faster processing)
all_files = sorted([f for f in os.listdir(ORIGINAL_DIR) if f.endswith('.json')])
file_sizes = []
for f in all_files:
    fpath = os.path.join(ORIGINAL_DIR, f)
    size_mb = os.path.getsize(fpath) / (1024 * 1024)
    file_sizes.append((f, size_mb))

# ProductReview files are fast (no AI), reddit/thread files have AI calls
productreview = [(f, s) for f, s in file_sizes if f.startswith('productreview')]
others = [(f, s) for f, s in file_sizes if not f.startswith('productreview')]

# Sort others by size ascending (smaller first = faster)
others.sort(key=lambda x: x[1])

# Create batches: productreview in one batch, others in batches of ~5-8
batches = []
if productreview:
    batches.append([f for f, _ in productreview])  # all productreview in one batch

# Split others into batches of ~5 files each
batch_size = 5
for i in range(0, len(others), batch_size):
    batch = [f for f, _ in others[i:i+batch_size]]
    batches.append(batch)

total_batches = len(batches)
print(f"Total files: {len(all_files)}")
print(f"Total batches: {total_batches}")
print(f"ProductReview batch: {len(productreview)} files")
print(f"Other batches: {len(batches)-1 if productreview else len(batches)} batches (up to {batch_size} files each)")
print()

# Process each batch
for batch_idx, batch_files in enumerate(batches):
    batch_start = time.time()
    print(f"{'='*60}")
    print(f"BATCH {batch_idx+1}/{total_batches}: {len(batch_files)} files")
    print(f"{'='*60}")
    for f in batch_files:
        info = ""
        for fn, sz in file_sizes:
            if fn == f:
                info = f" ({sz:.1f} MB)"
                break
        print(f"  - {f}{info}")
    print()
    sys.stdout.flush()

    # Run tag_posts.py --force with these files
    cmd = [PY, "tag_posts.py", "--force"] + batch_files
    result = subprocess.run(cmd, cwd=r"D:\zzh\analyzer")

    elapsed = time.time() - batch_start
    print(f"\nBatch {batch_idx+1} done in {elapsed:.1f}s (exit code: {result.returncode})")
    sys.stdout.flush()

    if result.returncode != 0:
        print(f"ERROR: batch {batch_idx+1} failed!")
        sys.exit(1)

    # Brief pause between batches
    if batch_idx < total_batches - 1:
        print(f"Brief pause before next batch...\n")
        time.sleep(2)

print(f"\n{'='*60}")
print("ALL BATCHES COMPLETE! Running --update-index to rebuild database...")
print(f"{'='*60}")
sys.stdout.flush()

result = subprocess.run([PY, "tag_posts.py", "--update-index"], cwd=r"D:\zzh\analyzer")
print(f"Update-index done (exit code: {result.returncode})")
sys.exit(result.returncode)
