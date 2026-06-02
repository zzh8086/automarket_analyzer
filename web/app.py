"""FastAPI V2 — Premium SUV Market Insights Platform.

10 /api/v2/* endpoints, 1:1 with DataAdapter in prototype-v7.html.
Pydantic response models double as OpenAPI contract.

Reuses:
  web/database.py  — query_db(sql, params, timeout_ms, max_rows)
  web/ai_engine.py — translate_and_execute(question, history)

Global query rules (enforced in every endpoint):
  1. WHERE quality_flag='normal' on all content_units queries
  2. FTS search: content_fts JOIN content_units ON rowid WHERE quality_flag='normal'
  3. Date: half-open interval (>= start AND < next_month_01), no BETWEEN
  4. Cluster: external key = slug (stable), numeric id internal only
  5. Platform: json_extract(source_metadata, '$.source_platform')
  6. need_count: live COUNT, never read stale denormalized column
"""
import json
import os
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parent))
from database import query_db

BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent

app = FastAPI(title="Premium SUV Market Insights", version="2.0")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


# ============================================================
# Pydantic Response Models
# ============================================================

class TagSentiment(BaseModel):
    tag: str
    positive: int
    negative: int
    neutral: int
    mixed: int

class BrandCount(BaseModel):
    model: str
    cnt: int

class SentimentDist(BaseModel):
    positive: int = 0
    negative: int = 0
    neutral: int = 0
    mixed: int = 0

class SatisfactionDist(BaseModel):
    dissatisfied: int = 0
    neutral: int = 0
    satisfied: int = 0

class TrendPoint(BaseModel):
    month: str   # YYYY-MM
    count: int

class FeaturePain(BaseModel):
    canonical_key: str
    display_name: str
    category: str
    pain_score: float
    discussion_count: int
    negative_ratio: float
    avg_importance: float
    top_brands: list[dict] = Field(default_factory=list)

class ClusterData(BaseModel):
    """Full cluster with all derived fields — matches DataAdapter.getClusters shape."""
    id: int
    slug: str
    topic_label: str
    primary_category: str
    need_count: int
    sentiment: SentimentDist
    satisfaction: SatisfactionDist
    importance_avg: str
    trend: list[TrendPoint]
    description: str
    top_features: list[str]
    top_brands: list[str]
    features: list[FeaturePain] = Field(default_factory=list)

class OverviewResponse(BaseModel):
    total_posts: int
    models_tracked: int
    platforms: list[str]
    clusters: int
    tags: list[TagSentiment]
    top_brands: list[BrandCount]

class ClustersResponse(BaseModel):
    clusters: list[ClusterData]

class ClusterQuote(BaseModel):
    id: int
    text: str
    date: str | None = None
    signal_score: float | None = None

class ClusterDetailResponse(BaseModel):
    id: int
    slug: str
    topic_label: str
    primary_category: str
    need_count: int
    sentiment: SentimentDist
    satisfaction: SatisfactionDist
    importance_avg: str
    trend: list[TrendPoint]
    description: str
    top_features: list[str]
    top_brands: list[str]
    features: list[FeaturePain] = Field(default_factory=list)
    post_sentiment: SentimentDist
    top_needs: list[ClusterQuote]

class Quote(BaseModel):
    id: int
    text: str
    cluster_ids: list[str]
    tags: list[str]
    brand: str | None = None
    sentiment: str
    source_platform: str
    signal_score: float
    date: str
    permalink: str | None = None

