"""Contract tests for /api/v2/* endpoints.

Validates:
  1. Every endpoint returns 200 and conforms to its Pydantic response_model.
  2. Data invariants (total_posts matches DB, clusters use slug, quality_flag filter, etc.).
  3. FTS search hit count matches direct DB query.
  4. Mock field sets (prototype-v7.html DataAdapter) ⊆ API response field sets.

Run:  python -m pytest web/test_contract.py -v
"""
import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Setup paths
WEB_DIR = Path(__file__).resolve().parent
PROJECT_DIR = WEB_DIR.parent

# Import app
import sys
sys.path.insert(0, str(WEB_DIR))
from app import app

client = TestClient(app)

# Direct DB connection for invariant checks
DB_PATH = PROJECT_DIR / "data" / "index.db"


def db_query(sql, params=()):
    """Direct DB query for invariant assertions."""
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    conn.close()
    return rows


# ============================================================
# 1. Overview
# ============================================================

class TestOverview:
    def test_status_200(self):
        r = client.get("/api/v2/overview?market=au")
        assert r.status_code == 200

    def test_response_shape(self):
        d = client.get("/api/v2/overview?market=au").json()
        assert "total_posts" in d
        assert "models_tracked" in d
        assert "platforms" in d
        assert "clusters" in d
        assert "tags" in d
        assert "top_brands" in d
        assert isinstance(d["total_posts"], int)
        assert isinstance(d["models_tracked"], int)
        assert isinstance(d["platforms"], list)
        assert isinstance(d["tags"], list)
        assert isinstance(d["top_brands"], list)

    def test_total_posts_invariant(self):
        """total_posts must equal DB COUNT WHERE quality_flag='normal'."""
        api = client.get("/api/v2/overview?market=au").json()
        db = db_query("SELECT COUNT(*) AS c FROM content_units WHERE quality_flag='normal' AND market='au'")
        assert api["total_posts"] == db[0]["c"]

    def test_models_tracked_invariant(self):
        """models_tracked = distinct models with >=20 mentions."""
        api = client.get("/api/v2/overview?market=au").json()
        db = db_query("""
            SELECT COUNT(*) AS c FROM (
                SELECT model_key FROM content_mentions cm
                JOIN content_units cu ON cu.id = cm.content_unit_id
                WHERE cu.quality_flag='normal' AND cu.market='au'
                GROUP BY cm.model_key HAVING COUNT(*) >= 20
            )
        """)
        assert api["models_tracked"] == db[0]["c"]

    def test_platforms_are_strings(self):
        d = client.get("/api/v2/overview?market=au").json()
        for p in d["platforms"]:
            assert isinstance(p, str), f"Platform should be string, got {type(p)}"

    def test_tag_sentiment_shape(self):
        d = client.get("/api/v2/overview?market=au").json()
        for t in d["tags"]:
            assert "tag" in t
            assert "positive" in t
            assert "negative" in t
            assert "neutral" in t
            assert "mixed" in t

    def test_top_brands_shape(self):
        d = client.get("/api/v2/overview?market=au").json()
        for b in d["top_brands"]:
            assert "model" in b
            assert "cnt" in b

    def test_th_returns_empty(self):
        d = client.get("/api/v2/overview?market=th").json()
        assert d["total_posts"] == 0
        assert d["clusters"] == 0


# ============================================================
# 2. Clusters
# ============================================================

