"""Process the massive model_y file with --skip-ai to apply rule-layer fixes."""
import os
os.environ["DEEPSEEK_API_KEY"] = "sk-6aac62048379432ea2514921d5fc13a6"
os.environ["DEEPSEEK_BASE_URL"] = "https://api.deepseek.com"
os.environ["DEEPSEEK_MODEL"] = "deepseek-chat"
os.chdir(r"D:\zzh\analyzer")

import sys
sys.argv = ["tag_posts.py", "--force",
            "reddit-search_CarsAustralia_Search_model_y_in_rCarsAustralia_mpf5buq5_1.json",
            "--skip-ai"]

print("Processing model_y with --skip-ai (rule layer only)...", flush=True)
import tag_posts
tag_posts.main()
print("Done!", flush=True)
