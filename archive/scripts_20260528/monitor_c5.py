"""C-5 progress monitor — refreshes every 60s in a CMD window."""
import os, sys, time, subprocess
from datetime import datetime, timedelta

ROOT = r"D:\ZZH\Analyzer"
TAGGED_DIR = os.path.join(ROOT, "TaggedData")
ORIGINAL_DIR = os.path.join(ROOT, "Originaldata")
TOTAL_FILES = len([f for f in os.listdir(ORIGINAL_DIR) if f.endswith(".json")])

start_time = datetime.now()

def get_completed():
    return len([f for f in os.listdir(TAGGED_DIR) if f.endswith(".json")])

def get_latest_tagged():
    files = [(f, os.path.getmtime(os.path.join(TAGGED_DIR, f)))
             for f in os.listdir(TAGGED_DIR) if f.endswith(".json")]
    files.sort(key=lambda x: x[1], reverse=True)
    if not files:
        return "none", None
    return files[0][0], datetime.fromtimestamp(files[0][1])

def get_process_info():
    try:
        result = subprocess.run(
            ["powershell", "-Command",
             "Get-Process python -ErrorAction SilentlyContinue | "
             "Where-Object { $_.Id -ne 9560 } | "
             "Select-Object Id, @{N='CPU';E={[math]::Round($_.CPU,1)}}, "
             "@{N='MemMB';E={[math]::Round($_.WorkingSet64/1MB,1)}} | "
             "ConvertTo-Csv -NoTypeInformation"],
            capture_output=True, text=True, timeout=10
        )
        if result.stdout.strip():
            return result.stdout.strip()
        return "No tag_posts process found"
    except:
        return "Check failed"

def get_latest_output():
    """Read last meaningful line from tag_posts output."""
    task_files = [
        os.path.join(os.environ.get("TEMP", "/tmp"),
                     "claude/D--ZZH-Analyzer/69ecf3b3-347c-4017-8b73-18d6a21cfc6f/tasks")
    ]
    for tf in task_files:
        if os.path.isdir(tf):
            outputs = [f for f in os.listdir(tf) if f.endswith(".output")]
            if outputs:
                outputs.sort(key=lambda x: os.path.getmtime(os.path.join(tf, x)), reverse=True)
                with open(os.path.join(tf, outputs[0]), "r", encoding="utf-8", errors="replace") as fh:
                    lines = fh.readlines()
                    # Get last few non-empty lines
                    recent = [l.strip() for l in lines[-10:] if l.strip()]
                    return recent[-5:] if recent else ["(no output yet)"]
    return ["(output file not found)"]

def clear_screen():
    os.system("cls" if os.name == "nt" else "clear")

prev_completed = get_completed()

while True:
    clear_screen()
    elapsed = datetime.now() - start_time
    completed = get_completed()
    latest_file, latest_time = get_latest_tagged()
    progress_pct = completed / TOTAL_FILES * 100

    print("=" * 60)
    print(f"  C-5 Progress Monitor  |  Elapsed: {str(elapsed).split('.')[0]}")
    print("=" * 60)
    print()
    print(f"  Files:  {completed} / {TOTAL_FILES}  ({progress_pct:.0f}%)")
    if completed > 0:
        bar_len = 30
        filled = int(completed / TOTAL_FILES * bar_len)
        bar = "#" * filled + "-" * (bar_len - filled)
        print(f"  [{bar}]")
    print()

    # Show new files since last check
    if completed > prev_completed:
        new_count = completed - prev_completed
        print(f"  >>> +{new_count} file(s) completed since last check <<<")
    prev_completed = completed

    print()
    if latest_file != "none" and latest_time:
        print(f"  Latest tagged: {latest_time.strftime('%H:%M:%S')}")
        name = latest_file[:60] + "..." if len(latest_file) > 60 else latest_file
        print(f"                 {name}")
        if completed == 43:
            print(f"  (no new files since first run)")

    print()
    print(f"  Process:")
    proc_info = get_process_info()
    for line in proc_info.split("\n"):
        if line.strip():
            print(f"    {line.strip()}")

    print()
    print(f"  Latest output from tag_posts.py:")
    for line in get_latest_output():
        if len(line) > 100:
            line = line[:97] + "..."
        print(f"    {line}")

    print()
    print("-" * 60)
    print(f"  Refresh: {datetime.now().strftime('%H:%M:%S')}  (updates every 60s)")
    print(f"  Press Ctrl+C to close this window")

    if completed >= TOTAL_FILES:
        print()
        print("=" * 60)
        print("  ALL FILES COMPLETE! C-5 finished.")
        print("=" * 60)
        break

    sys.stdout.flush()
    time.sleep(60)

# Keep window open
input("\nPress Enter to close...")
