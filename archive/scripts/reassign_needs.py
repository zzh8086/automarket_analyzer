"""C-6 Reassignment: LLM batch-classify all 24,680 needs into 29 clusters.

Replaces keyword matching with LLM-based assignment for accuracy.
Saves checkpoint every 5 batches for crash recovery.
"""
import sqlite3, json, os, time, urllib.request, urllib.error

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.db")
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = "deepseek-chat"

BATCH_SIZE = 500
CHECKPOINT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reassign_checkpoint.json")

def call_deepseek(messages, max_tokens=8000):
    url = DEEPSEEK_BASE_URL.rstrip('/') + '/v1/chat/completions'
    body = json.dumps({
        "model": DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": 0.0,
        "max_tokens": max_tokens,
    }).encode('utf-8')
    req = urllib.request.Request(url, data=body, headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {DEEPSEEK_API_KEY}"
    })
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                result = json.loads(resp.read().decode('utf-8'))
                return result["choices"][0]["message"]["content"]
        except Exception as e:
            if attempt < 2:
                print(f"  Retry {attempt+1}: {str(e)[:80]}")
                time.sleep(10 * (attempt + 1))
            else:
                raise

def extract_json(text):
    text = text.strip()
    if text.startswith("```"):
        lines = text.split('\n')
        text = '\n'.join(lines[1:])
        if text.endswith("```"):
            text = text[:-3].strip()
    return json.loads(text)

def main():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # Load cluster definitions
    c.execute("SELECT id, topic_label, primary_category, description FROM topic_clusters ORDER BY id")
    clusters = [{"id": row[0], "label": row[1], "category": row[2], "desc": row[3] or ""}
                for row in c.fetchall()]
    print(f"Clusters: {len(clusters)}")

    # Build compact cluster reference for the prompt
    cluster_ref = "\n".join([
        f"ID={cl['id']:2d} | {cl['label']} | cat={cl['category']} | {cl['desc'][:120]}"
        for cl in clusters
    ])

    # Load all needs
    c.execute("SELECT id, need_text, need_category FROM need_statements ORDER BY id")
    all_needs = [(row[0], row[1], row[2]) for row in c.fetchall()]
    total = len(all_needs)
    print(f"Needs: {total}")

    # Load checkpoint
    assignments = {}
    if os.path.exists(CHECKPOINT_FILE):
        with open(CHECKPOINT_FILE, "r", encoding="utf-8") as f:
            saved = json.load(f)
        assignments = {int(k): v for k, v in saved.items()}
        print(f"Resumed checkpoint: {len(assignments)} already assigned")

    # System prompt
    system_msg = f"""You are classifying user needs into topic clusters for a premium automotive R&D team.

Assign each need to the ONE best-matching cluster below. Choose by semantic meaning, not keyword overlap.
If a need truly doesn't fit any cluster, assign to the closest one — every need MUST be assigned.

CLUSTERS:
{cluster_ref}

Return ONLY: {{"assignments": [{{"nid": <need_id>, "cid": <cluster_id>}}]}}"""

    # Process batches
    total_batches = (total + BATCH_SIZE - 1) // BATCH_SIZE
    batch_num = 0
    errors = 0

    for batch_start in range(0, total, BATCH_SIZE):
        batch_end = min(batch_start + BATCH_SIZE, total)
        batch = all_needs[batch_start:batch_end]
        batch_num += 1

        # Skip already-assigned needs in this batch
        pending = [(nid, txt, cat) for nid, txt, cat in batch if nid not in assignments]
        if not pending:
            continue

        # Build user message
        needs_text = "\n".join([f"N{nid} [{cat}] {txt[:150]}" for nid, txt, cat in pending])

        user_msg = f"Assign each need to the best cluster:\n\n{needs_text}"

        try:
            resp = call_deepseek([
                {"role": "system", "content": system_msg},
                {"role": "user", "content": user_msg}
            ], max_tokens=8000)
            result = extract_json(resp)
            batch_assignments = result.get("assignments", [])

            for a in batch_assignments:
                nid = a.get("nid")
                cid = a.get("cid")
                if nid and cid:
                    # Validate cluster ID
                    valid_ids = {cl['id'] for cl in clusters}
                    if cid in valid_ids:
                        assignments[nid] = cid

        except Exception as e:
            errors += 1
            print(f"  Batch {batch_num}/{total_batches} ERROR: {str(e)[:100]}")

        # Save checkpoint every 5 batches
        if batch_num % 5 == 0:
            with open(CHECKPOINT_FILE, "w", encoding="utf-8") as f:
                json.dump(assignments, f)
            pct = len(assignments) / total * 100
            print(f"  [{batch_num}/{total_batches}] {len(assignments)}/{total} ({pct:.1f}%) assigned, {errors} errors")

        time.sleep(1)  # rate limit

    # Final save
    with open(CHECKPOINT_FILE, "w", encoding="utf-8") as f:
        json.dump(assignments, f)
    print(f"\nAssignment complete: {len(assignments)}/{total} ({len(assignments)/total*100:.1f}%), {errors} batch errors")

    # Write to DB
    print("Writing to DB...")
    c.execute("UPDATE need_statements SET topic_cluster_id = NULL")
    count = 0
    for nid, cid in assignments.items():
        c.execute("UPDATE need_statements SET topic_cluster_id = ? WHERE id = ?", (cid, nid))
        count += 1
    conn.commit()

    # Recalculate topic_clusters aggregates
    print("Recalculating cluster aggregates...")
    for cl in clusters:
        cid = cl['id']
        c.execute("""SELECT COUNT(*), satisfaction FROM need_statements
                     WHERE topic_cluster_id = ? GROUP BY satisfaction""", (cid,))
        rows = c.fetchall()
        need_count = sum(r[0] for r in rows)
        sentiments = {"positive": 0, "negative": 0, "neutral": 0}
        for cnt, sat in rows:
            if sat in ("very_dissatisfied", "dissatisfied"):
                sentiments["negative"] += cnt
            elif sat == "satisfied":
                sentiments["positive"] += cnt
            else:
                sentiments["neutral"] += cnt

        c.execute("""UPDATE topic_clusters SET need_count = ?, sentiment_json = ?, updated_at = datetime('now')
                     WHERE id = ?""",
                  (need_count, json.dumps(sentiments), cid))

    conn.commit()

    # Final report
    c.execute("""SELECT id, topic_label, need_count,
                 json_extract(sentiment_json, '$.positive') as pos,
                 json_extract(sentiment_json, '$.negative') as neg
                 FROM topic_clusters ORDER BY need_count DESC""")
    print(f"\n{'='*70}")
    print(f"Final clusters after LLM reassignment:")
    print(f"{'ID':>3s}  {'Topic':<48s}  {'Needs':>5s}  +pos  -neg")
    print("-" * 75)
    for row in c.fetchall():
        print(f"[{row[0]:2d}]  {row[1]:48s}  {row[2]:5d}  {row[3]:4d}  {row[4]:4d}")

    conn.close()

    # Cleanup checkpoint
    if os.path.exists(CHECKPOINT_FILE):
        os.remove(CHECKPOINT_FILE)

    return 0

if __name__ == "__main__":
    exit(main())