class TestClusters:
    def test_status_200(self):
        r = client.get("/api/v2/clusters?market=au")
        assert r.status_code == 200

    def test_33_clusters(self):
        d = client.get("/api/v2/clusters?market=au").json()
        assert len(d["clusters"]) == 33

    def test_cluster_has_slug(self):
        """Every cluster must have a non-empty slug (V2.2 stable key)."""
        d = client.get("/api/v2/clusters?market=au").json()
        for c in d["clusters"]:
            assert c["slug"], f"Cluster {c['id']} missing slug"
            assert isinstance(c["slug"], str)

    def test_cluster_fields_complete(self):
        """Each cluster must have all derived fields (mock shape match)."""
        d = client.get("/api/v2/clusters?market=au").json()
        required = [
            "id", "slug", "topic_label", "primary_category", "need_count",
            "sentiment", "satisfaction", "importance_avg", "trend",
            "description", "top_features", "top_brands",
        ]
        for c in d["clusters"]:
            for field in required:
                assert field in c, f"Cluster {c.get('slug', '?')} missing field '{field}'"

    def test_sentiment_4_dims(self):
        d = client.get("/api/v2/clusters?market=au").json()
        for c in d["clusters"]:
            s = c["sentiment"]
            assert all(k in s for k in ["positive", "negative", "neutral", "mixed"])

    def test_satisfaction_3_dims(self):
        d = client.get("/api/v2/clusters?market=au").json()
        for c in d["clusters"]:
            s = c["satisfaction"]
            assert all(k in s for k in ["dissatisfied", "neutral", "satisfied"])
            # Satisfaction should be percentages (0-100)
            total = s["dissatisfied"] + s["neutral"] + s["satisfied"]
            assert 95 <= total <= 105, f"Satisfaction percentages out of range: {total}"

    def test_importance_avg_valid(self):
        d = client.get("/api/v2/clusters?market=au").json()
        valid = {"critical", "high", "medium", "low"}
        for c in d["clusters"]:
            assert c["importance_avg"] in valid, f"Invalid importance: {c['importance_avg']}"

    def test_need_count_is_live(self):
        """need_count must be live COUNT, not stale denormalized column."""
        d = client.get("/api/v2/clusters?market=au").json()
        for c in d["clusters"]:
            db = db_query(
                "SELECT COUNT(*) AS c FROM need_statements WHERE topic_cluster_id=?",
                (c["id"],),
            )
            assert c["need_count"] == db[0]["c"], f"Cluster {c['slug']}: need_count mismatch"


# ============================================================
# 3. Cluster Detail
# ============================================================

class TestClusterDetail:
    def test_status_200(self):
        r = client.get("/api/v2/clusters/competitive_fair_pricing")
        assert r.status_code == 200

    def test_404_unknown_slug(self):
        r = client.get("/api/v2/clusters/nonexistent_slug")
        assert r.status_code == 404

    def test_has_post_sentiment(self):
        d = client.get("/api/v2/clusters/competitive_fair_pricing").json()
        assert "post_sentiment" in d
        ps = d["post_sentiment"]
        assert all(k in ps for k in ["positive", "negative", "neutral", "mixed"])

    def test_has_top_needs(self):
        d = client.get("/api/v2/clusters/competitive_fair_pricing").json()
        assert "top_needs" in d
        assert isinstance(d["top_needs"], list)
        if d["top_needs"]:
            n = d["top_needs"][0]
            assert "id" in n
            assert "text" in n


# ============================================================
# 4. Cluster Quotes
# ============================================================

class TestClusterQuotes:
    def test_status_200(self):
        r = client.get("/api/v2/clusters/competitive_fair_pricing/quotes?page=1&size=5")
        assert r.status_code == 200

    def test_pagination(self):
        d = client.get("/api/v2/clusters/competitive_fair_pricing/quotes?page=1&size=5").json()
        assert d["page"] == 1
        assert d["page_size"] == 5
        assert d["total"] > 0
        assert len(d["items"]) <= 5

    def test_404_unknown_slug(self):
        r = client.get("/api/v2/clusters/nonexistent/quotes")
        assert r.status_code == 404

    def test_quote_shape(self):
        d = client.get("/api/v2/clusters/competitive_fair_pricing/quotes?page=1&size=3").json()
        if d["items"]:
            q = d["items"][0]
            assert "id" in q
            assert "text" in q
            assert "cluster_ids" in q
            assert "tags" in q
            assert "source_platform" in q
            assert "signal_score" in q
            assert "date" in q


# ============================================================
# 5. Quotes (main Quote Bank)
# ============================================================

