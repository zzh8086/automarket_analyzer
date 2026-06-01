"""Split cluster #26 (over-broad Software/Hardware) into 3-5 sub-clusters via LLM."""
import sqlite3, json, os, random, time, urllib.request, urllib.error

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.db")
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = "deepseek-chat"

SAMPLE_SIZE = 200
BATCH_SIZE = 500
CHECKPOINT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "split26_checkpoint.json")

def call_deepseek(messages, max_tokens=8000):
    url = DEEPSEEK_BASE_URL.rstrip('/') + '/v1/chat/completions'
    body = json.dumps({"model": DEEPSEEK_MODEL, "messages": messages,
                       "temperature": 0.0, "max_tokens": max_tokens}).encode('utf-8')
    req = urllib.request.Request(url, data=body, headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {DEEPSEEK_API_KEY}"
    })
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                return json.loads(resp.read().decode('utf-8'))["choices"][0]["message"]["content"]
        except Exception as e:
            if attempt < 2:
                print(f"  Retry {attempt+1}: {str(e)[:80]}")
                time.sleep(10)
            else:
                raise

def extract_json(text):
    text = text.strip()
    if text.startswith("```"):
        lines = text.split('\n'); text = '\n'.join(lines[1:])
        if text.endswith("```"): text = text[:-3].strip()
    return json.loads(text)

