"""Merge #27 and #55, re-split into ADAS/自动驾驶 and 基本车辆自动化."""
import sqlite3, json, os, urllib.request, urllib.error, time

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.db")
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = "deepseek-chat"

BATCH_SIZE = 500

def call_deepseek(messages):
    url = DEEPSEEK_BASE_URL.rstrip('/') + '/v1/chat/completions'
    body = json.dumps({"model": DEEPSEEK_MODEL, "messages": messages,
                       "temperature": 0.0, "max_tokens": 8000}).encode('utf-8')
    req = urllib.request.Request(url, data=body, headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {DEEPSEEK_API_KEY}"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                return json.loads(resp.read().decode('utf-8'))["choices"][0]["message"]["content"]
        except Exception as e:
            if attempt < 2: time.sleep(10)
            else: raise

def extract_json(text):
    text = text.strip()
    if text.startswith("```"):
        lines = text.split('\n'); text = '\n'.join(lines[1:])
        if text.endswith("```"): text = text[:-3].strip()
    return json.loads(text)

def main():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    # Get all needs from #27 and #55
    c.execute("""SELECT id, need_text, need_category, affected_feature, importance, satisfaction
                 FROM need_statements WHERE topic_cluster_id IN (27, 55)""")
    needs = [(r[0], r[1], r[2], r[3] or "", r[4], r[5]) for r in c.fetchall()]
    total = len(needs)
    print(f"Merged {total} needs from #27 and #55")

    # Label definitions for the 2 new clusters
    system_msg = """Classify each user need into ONE of these two clusters:

CLUSTER A — ADAS and autonomous driving features:
Advanced driver assistance systems including: adaptive cruise control (ACC/TACC), lane keeping/lane centering, FSD (Full Self-Driving), Autopilot, collision avoidance, automatic emergency braking (AEB), speed sign recognition, speed limit detection, blind spot monitoring, pedestrian detection, cross-traffic alert, driver monitoring, Autosteer, summon, remote park. Any system that senses the environment and assists or automates driving.

CLUSTER B — Basic vehicle automation and hardware:
Non-ADAS vehicle functions including: automatic wipers/rain sensors, automatic headlights/high beams, power door handles/buttons, charge port door/lock, tow mode, park assist sensors (ultrasonic), mirrors (auto-dimming/folding), windows, horn, basic cruise control (non-adaptive), key fob, physical controls/buttons/stalks.

Rule: if the need involves the car SENSING the road environment and making driving decisions → CLUSTER A. If it's about basic hardware automation or convenience → CLUSTER B.

Return ONLY: {"assignments": [{"nid": <need_id>, "cluster": "A"}, ...]}"""

    assignments = {}
    total_batches = (total + BATCH_SIZE - 1) // BATCH_SIZE

    for batch_start, batch_num in [(i, i//BATCH_SIZE+1) for i in range(0, total, BATCH_SIZE)]:
        batch = needs[batch_start:batch_start + BATCH_SIZE]
        needs_text = "\n".join([f"N{nid} [{cat}] feat={feat} | {txt[:150]}"
                                for nid, txt, cat, feat, _, _ in batch])

        try:
            resp = call_deepseek([
                {"role": "system", "content": system_msg},
                {"role": "user", "content": f"Classify each need as A or B:\n\n{needs_text}"}
            ])
            for a in extract_json(resp).get("assignments", []):
                if a.get("nid") and a.get("cluster") in ("A", "B"):
                    assignments[a["nid"]] = a["cluster"]
            print(f"  Batch {batch_num}/{total_batches}: {len(assignments)}/{total}")
        except Exception as e:
            print(f"  Batch {batch_num} ERROR: {str(e)[:100]}")

        time.sleep(0.5)

    print(f"Assigned: {len(assignments)}/{total}")
    count_a = sum(1 for v in assignments.values() if v == "A")
    count_b = sum(1 for v in assignments.values() if v == "B")
    print(f"  Cluster A (ADAS): {count_a}")
    print(f"  Cluster B (Basic): {count_b}")

    # Replace #27 and #55 with two new clusters
    c.execute("DELETE FROM topic_clusters WHERE id IN (27, 55)")

    # Insert new clusters
    new_a_id = 27  # reuse
    new_b_id = 55  # reuse
    c.execute("""INSERT INTO topic_clusters (id, topic_label, primary_category, description, need_count, sentiment_json, market, version, created_at, updated_at)
                 VALUES (?, 'ADAS and autonomous driving features', 'tech_software',
                 'Advanced driver assistance: FSD, Autopilot, ACC, lane keeping, speed sign recognition, collision avoidance, AEB, blind spot monitoring.', 0, '{}', 'au', '2.3', datetime('now'), datetime('now'))""", (new_a_id,))
    c.execute("""INSERT INTO topic_clusters (id, topic_label, primary_category, description, need_count, sentiment_json, market, version, created_at, updated_at)
                 VALUES (?, 'Basic vehicle automation and hardware', 'tech_software',
                 'Non-ADAS vehicle functions: auto wipers, auto headlights, power doors, charge port, tow mode, park sensors, mirrors, key fob.', 0, '{}', 'au', '2.3', datetime('now'), datetime('now'))""", (new_b_id,))

    # Update need_statements
    sens_a = {"positive": 0, "negative": 0, "neutral": 0}
    sens_b = {"positive": 0, "negative": 0, "neutral": 0}
    cnt_a = cnt_b = 0

    for nid, cluster in assignments.items():
        new_id = new_a_id if cluster == "A" else new_b_id
        c.execute("UPDATE need_statements SET topic_cluster_id = ? WHERE id = ?", (new_id, nid))
        # Find satisfaction
        for n in needs:
            if n[0] == nid:
                sat = n[5]
                target = sens_a if cluster == "A" else sens_b
                if sat in ("very_dissatisfied", "dissatisfied"):
                    target["negative"] += 1
                elif sat == "satisfied":
                    target["positive"] += 1
                else:
                    target["neutral"] += 1
                break
        if cluster == "A": cnt_a += 1
        else: cnt_b += 1

    c.execute("UPDATE topic_clusters SET need_count = ?, sentiment_json = ?, updated_at = datetime('now') WHERE id = ?",
              (cnt_a, json.dumps(sens_a), new_a_id))
    c.execute("UPDATE topic_clusters SET need_count = ?, sentiment_json = ?, updated_at = datetime('now') WHERE id = ?",
              (cnt_b, json.dumps(sens_b), new_b_id))

    conn.commit()

    print(f"\nDone. New clusters:")
    print(f"  [27] ADAS and autonomous driving: {cnt_a} needs, +{sens_a['positive']}/-{sens_a['negative']}")
    print(f"  [55] Basic vehicle automation:   {cnt_b} needs, +{sens_b['positive']}/-{sens_b['negative']}")

    # Also reassign clearly misclassified infotainment needs from old #55 to proper clusters
    c.execute("""SELECT id, need_text FROM need_statements
                 WHERE topic_cluster_id = 55
                 AND (need_text LIKE '%Spotify%' OR need_text LIKE '%music play%'
                      OR need_text LIKE '%infotain%' OR need_text LIKE '%screen%'
                      OR need_text LIKE '%wireless charg%' OR need_text LIKE '%app%')""")
    stray = [(r[0], r[1]) for r in c.fetchall()]
    if stray:
        print(f"\n  Note: {len(stray)} needs in #55 look like infotainment (Spotify/music/screen). Manual review recommended.")
        for nid, txt in stray[:5]:
            print(f"    N{nid}: {txt[:120]}")

    conn.close()
    return 0

if __name__ == "__main__":
    exit(main())