class TestQuotes:
    def test_status_200(self):
        r = client.get("/api/v2/quotes?page=1&size=5")
        assert r.status_code == 200

    def test_total_matches_db(self):
        """Total quotes = total need_statements for normal quality AU posts."""
        d = client.get("/api/v2/quotes?page=1&size=1").json()
        db = db_query("""
            SELECT COUNT(*) AS c
            FROM need_statements ns
            JOIN content_units cu ON cu.id = ns.content_unit_id
            WHERE cu.quality_flag='normal' AND cu.market='au'
        """)
        assert d["total"] == db[0]["c"]

    def test_no_low_quality_content(self):
        """Returned quotes must not include deleted/too_short content."""
        d = client.get("/api/v2/quotes?page=1&size=20").json()
        for q in d["items"]:
            # Verify the content_unit is quality_flag='normal'
            db = db_query(
                "SELECT quality_flag FROM content_units WHERE id = (SELECT content_unit_id FROM need_statements WHERE id=?)",
                (q["id"],),
            )
            if db:
                assert db[0]["quality_flag"] == "normal", f"Quote {q['id']} has quality_flag={db[0]['quality_flag']}"

    def test_fts_search(self):
        """FTS search should return relevant results."""
        d = client.get("/api/v2/quotes?q=hud&size=5").json()
        assert d["total"] > 0

    def test_fts_search_count_matches_db(self):
        """FTS hit count must match direct FTS+quality_flag query."""
        api = client.get("/api/v2/quotes?q=hud&size=1").json()
        db = db_query("""
            SELECT COUNT(DISTINCT ns.id) AS c
            FROM need_statements ns
            JOIN content_units cu ON cu.id = ns.content_unit_id
            JOIN content_fts ON content_fts.rowid = cu.rowid
            WHERE content_fts MATCH 'hud' AND cu.quality_flag='normal' AND cu.market='au'
        """)
        assert api["total"] == db[0]["c"]

    def test_cluster_filter(self):
        d = client.get("/api/v2/quotes?cluster_slugs=competitive_fair_pricing&size=5").json()
        assert d["total"] > 0
        for q in d["items"]:
            assert "competitive_fair_pricing" in q["cluster_ids"]

    def test_tag_filter(self):
        d = client.get("/api/v2/quotes?tag=price_value&size=5").json()
        assert d["total"] > 0

    def test_brand_filter(self):
        d = client.get("/api/v2/quotes?brand=Tesla_Model_Y&size=5").json()
        assert d["total"] > 0

    def test_platform_filter(self):
        d = client.get("/api/v2/quotes?platform=Whirlpool&size=5").json()
        assert d["total"] > 0
        for q in d["items"]:
            assert q["source_platform"] == "Whirlpool"

    def test_quote_has_tags(self):
        """Each quote should have tags from content_topics."""
        d = client.get("/api/v2/quotes?page=1&size=5").json()
        has_tags = any(len(q["tags"]) > 0 for q in d["items"])
        assert has_tags, "At least some quotes should have tags"

    def test_quote_has_cluster_slug(self):
        """cluster_ids should contain slugs, not numeric IDs."""
        d = client.get("/api/v2/quotes?page=1&size=5").json()
        for q in d["items"]:
            for cid in q["cluster_ids"]:
                assert isinstance(cid, str), f"cluster_ids should be slugs (str), got {type(cid)}"
                assert cid, "cluster slug should not be empty"


# ============================================================
# 6. Painpoints
# ============================================================

class TestPainPoints:
    def test_status_200(self):
        r = client.get("/api/v2/painpoints?market=au")
        assert r.status_code == 200

    def test_granularity_cluster(self):
        d = client.get("/api/v2/painpoints?market=au").json()
        assert d["granularity"] == "cluster+feature"

    def test_sorted_by_pain_desc(self):
        d = client.get("/api/v2/painpoints?market=au").json()
        pains = [p["pain"] for p in d["items"]]
        assert pains == sorted(pains, reverse=True), "Painpoints should be sorted by pain DESC"

    def test_pain_shape(self):
        d = client.get("/api/v2/painpoints?market=au").json()
        for p in d["items"]:
            assert "slug" in p
            assert "topic_label" in p
            assert "need_count" in p
            assert "neg_pct" in p
            assert "pain" in p
            assert "importance_avg" in p
            assert "features" in p
            assert 0 <= p["neg_pct"] <= 100

    def test_has_feature_level_pain(self):
        d = client.get("/api/v2/painpoints?market=au").json()
        feature_rows = [f for p in d["items"] for f in p["features"]]
        assert feature_rows, "Expected Phase 2 feature-level pain rows"
        sample = feature_rows[0]
        required = [
            "canonical_key", "display_name", "category", "pain_score",
            "discussion_count", "negative_ratio", "avg_importance",
        ]
        for field in required:
            assert field in sample
        assert 0 <= sample["negative_ratio"] <= 1
        assert 0 <= sample["pain_score"] <= 100

    def test_feature_summary_populated(self):
        db = db_query("SELECT COUNT(*) AS c FROM feature_discussion_summary")
        assert db[0]["c"] > 0

    def test_canonical_feature_coverage(self):
        db = db_query("""
            SELECT
                SUM(CASE WHEN canonical_feature IS NOT NULL THEN 1 ELSE 0 END) AS mapped,
                COUNT(*) AS total
            FROM need_statements
            WHERE affected_feature IS NOT NULL AND trim(affected_feature) != ''
        """)
        coverage = db[0]["mapped"] / db[0]["total"]
        assert coverage >= 0.30


