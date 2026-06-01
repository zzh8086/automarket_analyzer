"""Finish C-5: process remaining 9 files, rebuild index.db."""
import subprocess, sys, os

os.environ["PYTHONUNBUFFERED"] = "1"

PYTHON = r"C:/Users/ca_zh/AppData/Local/Programs/Python/Python312/python.exe"
ROOT = os.path.dirname(os.path.abspath(__file__))
ORIGINAL_DIR = os.path.join(ROOT, "Originaldata")
TAGGED_DIR = os.path.join(ROOT, "TaggedData")

tagged = set(os.listdir(TAGGED_DIR))
pending = [f for f in os.listdir(ORIGINAL_DIR) if f.endswith('.json') and f not in tagged]

print(f"Pending: {len(pending)} files")
for f in pending:
    print(f"  {f}")

# Build command — pass filenames directly, subprocess handles unicode
cmd = [PYTHON, os.path.join(ROOT, "tag_posts.py"), "--force"] + pending
print(f"\nRunning: {' '.join(cmd[:4])} ... ({len(pending)} files)")
sys.stdout.flush()

result = subprocess.run(
    cmd, cwd=ROOT,
    stdin=subprocess.DEVNULL,  # prevent stdin blocking
    # inherit stdout/stderr
)
sys.exit(result.returncode)