def main():
    random.seed(42)
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # Get all needs in cluster #26
    c.execute("""SELECT ns.id, ns.need_text, ns.need_category, ns.affected_feature,
                        ns.importance, ns.satisfaction
                 FROM need_statements ns WHERE ns.topic_cluster_id = 26""")
    needs = [(r[0], r[1], r[2], r[3] or "", r[4], r[5]) for r in c.fetchall()]
    total = len(needs)
    print(f"Cluster #26 has {total} needs")

    # Phase 1: LLM defines sub-clusters from sample
    random.shuffle(needs)
    sample = needs[:SAMPLE_SIZE]
    sample_text = "\n".join([f"- [{n[4]}] cat={n[2]} | {n[1][:150]}" for n in sample])

    system_msg = """You are analyzing a large cluster of automotive user needs currently labeled "Reliable software and hardware systems".

This cluster is too broad (5000+ needs). Split it into 3-5 distinct, business-meaningful sub-clusters.

Each sub-cluster should:
- Group needs by shared underlying user desire
- Be specific enough for R&D product planning
- Have clear boundaries from other sub-clusters

Return ONLY JSON:
{
  "sub_clusters": [
    {
      "topic_label": "5-10 word description",
      "description": "1 sentence explanation of what goes here vs other sub-clusters",
      "matching_keywords": ["distinctive", "keyword phrases", ...]
    }
  ]
}"""

    print(f"Phase 1: Defining sub-clusters from {SAMPLE_SIZE} sample needs...")
    resp = call_deepseek([
        {"role": "system", "content": system_msg},
        {"role": "user", "content": f"Split these needs into 3-5 sub-clusters:\n\n{sample_text}"}
    ])
    result = extract_json(resp)
    sub_clusters = result.get("sub_clusters", [])
    print(f"  → {len(sub_clusters)} sub-clusters defined:")
    for i, sc in enumerate(sub_clusters):
        print(f"     [{i+1}] {sc['topic_label']}")

    if len(sub_clusters) < 2:
        print("ERROR: Need at least 2 sub-clusters")
        return 1

    # Phase 2: LLM reassign all 5,360 needs to sub-clusters
    sub_ref = "\n".join([
        f"ID={i+1} | {sc['topic_label']} | {sc.get('description','')[:120]}"
        for i, sc in enumerate(sub_clusters)
    ])

    system_assign = f"""Classify each user need into one of these sub-clusters.

SUB-CLUSTERS:
{sub_ref}

Return ONLY: {{"assignments": [{{"nid": <need_id>, "cid": <1-based sub-cluster ID>}}]}}"""

    assignments = {}
    # Load checkpoint
    if os.path.exists(CHECKPOINT_FILE):
        with open(CHECKPOINT_FILE, "r", encoding="utf-8") as f:
            assignments = {int(k): v for k, v in json.load(f).items()}
        print(f"Resumed checkpoint: {len(assignments)} already assigned")

    errors = 0
    total_batches = (total + BATCH_SIZE - 1) // BATCH_SIZE
    for batch_start, batch_num in [(i, i//BATCH_SIZE+1) for i in range(0, total, BATCH_SIZE)]:
        batch = needs[batch_start:batch_start + BATCH_SIZE]
        pending = [(nid, txt, cat) for nid, txt, cat, _, _, _ in batch if nid not in assignments]
        if not pending:
            continue

        needs_text = "\n".join([f"N{nid} [{cat}] {txt[:150]}" for nid, txt, cat in pending])
        try:
            resp = call_deepseek([
                {"role": "system", "content": system_assign},
                {"role": "user", "content": f"Classify each need:\n\n{needs_text}"}
            ], max_tokens=8000)
            for a in extract_json(resp).get("assignments", []):
                if a.get("nid") and a.get("cid"):
                    assignments[a["nid"]] = a["cid"]
        except Exception as e:
            errors += 1
            print(f"  Batch {batch_num}/{total_batches} ERROR: {str(e)[:80]}")

        if batch_num % 3 == 0:
            with open(CHECKPOINT_FILE, "w", encoding="utf-8") as f:
                json.dump(assignments, f)
            print(f"  [{batch_num}/{total_batches}] {len(assignments)}/{total} ({len(assignments)/total*100:.0f}%)")

    with open(CHECKPOINT_FILE, "w", encoding="utf-8") as f:
        json.dump(assignments, f)
    print(f"Phase 2 done: {len(assignments)}/{total} assigned, {errors} errors")

    # Phase 3: Update DB — replace cluster 26 with sub-clusters
    # Get next available cluster ID
    c.execute("SELECT MAX(id) FROM topic_clusters")
    max_id = c.fetchone()[0]

    # Verify old cluster 26 still has the right label
    c.execute("SELECT topic_label, primary_category FROM topic_clusters WHERE id = 26")
    old = c.fetchone()

    # Delete cluster 26
    c.execute("DELETE FROM topic_clusters WHERE id = 26")

    # Insert sub-clusters with new IDs
    new_ids = {}
    for i, sc in enumerate(sub_clusters):
        new_id = max_id + 1 + i
        new_ids[i+1] = new_id  # map 1-based sub-cluster index to new DB id
        c.execute("""INSERT INTO topic_clusters
            (id, topic_label, primary_category, description, need_count, sentiment_json, market, version, created_at, updated_at)
            VALUES (?, ?, 'tech_software', ?, 0, '{}', 'au', '2.2', datetime('now'), datetime('now'))""",
            (new_id, sc['topic_label'], sc.get('description', '')))

    # Update need_statements
    count_map = {new_ids[sid]: 0 for sid in new_ids}
    sentiment_map = {new_ids[sid]: {"positive": 0, "negative": 0, "neutral": 0} for sid in new_ids}

    for nid, sid in assignments.items():
        new_db_id = new_ids.get(sid)
        if new_db_id:
            c.execute("UPDATE need_statements SET topic_cluster_id = ? WHERE id = ?", (new_db_id, nid))
            count_map[new_db_id] += 1
            # Find the need's satisfaction
            for n in needs:
                if n[0] == nid:
                    sat = n[5]
                    if sat in ("very_dissatisfied", "dissatisfied"):
                        sentiment_map[new_db_id]["negative"] += 1
                    elif sat == "satisfied":
                        sentiment_map[new_db_id]["positive"] += 1
                    else:
                        sentiment_map[new_db_id]["neutral"] += 1
                    break

    # Update cluster counts and sentiments
    for new_id, cnt in count_map.items():
        sent = sentiment_map[new_id]
        c.execute("""UPDATE topic_clusters SET need_count = ?, sentiment_json = ?, updated_at = datetime('now')
                     WHERE id = ?""", (cnt, json.dumps(sent), new_id))

    conn.commit()

    # Report
    print(f"\nSplit complete. Old cluster 26 ({old[1]}) replaced by:")
    c.execute("""SELECT id, topic_label, need_count,
                 json_extract(sentiment_json, '$.positive') as pos,
                 json_extract(sentiment_json, '$.negative') as neg
                 FROM topic_clusters WHERE id > ? ORDER BY need_count DESC""", (max_id,))
    for row in c.fetchall():
        print(f"  [{row[0]:2d}] {row[1]:50s} {row[2]:5d} +{row[3]}/-{row[4]}")

    # Final cluster count
    c.execute("SELECT COUNT(*) FROM topic_clusters")
    print(f"\nTotal clusters: {c.fetchone()[0]}")

    conn.close()
    if os.path.exists(CHECKPOINT_FILE):
        os.remove(CHECKPOINT_FILE)
    return 0

if __name__ == "__main__":
    exit(main())
