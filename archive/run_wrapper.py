"""Wrapper script for tag_posts.py --force-all.
Sets env vars, then calls tag_posts.py with stdout/stderr passed through."""
import sys
import os

# Early flush to confirm script starts
sys.stdout.write("=== WRAPPER STARTED ===\n")
sys.stdout.flush()

os.chdir(r"D:\zzh\analyzer")

os.environ["DEEPSEEK_API_KEY"] = "sk-6aac62048379432ea2514921d5fc13a6"
os.environ["DEEPSEEK_BASE_URL"] = "https://api.deepseek.com"
os.environ["DEEPSEEK_MODEL"] = "deepseek-chat"

print("Running tag_posts.py --force-all ...", flush=True)

import subprocess
result = subprocess.run(
    [r"C:\Users\ca_zh\AppData\Local\Programs\Python\Python312\python.exe",
     "tag_posts.py", "--force-all"],
    stdout=sys.stdout,
    stderr=sys.stderr,
)

print(f"\nDone. Exit code: {result.returncode}", flush=True)
sys.exit(result.returncode)
