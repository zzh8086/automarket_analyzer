#!/usr/bin/env python3
"""Wrapper script to run tag_posts.py --force-all with env vars set.
Output is written to run_force_all.log in the same directory."""

import os
import sys
import subprocess
import datetime

log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_force_all.log")

with open(log_path, "a", encoding="utf-8") as log:
    log.write(f"\n{'='*80}\n")
    log.write(f"Started at: {datetime.datetime.now()}\n")
    log.write(f"{'='*80}\n\n")

    env = os.environ.copy()
    env["DEEPSEEK_API_KEY"] = "sk-6aac62048379432ea2514921d5fc13a6"
    env["DEEPSEEK_BASE_URL"] = "https://api.deepseek.com"
    env["DEEPSEEK_MODEL"] = "deepseek-chat"

    os.chdir(r"D:\zzh\analyzer")
    py = r"C:\Users\ca_zh\AppData\Local\Programs\Python\Python312\python.exe"

    try:
        proc = subprocess.Popen(
            [py, "tag_posts.py", "--force-all"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env=env,
            bufsize=0  # unbuffered
        )

        for line in proc.stdout:
            log.write(line)
            log.flush()
            print(line, end="", flush=True)

        proc.wait()
        log.write(f"\n{'='*80}\n")
        log.write(f"Finished at: {datetime.datetime.now()}  |  Return code: {proc.returncode}\n")
        log.write(f"{'='*80}\n")
        sys.exit(proc.returncode)
    except Exception as e:
        log.write(f"\nERROR: {e}\n")
        log.flush()
        print(f"ERROR: {e}", flush=True)
        sys.exit(1)