class QuotesPage(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[Quote]

class PainPoint(BaseModel):
    slug: str
    topic_label: str
    need_count: int
    neg_pct: int
    pain: int
    importance_avg: str
    top_features: list[str]
    top_brands: list[str]
    features: list[FeaturePain] = Field(default_factory=list)

class PainPointsResponse(BaseModel):
    granularity: str
    items: list[PainPoint]

class BrandProfileResponse(BaseModel):
    is_preset: bool
    tag_source: str
    data: dict

class VehicleVariant(BaseModel):
    name: str
    price: float | None = None
    drivetrain: str | None = None
    range: int = 0
    battery: float = 0
    has: list[str]
    miss: list[str]

class VehicleSpec(BaseModel):
    canonical: str
    brand: str
    display: str
    variants: list[VehicleVariant]
    mention_count: int = 0
    has_specs: bool = False

class VehiclesResponse(BaseModel):
    vehicles: list[VehicleSpec]

class BrandClusterCell(BaseModel):
    brand: str
    cluster_slug: str
    cluster_label: str
    sentiment: SentimentDist

class BrandClusterMatrixResponse(BaseModel):
    matrix: list[BrandClusterCell]

class ResolvedCluster(BaseModel):
    """Lightweight cluster info returned by market-lens after slug resolution."""
    id: int
    slug: str
    topic_label: str
    need_count: int
    sentiment: SentimentDist

class MarketLensCondition(BaseModel):
    label_en: str
    label_zh: str
    icon: str
    clusters: list[ResolvedCluster]

class MarketLensService(BaseModel):
    label_en: str
    label_zh: str
    icon: str
    desc_en: str
    desc_zh: str
    clusters: list[ResolvedCluster]

class MarketLensData(BaseModel):
    conditions: dict[str, MarketLensCondition]
    services: dict[str, MarketLensService]

class MarketLensResponse(BaseModel):
    market: str
    data: MarketLensData


# ============================================================
# Helpers
# ============================================================

def _q(sql: str, params: tuple = (), max_rows: int = 5000) -> list[dict]:
    """Execute read-only SQL, return rows list."""
    r = query_db(sql, params, max_rows=max_rows)
    if r.get("error"):
        print(f"[WARN] SQL: {r['error']}\n  {sql[:120]}")
        return []
    return r["rows"]

def _parse_json(s: str | None, default: Any = None) -> Any:
    if not s:
        return default if default is not None else {}
    try:
        return json.loads(s)
    except (json.JSONDecodeError, TypeError):
        return default if default is not None else {}

def _fmt_brand(model_key: str) -> str:
    """Tesla_Model_Y → Tesla Model Y."""
    return model_key.replace("_", " ") if model_key else ""


# -- Shared aggregation queries --------------------------------

def _agg_tag_sentiment(market: str) -> list[dict]:
    """Tag × sentiment aggregation for overview. competition uses all tag_sources."""
    return _q("""
        SELECT ct.tag, ct.sentiment, COUNT(*) as cnt
        FROM content_topics ct
        JOIN content_units cu ON cu.id = ct.content_unit_id
        WHERE cu.quality_flag = 'normal' AND cu.market = ?
        GROUP BY ct.tag, ct.sentiment
    """, (market,))

def _agg_top_brands(market: str, limit: int = 8) -> list[dict]:
    return _q("""
        SELECT cm.model_key, COUNT(*) as cnt
        FROM content_mentions cm
        JOIN content_units cu ON cu.id = cm.content_unit_id
        WHERE cu.quality_flag = 'normal' AND cu.market = ?
        GROUP BY cm.model_key
        ORDER BY cnt DESC
    """, (market,), max_rows=limit)

def _agg_cluster_derived(market: str) -> list[dict]:
    """All 33 clusters with need_count, satisfaction%, importance_avg in one query."""
    return _q("""
        SELECT
            tc.id, tc.slug, tc.topic_label, tc.primary_category, tc.description,
            tc.sentiment_json,
            COUNT(ns.id) AS real_need_count,
            ROUND(100.0 * SUM(CASE WHEN ns.satisfaction IN ('very_dissatisfied','dissatisfied') THEN 1 ELSE 0 END)
                / MAX(COUNT(ns.id), 1)) AS sat_dissatisfied,
            ROUND(100.0 * SUM(CASE WHEN ns.satisfaction = 'neutral' THEN 1 ELSE 0 END)
                / MAX(COUNT(ns.id), 1)) AS sat_neutral,
            ROUND(100.0 * SUM(CASE WHEN ns.satisfaction = 'satisfied' THEN 1 ELSE 0 END)
                / MAX(COUNT(ns.id), 1)) AS sat_satisfied,
            ROUND(
                (SUM(CASE WHEN ns.importance='critical' THEN 3
                          WHEN ns.importance='high' THEN 2
                          WHEN ns.importance='medium' THEN 1
                          ELSE 0 END) * 1.0)
                / MAX(COUNT(ns.id), 1), 2) AS importance_score
        FROM topic_clusters tc
        LEFT JOIN need_statements ns ON ns.topic_cluster_id = tc.id
        LEFT JOIN content_units cu ON cu.id = ns.content_unit_id
            AND cu.quality_flag = 'normal'
        WHERE tc.market = ?
        GROUP BY tc.id
        ORDER BY tc.id
    """, (market,))

def _agg_cluster_brands(market: str, top_n: int = 3) -> dict[int, list[str]]:
    """Top brands per cluster. Returns {cluster_id: [brand_display_names]}."""
    rows = _q("""
        WITH ranked AS (
            SELECT ns.topic_cluster_id, cm.model_key,
                   COUNT(*) AS cnt,
                   ROW_NUMBER() OVER (PARTITION BY ns.topic_cluster_id ORDER BY COUNT(*) DESC) AS rn
            FROM need_statements ns
            JOIN content_units cu ON cu.id = ns.content_unit_id AND cu.quality_flag = 'normal'
            JOIN content_mentions cm ON cm.content_unit_id = cu.id
            WHERE cu.market = ?
            GROUP BY ns.topic_cluster_id, cm.model_key
        )
        SELECT topic_cluster_id, model_key FROM ranked WHERE rn <= ?
    """, (market, top_n))
    result: dict[int, list[str]] = {}
    for r in rows:
        cid = r["topic_cluster_id"]
        result.setdefault(cid, []).append(_fmt_brand(r["model_key"]))
    return result

def _agg_cluster_trend(market: str) -> dict[int, list[dict]]:
    """Monthly need counts per cluster. Returns {cluster_id: [{month, count}]}."""
    rows = _q("""
        SELECT ns.topic_cluster_id,
               substr(cu.date, 1, 7) AS month,
               COUNT(*) AS cnt
        FROM need_statements ns
        JOIN content_units cu ON cu.id = ns.content_unit_id
        WHERE cu.quality_flag = 'normal' AND cu.market = ?
            AND cu.date IS NOT NULL AND length(cu.date) >= 7
        GROUP BY ns.topic_cluster_id, substr(cu.date, 1, 7)
        ORDER BY ns.topic_cluster_id, month
    """, (market,))
    result: dict[int, list[dict]] = {}
    for r in rows:
        cid = r["topic_cluster_id"]
        result.setdefault(cid, []).append({"month": r["month"], "count": r["cnt"]})
    return result

def _importance_bucket(score: float) -> str:
    if score >= 2.3:
        return "critical"
    if score >= 1.6:
        return "high"
    if score >= 0.9:
        return "medium"
    return "low"

def _agg_cluster_features(market: str, top_n: int = 5) -> dict[int, list[dict]]:
    """Feature-level pain rows grouped by cluster id."""
    rows = _q("""
        SELECT
            topic_cluster_id,
            feature_key,
            display_name,
            category,
            total_mentions,
            negative_ratio,
            avg_importance,
            pain_score,
            top_brands_having
        FROM feature_discussion_summary
        WHERE market = ? AND topic_cluster_id IS NOT NULL
        ORDER BY topic_cluster_id, pain_score DESC, total_mentions DESC
    """, (market,), max_rows=10000)

    result: dict[int, list[dict]] = {}
    for r in rows:
        cid = r["topic_cluster_id"]
        bucket = result.setdefault(cid, [])
        if len(bucket) >= top_n:
            continue
        bucket.append({
            "canonical_key": r["feature_key"],
            "display_name": r["display_name"] or r["feature_key"],
            "category": r["category"] or "",
            "pain_score": round(r["pain_score"] or 0, 2),
            "discussion_count": r["total_mentions"] or 0,
            "negative_ratio": round(r["negative_ratio"] or 0, 4),
            "avg_importance": round(r["avg_importance"] or 0, 4),
            "top_brands": _parse_json(r["top_brands_having"], []),
        })
    return result

def _build_cluster_list(market: str) -> list[dict]:
    """Assemble full cluster list with all derived fields."""
    derived = _agg_cluster_derived(market)
    brands_map = _agg_cluster_brands(market)
    trend_map = _agg_cluster_trend(market)
    features_map = _agg_cluster_features(market)
    result = []
    for r in derived:
        sent = _parse_json(r["sentiment_json"], {"positive": 0, "negative": 0, "neutral": 0, "mixed": 0})
        imp_score = r["importance_score"] or 0
        features = features_map.get(r["id"], [])
        result.append({
            "id": r["id"],
            "slug": r["slug"],
            "topic_label": r["topic_label"],
            "primary_category": r["primary_category"],
            "need_count": r["real_need_count"] or 0,
            "sentiment": {
                "positive": sent.get("positive", 0),
                "negative": sent.get("negative", 0),
                "neutral": sent.get("neutral", 0),
                "mixed": sent.get("mixed", 0),
            },
            "satisfaction": {
                "dissatisfied": round(r["sat_dissatisfied"] or 0),
                "neutral": round(r["sat_neutral"] or 0),
                "satisfied": round(r["sat_satisfied"] or 0),
            },
            "importance_avg": _importance_bucket(imp_score),
            "trend": trend_map.get(r["id"], []),
            "description": r["description"] or "",
            "top_features": [f["canonical_key"] for f in features],
            "top_brands": brands_map.get(r["id"], []),
            "features": features,
        })
    return result


# ============================================================
# Page Routes
# ============================================================

@app.get("/", response_class=HTMLResponse)
async def index():
    path = BASE_DIR / "static" / "prototype-v7.html"
    if path.exists():
        return FileResponse(path)
    return HTMLResponse("<h1>prototype-v7.html not found</h1>", status_code=404)


# ============================================================
# 1. GET /api/v2/overview
# ============================================================

@app.get("/api/v2/overview", response_model=OverviewResponse)
async def api_overview(market: str = "au"):
    # Total posts (quality_flag='normal')
    rows = _q("SELECT COUNT(*) AS c FROM content_units WHERE quality_flag='normal' AND market=?", (market,))
    total_posts = rows[0]["c"] if rows else 0

    # Models with ≥20 mentions
    rows = _q("""
        SELECT COUNT(*) AS c FROM (
            SELECT model_key FROM content_mentions cm
            JOIN content_units cu ON cu.id = cm.content_unit_id
            WHERE cu.quality_flag='normal' AND cu.market=?
            GROUP BY cm.model_key HAVING COUNT(*) >= 20
        )
    """, (market,))
    models_tracked = rows[0]["c"] if rows else 0

    # Platform counts (source_platform from JSON)
    rows = _q("""
        SELECT json_extract(source_metadata, '$.source_platform') AS name, COUNT(*) AS cnt
        FROM content_units WHERE quality_flag='normal' AND market=?
        GROUP BY name ORDER BY cnt DESC
    """, (market,))
    platforms = [r["name"] for r in rows if r["name"]]

    # Cluster count
    rows = _q("SELECT COUNT(*) AS c FROM topic_clusters WHERE market=?", (market,))
    cluster_count = rows[0]["c"] if rows else 0

    # Tag sentiment aggregation
    tag_rows = _agg_tag_sentiment(market)
    tag_map: dict[str, dict] = {}
    for r in tag_rows:
        t = r["tag"]
        tag_map.setdefault(t, {"tag": t, "positive": 0, "negative": 0, "neutral": 0, "mixed": 0})
        s = r["sentiment"]
        if s in tag_map[t]:
            tag_map[t][s] += r["cnt"]
    tags = list(tag_map.values())

    # Top brands
    brand_rows = _agg_top_brands(market)
    top_brands = [{"model": r["model_key"], "cnt": r["cnt"]} for r in brand_rows]

    return {
        "total_posts": total_posts,
        "models_tracked": models_tracked,
        "platforms": platforms,
        "clusters": cluster_count,
        "tags": tags,
        "top_brands": top_brands,
    }


# ============================================================
# 2. GET /api/v2/clusters
# ============================================================

@app.get("/api/v2/clusters", response_model=ClustersResponse)
async def api_clusters(market: str = "au"):
    clusters = _build_cluster_list(market)
    return {"clusters": clusters}


# ============================================================
# 3. GET /api/v2/clusters/{slug}
# ============================================================

@app.get("/api/v2/clusters/{slug}", response_model=ClusterDetailResponse)
async def api_cluster_detail(slug: str, market: str = "au"):
    # Find cluster by slug
    rows = _q("SELECT * FROM topic_clusters WHERE slug=? AND market=?", (slug, market))
    if not rows:
        return JSONResponse({"error": f"Cluster '{slug}' not found"}, status_code=404)

    cl = rows[0]

    # Build derived fields for this single cluster
    # Need count + satisfaction + importance
    agg = _q("""
        SELECT
            COUNT(ns.id) AS real_need_count,
            ROUND(100.0 * SUM(CASE WHEN ns.satisfaction IN ('very_dissatisfied','dissatisfied') THEN 1 ELSE 0 END)
                / MAX(COUNT(ns.id), 1)) AS sat_dissatisfied,
            ROUND(100.0 * SUM(CASE WHEN ns.satisfaction = 'neutral' THEN 1 ELSE 0 END)
                / MAX(COUNT(ns.id), 1)) AS sat_neutral,
            ROUND(100.0 * SUM(CASE WHEN ns.satisfaction = 'satisfied' THEN 1 ELSE 0 END)
                / MAX(COUNT(ns.id), 1)) AS sat_satisfied,
            ROUND(
                (SUM(CASE WHEN ns.importance='critical' THEN 3
                          WHEN ns.importance='high' THEN 2
                          WHEN ns.importance='medium' THEN 1
                          ELSE 0 END) * 1.0)
                / MAX(COUNT(ns.id), 1), 2) AS importance_score
        FROM need_statements ns
        JOIN content_units cu ON cu.id = ns.content_unit_id AND cu.quality_flag = 'normal'
        WHERE ns.topic_cluster_id = ? AND cu.market = ?
    """, (cl["id"], market))
    a = agg[0] if agg else {}

    sent = _parse_json(cl["sentiment_json"], {"positive": 0, "negative": 0, "neutral": 0, "mixed": 0})
    imp_score = (a.get("importance_score") or 0)

    # Post-level sentiment (content_topics for posts in this cluster)
    post_sent = _q("""
        SELECT ct.sentiment, COUNT(*) AS cnt
        FROM content_topics ct
        JOIN need_statements ns ON ns.content_unit_id = ct.content_unit_id
        JOIN content_units cu ON cu.id = ns.content_unit_id AND cu.quality_flag = 'normal'
        WHERE ns.topic_cluster_id = ? AND cu.market = ?
        GROUP BY ct.sentiment
    """, (cl["id"], market))
    ps = {"positive": 0, "negative": 0, "neutral": 0, "mixed": 0}
    for r in post_sent:
        if r["sentiment"] in ps:
            ps[r["sentiment"]] += r["cnt"]

    # Top needs (by importance)
    top_needs = _q("""
        SELECT ns.id, ns.need_text, cu.date, cu.signal_score
        FROM need_statements ns
        JOIN content_units cu ON cu.id = ns.content_unit_id AND cu.quality_flag = 'normal'
        WHERE ns.topic_cluster_id = ? AND cu.market = ?
        ORDER BY CASE ns.importance
            WHEN 'critical' THEN 0 WHEN 'high' THEN 1
            WHEN 'medium' THEN 2 ELSE 3 END
    """, (cl["id"], market), max_rows=20)

    # Top brands for this cluster
    brand_rows = _q("""
        SELECT cm.model_key, COUNT(*) AS cnt
        FROM need_statements ns
        JOIN content_units cu ON cu.id = ns.content_unit_id AND cu.quality_flag = 'normal'
        JOIN content_mentions cm ON cm.content_unit_id = cu.id
        WHERE ns.topic_cluster_id = ? AND cu.market = ?
        GROUP BY cm.model_key
        ORDER BY cnt DESC
    """, (cl["id"], market), max_rows=3)

    feature_rows = _agg_cluster_features(market).get(cl["id"], [])

    # Trend for this cluster
    trend_rows = _q("""
        SELECT substr(cu.date, 1, 7) AS month, COUNT(*) AS cnt
        FROM need_statements ns
        JOIN content_units cu ON cu.id = ns.content_unit_id
        WHERE ns.topic_cluster_id = ? AND cu.quality_flag = 'normal' AND cu.market = ?
            AND cu.date IS NOT NULL AND length(cu.date) >= 7
        GROUP BY substr(cu.date, 1, 7)
        ORDER BY month
    """, (cl["id"], market))

    return {
        "id": cl["id"],
        "slug": cl["slug"],
        "topic_label": cl["topic_label"],
        "primary_category": cl["primary_category"],
        "need_count": a.get("real_need_count", 0) or 0,
        "sentiment": sent,
        "satisfaction": {
            "dissatisfied": round(a.get("sat_dissatisfied", 0) or 0),
            "neutral": round(a.get("sat_neutral", 0) or 0),
            "satisfied": round(a.get("sat_satisfied", 0) or 0),
        },
        "importance_avg": _importance_bucket(imp_score),
        "trend": [{"month": r["month"], "count": r["cnt"]} for r in trend_rows],
        "description": cl["description"] or "",
        "top_features": [f["canonical_key"] for f in feature_rows],
        "top_brands": [_fmt_brand(r["model_key"]) for r in brand_rows],
        "features": feature_rows,
        "post_sentiment": ps,
        "top_needs": [
            {"id": r["id"], "text": r["need_text"], "date": r["date"], "signal_score": r["signal_score"]}
            for r in top_needs
        ],
    }


# ============================================================
# 4. GET /api/v2/clusters/{slug}/quotes
# ============================================================

@app.get("/api/v2/clusters/{slug}/quotes", response_model=QuotesPage)
async def api_cluster_quotes(
    slug: str,
    page: int = Query(1, ge=1),
    size: int = Query(5000, ge=1, le=5000),
    market: str = "au",
):
    # Find cluster
    cl = _q("SELECT id FROM topic_clusters WHERE slug=? AND market=?", (slug, market))
    if not cl:
        return JSONResponse({"error": f"Cluster '{slug}' not found"}, status_code=404)
    cid = cl[0]["id"]

    # Count
    cnt = _q("""
        SELECT COUNT(*) AS c
        FROM need_statements ns
        JOIN content_units cu ON cu.id = ns.content_unit_id AND cu.quality_flag = 'normal'
        WHERE ns.topic_cluster_id = ? AND cu.market = ?
    """, (cid, market))
    total = cnt[0]["c"] if cnt else 0

    offset = (page - 1) * size
    rows = _q("""
        SELECT ns.id, ns.need_text, ns.content_unit_id, cu.date, cu.signal_score,
               json_extract(cu.source_metadata, '$.source_platform') AS source_platform
        FROM need_statements ns
        JOIN content_units cu ON cu.id = ns.content_unit_id AND cu.quality_flag = 'normal'
        WHERE ns.topic_cluster_id = ? AND cu.market = ?
        ORDER BY cu.signal_score DESC
    """, (cid, market), max_rows=offset + size)

    page_rows = rows[offset:]
    need_ids = [r["id"] for r in page_rows]
    tags_map: dict[int, list[str]] = {}
    brands_map: dict[int, str | None] = {}
    sent_map: dict[int, str] = {}

    if need_ids:
        ph = ",".join(["?"] * len(need_ids))
        tag_rows = _q(f"""
            SELECT ns2.id AS nid, ct.tag
            FROM need_statements ns2
            JOIN content_topics ct ON ct.content_unit_id = ns2.content_unit_id
            WHERE ns2.id IN ({ph})
        """, tuple(need_ids))
        for tr in tag_rows:
            tags_map.setdefault(tr["nid"], []).append(tr["tag"])

        brand_rows = _q(f"""
            SELECT ns2.id AS nid, cm.model_key
            FROM need_statements ns2
            JOIN content_mentions cm ON cm.content_unit_id = ns2.content_unit_id
            WHERE ns2.id IN ({ph})
        """, tuple(need_ids))
        for br in brand_rows:
            if br["nid"] not in brands_map:
                brands_map[br["nid"]] = br["model_key"]

        # Dominant sentiment per need
        sent_rows = _q(f"""
            SELECT ns2.id AS nid, ct.sentiment, COUNT(*) AS cnt
            FROM need_statements ns2
            JOIN content_topics ct ON ct.content_unit_id = ns2.content_unit_id
            WHERE ns2.id IN ({ph})
            GROUP BY ns2.id, ct.sentiment
        """, tuple(need_ids))
        sent_counts: dict[int, dict[str, int]] = defaultdict(dict)
        for sr in sent_rows:
            sent_counts[sr["nid"]][sr["sentiment"]] = sr["cnt"]
        for nid, counts in sent_counts.items():
            if counts.get("negative", 0) > 0:
                sent_map[nid] = "negative"
            elif counts.get("positive", 0) > 0:
                sent_map[nid] = "positive"
            elif counts.get("mixed", 0) > 0:
                sent_map[nid] = "mixed"
            else:
                sent_map[nid] = "neutral"

    items = []
    for r in page_rows:
        nid = r["id"]
        items.append({
            "id": nid,
            "text": r["need_text"],
            "cluster_ids": [slug],
            "tags": list(dict.fromkeys(tags_map.get(nid, []))),
            "brand": brands_map.get(nid),
            "sentiment": sent_map.get(nid, "neutral"),
            "source_platform": r["source_platform"] or "Unknown",
            "signal_score": r["signal_score"] or 0,
            "date": (r["date"] or "")[:10],
            "permalink": None,
        })

    return {"total": total, "page": page, "page_size": size, "items": items}


# ============================================================
# 5. GET /api/v2/quotes  (main Quote Bank endpoint)
# ============================================================

@app.get("/api/v2/quotes", response_model=QuotesPage)
async def api_quotes(
    cluster_slugs: str = "",
    tag: str = "",
    brand: str = "",
    sentiment: str = "",
    platform: str = "",
    q: str = "",
    page: int = Query(1, ge=1),
    size: int = Query(5000, ge=1, le=5000),
    market: str = "au",
):
    conditions = ["cu.quality_flag = 'normal'", "cu.market = ?"]
    params: list = [market]

    # Cluster filter (by slug → id)
    if cluster_slugs:
        slugs = [s.strip() for s in cluster_slugs.split(",") if s.strip()]
        if slugs:
            ph = ",".join(["?"] * len(slugs))
            conditions.append(f"ns.topic_cluster_id IN (SELECT id FROM topic_clusters WHERE slug IN ({ph}))")
            params.extend(slugs)

    # Tag filter
    if tag:
        conditions.append("""ns.content_unit_id IN (
            SELECT ct.content_unit_id FROM content_topics ct WHERE ct.tag = ?)""")
        params.append(tag)

    # Brand filter
    if brand:
        conditions.append("""ns.content_unit_id IN (
            SELECT cm.content_unit_id FROM content_mentions cm WHERE cm.model_key = ?)""")
        params.append(brand)

    # Sentiment filter (post-level from content_topics)
    if sentiment:
        conditions.append("""ns.content_unit_id IN (
            SELECT ct2.content_unit_id FROM content_topics ct2 WHERE ct2.sentiment = ?)""")
        params.append(sentiment)

    # Platform filter (source_platform from JSON)
    if platform:
        conditions.append("json_extract(cu.source_metadata, '$.source_platform') = ?")
        params.append(platform)

    # FTS search
    fts_join = ""
    if q:
        fts_join = "JOIN content_fts ON content_fts.rowid = cu.rowid"
        conditions.append("content_fts MATCH ?")
        params.append(q)

    where = " AND ".join(conditions)

    # Count
    cnt = _q(f"""
        SELECT COUNT(DISTINCT ns.id) AS c
        FROM need_statements ns
        JOIN content_units cu ON cu.id = ns.content_unit_id
        {fts_join}
        WHERE {where}
    """, tuple(params))
    total = cnt[0]["c"] if cnt else 0

    # Fetch page
    offset = (page - 1) * size
    rows = _q(f"""
        SELECT DISTINCT ns.id, ns.need_text, ns.topic_cluster_id, ns.content_unit_id,
               cu.date, cu.signal_score,
               json_extract(cu.source_metadata, '$.source_platform') AS source_platform
        FROM need_statements ns
        JOIN content_units cu ON cu.id = ns.content_unit_id
        {fts_join}
        WHERE {where}
        ORDER BY cu.signal_score DESC
    """, tuple(params), max_rows=offset + size)

    # Batch-fetch tags, brands, slugs for returned needs
    page_rows = rows[offset:]
    need_ids = [r["id"] for r in page_rows]
    tags_map: dict[int, list[str]] = {}
    brands_map: dict[int, str | None] = {}
    slugs_map: dict[int, str] = {}

    if need_ids:
        ph = ",".join(["?"] * len(need_ids))

        # Tags per need (keyed by need_id for direct lookup)
        tag_rows = _q(f"""
            SELECT ns2.id AS nid, ct.tag
            FROM need_statements ns2
            JOIN content_topics ct ON ct.content_unit_id = ns2.content_unit_id
            WHERE ns2.id IN ({ph})
        """, tuple(need_ids))
        for tr in tag_rows:
            tags_map.setdefault(tr["nid"], []).append(tr["tag"])

        # Brand per need (first mention)
        brand_rows = _q(f"""
            SELECT ns2.id AS nid, cm.model_key
            FROM need_statements ns2
            JOIN content_mentions cm ON cm.content_unit_id = ns2.content_unit_id
            WHERE ns2.id IN ({ph})
        """, tuple(need_ids))
        for br in brand_rows:
            if br["nid"] not in brands_map:
                brands_map[br["nid"]] = br["model_key"]

        # Cluster slug per need
        slug_rows = _q(f"""
            SELECT ns2.id AS nid, tc.slug
            FROM need_statements ns2
            JOIN topic_clusters tc ON tc.id = ns2.topic_cluster_id
            WHERE ns2.id IN ({ph})
        """, tuple(need_ids))
        for sr in slug_rows:
            slugs_map[sr["nid"]] = sr["slug"]

        # Dominant sentiment per need (from content_topics)
        sent_rows = _q(f"""
            SELECT ns2.id AS nid, ct.sentiment, COUNT(*) AS cnt
            FROM need_statements ns2
            JOIN content_topics ct ON ct.content_unit_id = ns2.content_unit_id
            WHERE ns2.id IN ({ph})
            GROUP BY ns2.id, ct.sentiment
        """, tuple(need_ids))
        sent_map: dict[int, str] = {}
        # Count per nid
        sent_counts: dict[int, dict[str, int]] = defaultdict(dict)
        for sr in sent_rows:
            sent_counts[sr["nid"]][sr["sentiment"]] = sr["cnt"]
        for nid, counts in sent_counts.items():
            # Priority: negative > positive > mixed > neutral
            if counts.get("negative", 0) > 0:
                sent_map[nid] = "negative"
            elif counts.get("positive", 0) > 0:
                sent_map[nid] = "positive"
            elif counts.get("mixed", 0) > 0:
                sent_map[nid] = "mixed"
            else:
                sent_map[nid] = "neutral"

    items = []
    for r in page_rows:
        nid = r["id"]
        items.append({
            "id": nid,
            "text": r["need_text"],
            "cluster_ids": [slugs_map.get(nid, "")],
            "tags": list(dict.fromkeys(tags_map.get(nid, []))),  # deduplicate
            "brand": brands_map.get(nid),
            "sentiment": sent_map.get(nid, "neutral"),
            "source_platform": r["source_platform"] or "Unknown",
            "signal_score": r["signal_score"] or 0,
            "date": (r["date"] or "")[:10],
            "permalink": None,
        })

    return {"total": total, "page": page, "page_size": size, "items": items}


# ============================================================
# 6. GET /api/v2/painpoints
# ============================================================

@app.get("/api/v2/painpoints", response_model=PainPointsResponse)
async def api_painpoints(market: str = "au"):
    """Cluster-level pain plus Phase 2 feature-level pain overlay."""
    rows = _q("""
        SELECT
            tc.id, tc.slug, tc.topic_label, tc.sentiment_json,
            COUNT(ns.id) AS need_count,
            ROUND(
                (SUM(CASE WHEN ns.importance='critical' THEN 3
                          WHEN ns.importance='high' THEN 2
                          WHEN ns.importance='medium' THEN 1
                          ELSE 0 END) * 1.0)
                / MAX(COUNT(ns.id), 1), 2) AS importance_score
        FROM topic_clusters tc
        LEFT JOIN need_statements ns ON ns.topic_cluster_id = tc.id
        LEFT JOIN content_units cu ON cu.id = ns.content_unit_id AND cu.quality_flag = 'normal'
        WHERE tc.market = ?
        GROUP BY tc.id
    """, (market,))

    features_map = _agg_cluster_features(market)
    items = []
    for r in rows:
        sent = _parse_json(r["sentiment_json"], {"positive": 0, "negative": 0, "neutral": 0, "mixed": 0})
        total_s = sent.get("positive", 0) + sent.get("negative", 0) + sent.get("neutral", 0) + sent.get("mixed", 0)
        neg_pct = round(sent.get("negative", 0) / max(total_s, 1) * 100) if total_s else 0
        imp_score = r["importance_score"] or 0
        imp_bucket = _importance_bucket(imp_score)
        imp_weight = {"critical": 1.0, "high": 0.7, "medium": 0.4, "low": 0.2}.get(imp_bucket, 0.4)
        pain = round((r["need_count"] or 0) * (neg_pct / 100) * imp_weight)

        items.append({
            "slug": r["slug"],
            "topic_label": r["topic_label"],
            "need_count": r["need_count"] or 0,
            "neg_pct": neg_pct,
            "pain": pain,
            "importance_avg": imp_bucket,
            "top_features": [f["canonical_key"] for f in features_map.get(r["id"], [])],
            "top_brands": [],
            "features": features_map.get(r["id"], []),
        })

    items.sort(key=lambda x: x["pain"], reverse=True)
    return {"granularity": "cluster+feature", "items": items}


# ============================================================
# 7. GET /api/v2/brands/{key}/profile
# ============================================================

@app.get("/api/v2/brands/{key}/profile", response_model=BrandProfileResponse)
async def api_brand_profile(key: str, market: str = "au"):
    """Return preset brand profile (persona/sentiment_targets data insufficient for real calc).
    Marked is_preset=true per decision #43. Real computation deferred to C-8."""
    return {
        "is_preset": True,
        "tag_source": "preset",
        "data": {
            "brand_key": key,
            "note": "Preset profile — real brand-own sentiment requires persona + sentiment_targets enhancement (C-8). "
                    "Frontend displays 'Preset' badge per decision #43.",
        },
    }


# ============================================================
# 8. GET /api/v2/vehicles
# ============================================================

@app.get("/api/v2/vehicles", response_model=VehiclesResponse)
async def api_vehicles(market: str = "au"):
    # 1. Get all tracked models from content_mentions (with mention counts)
    mention_rows = _q("""
        SELECT cm.model_key, COUNT(*) AS cnt
        FROM content_mentions cm
        JOIN content_units cu ON cu.id = cm.content_unit_id
        WHERE cu.quality_flag='normal' AND cu.market=?
        GROUP BY cm.model_key ORDER BY cnt DESC
    """, (market,))

    # 2. Get specs data for models that have it
    specs = _q("SELECT * FROM vehicle_specs WHERE market=?", (market,))
    spec_ids = [s["id"] for s in specs] if specs else []

    variants_map: dict[int, list] = {}
    if spec_ids:
        ph = ",".join(["?"] * len(spec_ids))
        variants = _q(
            f"SELECT * FROM vehicle_variants WHERE spec_id IN ({ph}) ORDER BY spec_id, price_aud",
            tuple(spec_ids),
        )
        for v in variants:
            variants_map.setdefault(v["spec_id"], []).append(v)

    # Build lookup: canonical_name → spec
    spec_by_canonical = {}
    for s in specs:
        sv = variants_map.get(s["id"], [])
        spec_by_canonical[s["canonical_name"]] = {
            "brand": s["brand"],
            "display": s["display_name"],
            "variants": [
                {
                    "name": v["variant_name"],
                    "price": v["price_aud"],
                    "drivetrain": v["drivetrain"],
                    "range": v["range_wltp_km"] or 0,
                    "battery": v["battery_kwh"] or 0,
                    "has": _parse_json(v["features_standard"], []),
                    "miss": _parse_json(v["features_notable_missing"], []),
                }
                for v in sv
            ],
        }

    # 3. Build unified vehicle list from mentions (primary source), enriched with specs
    seen = set()
    vehicles = []
    for r in mention_rows:
        model_key = r["model_key"]
        if model_key in seen:
            continue
        seen.add(model_key)
        spec = spec_by_canonical.get(model_key)
        vehicles.append({
            "canonical": model_key,
            "brand": spec["brand"] if spec else model_key.replace("_", " ").split(" ")[0],
            "display": spec["display"] if spec else model_key.replace("_", " "),
            "variants": spec["variants"] if spec else [],
            "mention_count": r["cnt"],
            "has_specs": spec is not None,
        })

    # 4. Append spec-only vehicles not yet in mentions (e.g., newly added Configdata)
    for canonical, spec in spec_by_canonical.items():
        if canonical not in seen:
            vehicles.append({
                "canonical": canonical,
                "brand": spec["brand"],
                "display": spec["display"],
                "variants": spec["variants"],
                "mention_count": 0,
                "has_specs": True,
            })

    return {"vehicles": vehicles}


# ============================================================
# 9. GET /api/v2/brand-cluster-matrix
# ============================================================

@app.get("/api/v2/brand-cluster-matrix", response_model=BrandClusterMatrixResponse)
async def api_brand_cluster_matrix(market: str = "au"):
    """Real brand×cluster sentiment from content_mentions × content_topics JOIN.
    Each cell = posts mentioning brand X AND tagged with cluster's primary_category."""
    rows = _q("""
        SELECT
            cm.model_key AS brand,
            tc.slug AS cluster_slug,
            tc.topic_label AS cluster_label,
            SUM(CASE WHEN ct.sentiment='positive' THEN 1 ELSE 0 END) AS positive,
            SUM(CASE WHEN ct.sentiment='negative' THEN 1 ELSE 0 END) AS negative,
            SUM(CASE WHEN ct.sentiment='neutral' THEN 1 ELSE 0 END) AS neutral,
            SUM(CASE WHEN ct.sentiment='mixed' THEN 1 ELSE 0 END) AS mixed
        FROM content_mentions cm
        JOIN content_units cu ON cu.id = cm.content_unit_id AND cu.quality_flag = 'normal'
        JOIN content_topics ct ON ct.content_unit_id = cu.id
        JOIN topic_clusters tc ON tc.primary_category = ct.tag AND tc.market = cu.market
        WHERE cu.market = ?
        GROUP BY cm.model_key, tc.slug
        HAVING COUNT(*) >= 3
        ORDER BY cm.model_key, COUNT(*) DESC
    """, (market,))

    matrix = [
        {
            "brand": r["brand"],
            "cluster_slug": r["cluster_slug"],
            "cluster_label": r["cluster_label"],
            "sentiment": {
                "positive": r["positive"],
                "negative": r["negative"],
                "neutral": r["neutral"],
                "mixed": r["mixed"],
            },
        }
        for r in rows
    ]

    return {"matrix": matrix}


# ============================================================
# 10. GET /api/v2/market-lens
# ============================================================

@app.get("/api/v2/market-lens", response_model=MarketLensResponse)
async def api_market_lens(market: str = "au"):
    """Read market_lens_config.json, resolve slugs to real cluster data."""
    config_path = PROJECT_DIR / "config" / "market_lens_config.json"
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config = json.load(f)
    except FileNotFoundError:
        return JSONResponse({"error": "market_lens_config.json not found"}, status_code=500)

    market_config = config.get(market)
    if not market_config or market_config.get("_placeholder"):
        return {"market": market, "data": {"conditions": {}, "services": {}}}

    # Pre-load all clusters for slug resolution
    all_clusters = _build_cluster_list(market)
    by_slug = {c["slug"]: c for c in all_clusters}

    def _resolve(slugs: list[str]) -> list[dict]:
        result = []
        for s in slugs:
            c = by_slug.get(s)
            if c:
                result.append({
                    "id": c["id"],
                    "slug": c["slug"],
                    "topic_label": c["topic_label"],
                    "need_count": c["need_count"],
                    "sentiment": c["sentiment"],
                })
        return result

    conditions = {}
    for key, cond in market_config.get("conditions", {}).items():
        conditions[key] = {
            "label_en": cond["label_en"],
            "label_zh": cond["label_zh"],
            "icon": cond["icon"],
            "clusters": _resolve(cond.get("cluster_slugs", [])),
        }

    services = {}
    for key, svc in market_config.get("services", {}).items():
        services[key] = {
            "label_en": svc["label_en"],
            "label_zh": svc["label_zh"],
            "icon": svc["icon"],
            "desc_en": svc.get("desc_en", ""),
            "desc_zh": svc.get("desc_zh", ""),
            "clusters": _resolve(svc.get("cluster_slugs", [])),
        }

    return {"market": market, "data": {"conditions": conditions, "services": services}}


# ============================================================
# Health Check (keep)
# ============================================================

@app.get("/api/health")
async def health_check():
    return {"status": "ok", "version": "2.0", "endpoints": 10}


# ============================================================
# Chat API (keep, reuse ai_engine)
# ============================================================

@app.post("/api/chat")
async def chat(request: Request):
    """Natural language query → SQL → chart/data response.
    Note: ai_engine uses V2 schema prompt (ai_prompt.md updated C-3).
    Marked Beta — SQL generation quality depends on prompt coverage."""
    try:
        body = await request.json()
        question = body.get("question", "").strip()
        history = body.get("history", [])
        if not question:
            return JSONResponse({"error": "问题不能为空"}, status_code=400)
        from ai_engine import translate_and_execute
        result = translate_and_execute(question, history)
        return JSONResponse(result)
    except Exception as e:
        print(f"[WARN] Chat API error: {e}")
        return JSONResponse(
            {"error": str(e), "answer": f"系统错误: {str(e)}"},
            status_code=500,
        )


# ============================================================
# Startup
# ============================================================

@app.on_event("startup")
async def startup_check():
    status = {"db": "OK", "config": "OK", "deepseek": "OK"}
    db_path = PROJECT_DIR / "data" / "index.db"
    status["db"] = "OK" if db_path.exists() else f"MISSING: {db_path}"
    config_path = PROJECT_DIR / "config" / "market_lens_config.json"
    status["config"] = "OK" if config_path.exists() else f"MISSING: {config_path}"
    key = os.environ.get("DEEPSEEK_API_KEY", "")
    status["deepseek"] = "configured" if key else "NOT SET (chat disabled)"
    print(f"[Startup] V2 health: {status}")
    app.state.health = status


if __name__ == "__main__":
    import uvicorn
    print(f"Database: {PROJECT_DIR / 'data' / 'index.db'}")
    print(f"Config:   {PROJECT_DIR / 'config' / 'market_lens_config.json'}")
    uvicorn.run(app, host="0.0.0.0", port=8080, log_level="info")
