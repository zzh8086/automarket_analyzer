"""Reclassify #27+#55 needs into ADAS vs Basic automation, fix all counts."""
import sqlite3, json, os, time, urllib.request, urllib.error

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.db")
KEY = os.environ.get("DEEPSEEK_API_KEY", "")
URL = "https://api.deepseek.com/v1/chat/completions"

def call_deepseek(messages):
    body = json.dumps({"model": "deepseek-chat", "messages": messages,
                       "temperature": 0.0, "max_tokens": 8000}).encode()
    req = urllib.request.Request(URL, data=body, headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {KEY}"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read())["choices"][0]["message"]["content"]
        except Exception as e:
            if attempt < 2: time.sleep(10)
            else: raise

def extract_json(text):
    t = text.strip()
    if t.startswith("```"):
        lines = t.split("\n")
        t = "\n".join(lines[1:])
        if t.endswith("```"):
            t = t[:-3].strip()
    return json.loads(t)

def recalc_cluster(c, cid):
    c.execute("SELECT satisfaction, COUNT(*) FROM need_statements WHERE topic_cluster_id = ? GROUP BY satisfaction", (cid,))
    rows = c.fetchall()
    s = {"positive": 0, "negative": 0, "neutral": 0}
    tot = 0
    for sat, cnt in rows:
        tot += cnt
        if sat in ("very_dissatisfied", "dissatisfied"):
            s["negative"] += cnt
        elif sat == "satisfied":
            s["positive"] += cnt
        else:
            s["neutral"] += cnt
    c.execute("UPDATE topic_clusters SET need_count=?, sentiment_json=?, updated_at=datetime('now') WHERE id=?",
              (tot, json.dumps(s), cid))
    return tot, s

def main():
    conn = sqlite3.connect(DB)
    c = conn.cursor()

    c.execute("""SELECT id, need_text, need_category, affected_feature, importance, satisfaction
                 FROM need_statements WHERE topic_cluster_id IN (27, 55)""")
    needs = [(r[0], r[1], r[2], r[3] or "", r[4], r[5]) for r in c.fetchall()]
    print(f"Fetched {len(needs)} needs from #27 and #55")

    system_msg = """Classify each user need into ONE of these two clusters:

A = ADAS and autonomous driving: FSD, Autopilot, TACC/ACC, lane keeping, collision avoidance, AEB, speed sign recognition, speed limit detection, blind spot monitoring, pedestrian detection, cross-traffic alert, Autosteer, summon, remote park. Any system that senses road environment and assists/automates driving.

B = Basic vehicle automation and hardware: auto wipers/rain sensors, auto headlights/high beams, power door handles, charge port, tow mode, ultrasonic park sensors, auto-dimming mirrors, key fob, physical controls/buttons/stalks, windows, horn.

Return ONLY: {"assignments": [{"nid": <int>, "cluster": "A"}, ...]}"""

    assignments = {}
    BATCH = 500
    total_batches = (len(needs) + BATCH - 1) // BATCH
    for bs in range(0, len(needs), BATCH):
        batch = needs[bs:bs+BATCH]
        text = "\n".join([f"N{nid} [{cat}] {txt[:150]}" for nid, txt, cat, feat, imp, sat in batch])
        resp = call_deepseek([
            {"role": "system", "content": system_msg},
            {"role": "user", "content": f"Classify:\n\n{text}"}
        ])
        for a in extract_json(resp).get("assignments", []):
            if a.get("nid") and a.get("cluster") in ("A", "B"):
                assignments[a["nid"]] = a["cluster"]
        print(f"  Batch {bs//BATCH+1}/{total_batches}: {len(assignments)}/{len(needs)}")
        time.sleep(0.3)

    ac = sum(1 for v in assignments.values() if v == "A")
    bc = sum(1 for v in assignments.values() if v == "B")
    print(f"Done: A(ADAS)={ac}, B(Basic)={bc}")

    # Update need_statements
    for nid, cl in assignments.items():
        new_id = 27 if cl == "A" else 55
        c.execute("UPDATE need_statements SET topic_cluster_id = ? WHERE id = ?", (new_id, nid))

    # Recalculate #27 and #55
    for cid in (27, 55):
        tot, s = recalc_cluster(c, cid)
        c.execute("SELECT topic_label FROM topic_clusters WHERE id=?", (cid,))
        label = c.fetchone()[0]
        print(f"[{cid}] {label}: {tot} needs, +{s['positive']}/-{s['negative']}/~{s['neutral']}")

    # Fix stray infotainment needs in #55 -> #57 or #58
    c.execute("""SELECT id, need_text FROM need_statements WHERE topic_cluster_id = 55
                 AND (need_text LIKE '%Spotify%' OR need_text LIKE '%music play%'
                      OR need_text LIKE '%infotain%' OR need_text LIKE '%wireless charg%'
                      OR need_text LIKE '%Apple Music%' OR need_text LIKE '%YouTube%'
                      OR need_text LIKE '%Bluetooth%')""")
    stray = [(r[0], (r[1] or "").lower()) for r in c.fetchall()]
    print(f"\nStray infotainment needs in #55: {len(stray)}")
    for nid, txt in stray:
        if any(k in txt for k in ("spotify", "apple music", "youtube", "bluetooth", "stream", "connect", "wifi")):
            target = 57
        else:
            target = 58
        c.execute("UPDATE need_statements SET topic_cluster_id = ? WHERE id = ?", (target, nid))

    # Recalculate #57, #58
    for cid in (57, 58):
        tot, s = recalc_cluster(c, cid)
        c.execute("SELECT topic_label FROM topic_clusters WHERE id=?", (cid,))
        label = c.fetchone()[0]
        print(f"[{cid}] {label}: {tot} needs, +{s['positive']}/-{s['negative']}")

    conn.commit()
    conn.close()
    print("\nAll fixed.")
    return 0

if __name__ == "__main__":
    exit(main())