# ============================================================
# 7. Brand Profile
# ============================================================

class TestBrandProfile:
    def test_status_200(self):
        r = client.get("/api/v2/brands/Tesla_Model_Y/profile")
        assert r.status_code == 200

    def test_is_preset(self):
        d = client.get("/api/v2/brands/Tesla_Model_Y/profile").json()
        assert d["is_preset"] is True
        assert "tag_source" in d
        assert "data" in d


# ============================================================
# 8. Vehicles
# ============================================================

class TestVehicles:
    def test_status_200(self):
        r = client.get("/api/v2/vehicles?market=au")
        assert r.status_code == 200

    def test_vehicles_has_models(self):
        d = client.get("/api/v2/vehicles?market=au").json()
        # Returns all tracked models from content_mentions (≥1 mention), not just specs
        assert len(d["vehicles"]) > 50  # 70 models with ≥20 mentions, many more with ≥1

    def test_vehicle_shape(self):
        d = client.get("/api/v2/vehicles?market=au").json()
        for v in d["vehicles"]:
            assert "canonical" in v
            assert "brand" in v
            assert "display" in v
            assert "variants" in v
            assert isinstance(v["variants"], list)
            assert "mention_count" in v
            assert "has_specs" in v
            for vt in v["variants"]:
                assert "name" in vt
                assert "has" in vt
                assert "miss" in vt

    def test_known_spec_included(self):
        d = client.get("/api/v2/vehicles?market=au").json()
        canons = [v["canonical"] for v in d["vehicles"]]
        assert "Tesla_Model_Y" in canons
        assert "Zeekr_7X" in canons

    def test_th_empty(self):
        d = client.get("/api/v2/vehicles?market=th").json()
        assert len(d["vehicles"]) == 0


# ============================================================
# 9. Brand-Cluster Matrix
# ============================================================

class TestBrandClusterMatrix:
    def test_status_200(self):
        r = client.get("/api/v2/brand-cluster-matrix?market=au")
        assert r.status_code == 200

    def test_matrix_shape(self):
        d = client.get("/api/v2/brand-cluster-matrix?market=au").json()
        assert "matrix" in d
        assert isinstance(d["matrix"], list)
        if d["matrix"]:
            cell = d["matrix"][0]
            assert "brand" in cell
            assert "cluster_slug" in cell
            assert "cluster_label" in cell
            assert "sentiment" in cell
            s = cell["sentiment"]
            assert all(k in s for k in ["positive", "negative", "neutral", "mixed"])

    def test_no_empty_cells(self):
        """Each cell should have at least some sentiment count (HAVING >= 3)."""
        d = client.get("/api/v2/brand-cluster-matrix?market=au").json()
        for cell in d["matrix"]:
            total = sum(cell["sentiment"].values())
            assert total >= 3, f"Cell {cell['brand']}×{cell['cluster_slug']} has only {total} posts"


# ============================================================
# 10. Market Lens
# ============================================================

class TestMarketLens:
    def test_status_200(self):
        r = client.get("/api/v2/market-lens?market=au")
        assert r.status_code == 200

    def test_conditions_present(self):
        d = client.get("/api/v2/market-lens?market=au").json()
        conds = d["data"]["conditions"]
        expected = ["extreme_heat", "coarse_chip_roads", "towing", "long_distance_touring"]
        for key in expected:
            assert key in conds, f"Missing condition: {key}"

    def test_services_present(self):
        d = client.get("/api/v2/market-lens?market=au").json()
        svcs = d["data"]["services"]
        assert "buying" in svcs
        assert "after_sales" in svcs

    def test_clusters_resolved(self):
        """Each condition/service should have resolved cluster objects."""
        d = client.get("/api/v2/market-lens?market=au").json()
        for key, cond in d["data"]["conditions"].items():
            assert "clusters" in cond
            for c in cond["clusters"]:
                assert "slug" in c
                assert "topic_label" in c
                assert "need_count" in c

    def test_th_empty(self):
        d = client.get("/api/v2/market-lens?market=th").json()
        assert d["data"]["conditions"] == {}
        assert d["data"]["services"] == {}


# ============================================================
# Health + Chat
# ============================================================

class TestMisc:
    def test_health(self):
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

    def test_root_returns_html(self):
        r = client.get("/")
        assert r.status_code == 200
        assert "text/html" in r.headers["content-type"]
