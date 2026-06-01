"""C-6 Step 2: Cluster all need_statements into topic_clusters using DeepSeek LLM.

Strategy: 1 LLM call to define clusters with keywords → local keyword matching for assignment.
"""
import sqlite3, json, os, random, re, time, urllib.request, urllib.error

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.db")
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = "deepseek-chat"

SAMPLE_PER_CATEGORY = 30
MAX_CATEGORIES = 18

def call_deepseek(messages, max_tokens=8000):
    url = DEEPSEEK_BASE_URL.rstrip('/') + '/v1/chat/completions'
    body = json.dumps({
        "model": DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": 0.1,
        "max_tokens": max_tokens,
    }).encode('utf-8')
    req = urllib.request.Request(url, data=body, headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {DEEPSEEK_API_KEY}"
    })
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                result = json.loads(resp.read().decode('utf-8'))
                return result["choices"][0]["message"]["content"]
        except Exception as e:
            if attempt < 2:
                print(f"  API retry {attempt+1}: {str(e)[:100]}")
                time.sleep(5 * (attempt + 1))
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

def tokenize(text):
    """Simple lowercase word tokenizer."""
    return set(re.findall(r'[a-z0-9]{3,}', text.lower()))

def main():
    random.seed(42)
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # ── Collect all needs grouped by category ──
    c.execute("""
        SELECT ns.id, ns.need_text, ns.need_category, ns.affected_feature,
               ns.importance, ns.satisfaction
        FROM need_statements ns
        ORDER BY ns.need_category, (ns.importance = 'critical') DESC, random()
    """)
    all_needs = [(nid, txt, cat, feat, imp, sat) for nid, txt, cat, feat, imp, sat in c.fetchall()]
    print(f"Total needs: {len(all_needs)}")

    by_category = {}
    for n in all_needs:
        by_category.setdefault(n[2], []).append(n)
    top_cats = sorted(by_category, key=lambda c: len(by_category[c]), reverse=True)[:MAX_CATEGORIES]

    # ── Build catalog of sample needs ──
    catalog_lines = []
    for cat in top_cats:
        needs = by_category[cat]
        sample = needs[:SAMPLE_PER_CATEGORY]
        catalog_lines.append(f"\n## {cat} ({len(needs)} total, {len(sample)} sampled)")
        for n in sample:
            catalog_lines.append(f"- [{n[4]}] {n[1]}")
    catalog_text = "\n".join(catalog_lines)
    print(f"Catalog: {len(catalog_text)} chars, ~{len(top_cats)} categories")

    # ── LLM: define clusters ──
    system_msg = """You are a product analyst clustering user needs for a premium automotive brand's R&D team.

These are needs expressed by Australian premium SUV buyers ($55K-$85K AUD). Each need has: text, AI-assigned category, importance (critical/high/medium/low).

Create 20-30 topic clusters that:
1. Group shared underlying user desires (not surface categories)
2. Are specific and actionable for product planning
3. Cover all the needs shown

For each cluster, also provide 10-15 matching_keywords (lowercase words/phrases) that would appear in need texts belonging to this cluster. These will be used for automatic classification.

Return ONLY valid JSON (no markdown, no explanation):
{
  "clusters": [
    {
      "topic_label": "5-10 word English description",
      "primary_category": "one of the given category names",
      "description": "1-2 sentence explanation",
      "matching_keywords": ["keyword1", "keyword phrase 2", ...]
    }
  ]
}"""

    user_msg = f"""Below are sampled user needs from Australian premium SUV buyers.

Create 20-30 topic clusters with matching keywords for each.

{catalog_text}

Return JSON only."""

    print("Calling DeepSeek for cluster definition...")
    response = call_deepseek([{"role": "system", "content": system_msg},
                               {"role": "user", "content": user_msg}])
    result = extract_json(response)
    clusters = result.get("clusters", [])
    print(f"LLM defined {len(clusters)} clusters")

    if not clusters:
        print("ERROR: No clusters. Response:", response[:500])
        return 1

    # ── Local keyword matching for assignment ──
    # Pre-compute keyword sets for each cluster
    cluster_keywords = []
    for cl in clusters:
        kws = set()
        for kw in cl.get("matching_keywords", []):
            for token in tokenize(kw):
                kws.add(token)
        # Also add tokens from topic_label
        for token in tokenize(cl["topic_label"]):
            kws.add(token)
        cluster_keywords.append(kws)

    # Assign each need to the cluster with most keyword overlap
    assignments = {}
    unassigned = 0
    for n in all_needs:
        nid, txt, cat, feat, imp, sat = n
        need_tokens = tokenize(txt)
        best_cluster = None
        best_score = 0
        for i, kws in enumerate(cluster_keywords):
            overlap = len(need_tokens & kws)
            if overlap > best_score:
                best_score = overlap
                best_cluster = i + 1  # 1-based
        if best_score >= 1:
            assignments[nid] = best_cluster
        else:
            # Fallback: match by category
            for i, cl in enumerate(clusters):
                if cl.get("primary_category") == cat:
                    assignments[nid] = i + 1
                    break
            if nid not in assignments:
                unassigned += 1

    print(f"Keyword matching: {len(assignments)}/{len(all_needs)} assigned, {unassigned} unassigned")

    # ── Write to DB ──
    c.execute("DELETE FROM topic_clusters")

    # Build need counts and sentiments per cluster
    cluster_needs = {i+1: [] for i in range(len(clusters))}
    for nid, cid in assignments.items():
        cluster_needs[cid].append(nid)

    cluster_id_map = {}
    for i, cl in enumerate(clusters):
        temp_id = i + 1
        nids = cluster_needs[temp_id]
        need_count = len(nids)

        sentiments = {"positive": 0, "negative": 0, "neutral": 0, "mixed": 0}
        for nid in nids:
            for orig in all_needs:
                if orig[0] == nid:
                    sat = orig[5]
                    if sat in ("very_dissatisfied", "dissatisfied"):
                        sentiments["negative"] += 1
                    elif sat == "satisfied":
                        sentiments["positive"] += 1
                    else:
                        sentiments["neutral"] += 1
                    break

        c.execute("""INSERT INTO topic_clusters
            (topic_label, primary_category, description, need_count, sentiment_json, market, version, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 'au', '2.0', datetime('now'), datetime('now'))""",
            (cl["topic_label"], cl.get("primary_category", "tech_software"),
             cl.get("description", ""), need_count, json.dumps(sentiments)))
        cluster_id_map[temp_id] = c.lastrowid

    # Update need_statements.topic_cluster_id
    count_assigned = 0
    for nid, cid in assignments.items():
        new_cid = cluster_id_map.get(cid)
        if new_cid:
            c.execute("UPDATE need_statements SET topic_cluster_id = ? WHERE id = ?", (new_cid, nid))
            count_assigned += 1

    # Clear stale FK references
    c.execute("UPDATE need_statements SET topic_cluster_id = NULL WHERE topic_cluster_id NOT IN (SELECT id FROM topic_clusters)")

    conn.commit()

    # ── Report ──
    c.execute("SELECT COUNT(*) FROM topic_clusters")
    nc = c.fetchone()[0]
    c.execute("""SELECT id, topic_label, need_count,
                 json_extract(sentiment_json, '$.positive') as pos,
                 json_extract(sentiment_json, '$.negative') as neg,
                 json_extract(sentiment_json, '$.neutral') as neu
                 FROM topic_clusters ORDER BY need_count DESC""")
    print(f"\n{'='*70}")
    print(f"Done. {nc} clusters, {count_assigned}/{len(all_needs)} needs assigned.")
    print(f"\nCluster breakdown:")
    print(f"{'ID':>3s}  {'Topic':<45s}  {'Needs':>5s}  +pos  -neg  ~neu")
    print("-" * 75)
    for row in c.fetchall():
        print(f"[{row[0]:2d}]  {row[1]:45s}  {row[2]:5d}  {row[3]:4d}  {row[4]:4d}  {row[5]:4d}")

    conn.close()
    return 0

if __name__ == "__main__":
    exit(main())
