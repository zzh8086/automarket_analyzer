"""C-6 Stability Test: 3-round clustering with different random seeds, compare overlap."""
import sqlite3, json, os, random, re, time, urllib.request, urllib.error

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.db")
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = "deepseek-chat"

SAMPLE_PER_CATEGORY = 30
MAX_CATEGORIES = 18
SEEDS = [42, 123, 456]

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
            with urllib.request.urlopen(req, timeout=120) as resp:
                result = json.loads(resp.read().decode('utf-8'))
                return result["choices"][0]["message"]["content"]
        except Exception as e:
            if attempt < 2:
                print(f"  Retry {attempt+1}: {str(e)[:80]}")
                time.sleep(10)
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

def build_catalog(all_needs, seed):
    """Sample needs per category and build catalog text."""
    random.seed(seed)
    by_category = {}
    for n in all_needs:
        by_category.setdefault(n[2], []).append(n)
    top_cats = sorted(by_category, key=lambda c: len(by_category[c]), reverse=True)[:MAX_CATEGORIES]

    catalog_lines = []
    for cat in top_cats:
        needs = by_category[cat]
        random.shuffle(needs)
        sample = needs[:SAMPLE_PER_CATEGORY]
        catalog_lines.append(f"\n## {cat} ({len(needs)} total, {len(sample)} sampled)")
        for n in sample:
            catalog_lines.append(f"- [{n[4]}] {n[1]}")
    return "\n".join(catalog_lines)

def cluster_round(all_needs, seed, round_label):
    """Run one clustering round and return cluster definitions."""
    catalog = build_catalog(all_needs, seed)
    print(f"\n{'='*60}")
    print(f"Round {round_label} (seed={seed}): {len(catalog)} chars")
    print(f"{'='*60}")

    system_msg = """You are a product analyst clustering user needs for a premium automotive brand's R&D team.
These are needs expressed by Australian premium SUV buyers ($55K-$85K AUD).

Create 20-30 topic clusters. For each cluster provide:
- topic_label: 5-10 word English description
- primary_category: one of the given category names
- description: 1-2 sentence explanation

Return ONLY valid JSON: {"clusters": [{...}]}"""

    response = call_deepseek([
        {"role": "system", "content": system_msg},
        {"role": "user", "content": f"Below are sampled user needs. Create 20-30 topic clusters.\n\n{catalog}\n\nReturn JSON only."}
    ])
    result = extract_json(response)
    clusters = result.get("clusters", [])
    print(f"  → {len(clusters)} clusters defined")
    for i, cl in enumerate(clusters):
        print(f"     [{i+1:2d}] {cl['topic_label'][:60]}")
    return clusters

def compare_rounds(clusters_a, clusters_b, label_a, label_b):
    """Use LLM to match clusters between two rounds and report overlap."""
    a_desc = "\n".join([f"A{i+1}. {cl['topic_label']} | {cl.get('primary_category','')} | {cl.get('description','')[:100]}"
                         for i, cl in enumerate(clusters_a)])
    b_desc = "\n".join([f"B{i+1}. {cl['topic_label']} | {cl.get('primary_category','')} | {cl.get('description','')[:100]}"
                         for i, cl in enumerate(clusters_b)])

    system_msg = """You are comparing two independent clustering results on the same dataset.
For each cluster in Set A, find the best matching cluster in Set B.
A match means they describe substantially the SAME user need topic (not just same category).

Return JSON: {
  "matches": [{"a_id": "A1", "b_id": "B3", "confidence": "high|medium", "note": "brief reason"}],
  "unmatched_a": ["A5", "A12"],
  "unmatched_b": ["B7"],
  "overall_stability": "high|medium|low",
  "stability_note": "1-2 sentence summary"
}"""

    user_msg = f"""Compare these two clustering results:

Set {label_a} ({len(clusters_a)} clusters):
{a_desc}

Set {label_b} ({len(clusters_b)} clusters):
{b_desc}

Find matching clusters and assess stability."""
    print(f"\nComparing {label_a} vs {label_b}...")
    response = call_deepseek([{"role": "system", "content": system_msg},
                               {"role": "user", "content": user_msg}], max_tokens=4000)
    return extract_json(response)

def main():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""SELECT ns.id, ns.need_text, ns.need_category, ns.affected_feature,
                        ns.importance, ns.satisfaction
                 FROM need_statements ns ORDER BY ns.need_category, random()""")
    all_needs = [(nid, txt, cat, feat, imp, sat) for nid, txt, cat, feat, imp, sat in c.fetchall()]
    conn.close()
    print(f"Total needs: {len(all_needs)}")

    # Run 3 rounds
    rounds = {}
    for seed in SEEDS:
        label = f"R{SEEDS.index(seed)+1}(seed={seed})"
        rounds[label] = cluster_round(all_needs, seed, label)
        time.sleep(2)

    # Pairwise comparisons
    labels = list(rounds.keys())
    comparisons = []
    for i in range(len(labels)):
        for j in range(i+1, len(labels)):
            result = compare_rounds(rounds[labels[i]], rounds[labels[j]], labels[i], labels[j])
            comparisons.append((labels[i], labels[j], result))
            print(f"\n  {labels[i]} vs {labels[j]}:")
            print(f"    Stability: {result.get('overall_stability', '?')}")
            print(f"    Matches: {len(result.get('matches', []))}")
            print(f"    Unmatched A: {result.get('unmatched_a', [])}")
            print(f"    Unmatched B: {result.get('unmatched_b', [])}")
            print(f"    Note: {result.get('stability_note', '?')}")
            time.sleep(2)

    # Final summary
    print(f"\n{'='*60}")
    print("STABILITY TEST SUMMARY")
    print(f"{'='*60}")
    for la, lb, comp in comparisons:
        stability = comp.get('overall_stability', '?')
        n_match = len(comp.get('matches', []))
        n_unmatch_a = len(comp.get('unmatched_a', []))
        n_unmatch_b = len(comp.get('unmatched_b', []))
        print(f"  {la} vs {lb}: stability={stability}, {n_match} matches, "
              f"unmatched: A={n_unmatch_a} B={n_unmatch_b}")

    overall = all(c.get('overall_stability') == 'high' for _, _, c in comparisons)
    print(f"\nOverall: {'PASS - 30 samples per category is sufficient' if overall else 'CAUTION - consider increasing sample size or using LLM-based assignment'}")

if __name__ == "__main__":
    exit(main())
