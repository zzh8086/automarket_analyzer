"""Direct runner for tag_posts.py --force-all.
Sets env vars before importing, so the module reads them correctly.
Output goes directly to stdout - no subprocess buffering issues."""

import os
import sys

# MUST set env vars BEFORE importing tag_posts
os.environ["DEEPSEEK_API_KEY"] = "sk-6aac62048379432ea2514921d5fc13a6"
os.environ["DEEPSEEK_BASE_URL"] = "https://api.deepseek.com"
os.environ["DEEPSEEK_MODEL"] = "deepseek-chat"

# Change to project directory
os.chdir(r"D:\zzh\analyzer")

# Simulate argv for main()
sys.argv = ["tag_posts.py", "--force-all"]

# Now import and run
import tag_posts
tag_posts.main()
