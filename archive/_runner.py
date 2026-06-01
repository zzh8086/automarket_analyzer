"""Incremental runner for tag_posts.py.
Sets unbuffered stdout to ensure background task captures output."""
import os, sys

# Force unbuffered I/O for background task capture
sys.stdout = os.fdopen(sys.stdout.fileno(), 'w', buffering=1)  # line-buffered
sys.stderr = os.fdopen(sys.stderr.fileno(), 'w', buffering=1)

os.environ["PYTHONUNBUFFERED"] = "1"
os.environ["DEEPSEEK_API_KEY"] = "sk-6aac62048379432ea2514921d5fc13a6"
os.environ["DEEPSEEK_BASE_URL"] = "https://api.deepseek.com"
os.environ["DEEPSEEK_MODEL"] = "deepseek-chat"
os.chdir(r"D:\zzh\analyzer")

print("Runner starting in incremental mode...", flush=True)

sys.argv = ["tag_posts.py"]
import tag_posts
tag_posts.main()
