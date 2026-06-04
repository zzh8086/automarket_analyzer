#!/usr/bin/env python3
"""
澳洲高端新能源SUV论坛数据打标工具
==============================================
功能：读取 Originaldata/*.json -> 三层打标 -> 输出 TaggedData/*.json + index.db
用法：
  python tag_posts.py               # 增量处理
  python tag_posts.py --dry-run     # 预览
  python tag_posts.py --force-all   # 强制重打
  python tag_posts.py --force xxx.json
  python tag_posts.py --update-index

依赖：pip install openai
环境变量：DEEPSEEK_API_KEY
"""

import os, sys, json, re, sqlite3, argparse, time, shutil, urllib.request, urllib.error, hashlib, logging, httpx, html, random
from datetime import datetime
from collections import defaultdict

# --- 可选依赖 ---
try:
    from openai import OpenAI
    HAS_OPENAI = True
except ImportError:
    HAS_OPENAI = False
    print("[INFO] openai not installed, using urllib fallback (pip install openai for better reliability)")

# --- 路径 ---
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # project root (scripts/ → ../)
ORIGINAL_DIR = os.path.join(BASE_DIR, "Originaldata")
TAGGED_DIR = os.path.join(BASE_DIR, "TaggedData")
INDEX_DB = os.path.join(BASE_DIR, "data", "index.db")

# AI error logging (rule A5)
AI_ERROR_LOG = os.path.join(BASE_DIR, "logs", "ai_errors.log")
_ai_fh = logging.FileHandler(AI_ERROR_LOG, encoding='utf-8')
_ai_fh.setFormatter(logging.Formatter('%(asctime)s [%(levelname)s] %(message)s'))
ai_error_logger = logging.getLogger('ai_errors')
ai_error_logger.addHandler(_ai_fh)
ai_error_logger.setLevel(logging.WARNING)
ai_error_logger.propagate = False

# --- DeepSeek配置 ---
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")
AI_BATCH_SIZE = 20
AI_MAX_RETRIES = 3
AI_RETRY_DELAY = 2
AI_MAX_TOKENS = 1200
CHECKPOINT_INTERVAL = 50  # save checkpoint every N AI-processed posts

# 去重全局表
_dedup_registry = set()

CHECKPOINT_DIR = os.path.join(TAGGED_DIR, "_checkpoints")


# ============================================================
# JSON 配置加载 (零依赖)
# ============================================================

def load_json(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)

def load_tag_schema():
    return load_json(os.path.join(BASE_DIR, "config", "tag_schema.json"))

def load_vehicle_registry():
    data = load_json(os.path.join(BASE_DIR, "config", "vehicle_registry.json"))
    registry = {}
    for v in data.get("vehicles", []):
        canonical = v["canonical"]
        registry[canonical.lower()] = canonical
        for pattern in v.get("patterns", []):
            registry[pattern.lower()] = canonical
    return registry, data.get("vehicles", [])

def load_tag_rules():
    data = load_json(os.path.join(BASE_DIR, "config", "tag_rules.json"))
    return data.get("rules", {}), data.get("noise_filter", {}), data.get("vehicle_detection", {}), data.get("sentiment_patterns", {})

def load_feature_aliases():
    """从 DB 加载 feature_aliases 查找表: {alias_lower: feature_key}"""
    aliases = {}
    try:
        if os.path.exists(INDEX_DB):
            conn = sqlite3.connect(INDEX_DB)
            for row in conn.execute("SELECT feature_key, alias FROM feature_aliases"):
                aliases[row[1].lower()] = row[0]
            conn.close()
    except Exception:
        pass
    return aliases

def normalize_feature_name(raw_name, alias_map):
    """通过 feature_aliases 标准化配置名，未匹配返回原值"""
    if not raw_name or not alias_map:
        return raw_name
    return alias_map.get(raw_name.lower().strip(), raw_name.lower().strip())


# ============================================================
# 文本预处理
# ============================================================

def clean_text(text):
    if not text:
        return ""
    # 清洗 ASCII 控制字符（保留 \n \t，后续统一替换为空格）
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)
    text = re.sub(r'<[^>]+>', ' ', text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def strip_urls(text):
    return re.sub(r'https?://\S+', '', text)

def strip_quotes(text):
    lines = [l for l in text.split('\n') if not l.strip().startswith('>')]
    return '\n'.join(lines)

def infer_platform(filename):
    """从文件名推断来源平台"""
    fname = filename.lower()
    if 'whirlpool' in fname:
        return 'Whirlpool'
    elif 'reddit' in fname:
        return 'Reddit'
    elif 'productreview' in fname:
        return 'ProductReview'
    return 'Unknown'


def validate_post_structure(filename, data):
    """Validate required fields in original JSON data (rule D2).
    Returns list of warning strings, empty if valid."""
    warnings = []
    source = data.get("source", "thread")

    if "posts" not in data or not isinstance(data["posts"], list):
        return ["MISSING: 'posts' array"]

    if len(data["posts"]) == 0:
        warnings.append("Empty posts array")

    for i, post in enumerate(data["posts"]):
        if not isinstance(post, dict):
            warnings.append(f"Post[{i}] is not a dict")
            continue
        # Required field: content
        if not post.get("content"):
            warnings.append(f"Post[{i}] missing 'content'")
        # Required for dedup: shortLink or floor
        if not post.get("shortLink") and post.get("floor") is None:
            warnings.append(f"Post[{i}] missing both 'shortLink' and 'floor' (dedup key)")

    # source-specific validation
    if source == "productreview":
        for i, post in enumerate(data["posts"]):
            if not post.get("subRatings"):
                warnings.append(f"Post[{i}] ProductReview without subRatings")

    return warnings


# ============================================================
# 噪音过滤
# ============================================================

def is_noise(content, noise_config):
    if not content:
        return True
    min_len = noise_config.get("min_content_length", 50)
    if len(content) < min_len:
        return True
    patterns = noise_config.get("noise_patterns", [])
    for pat in patterns:
        try:
            if re.match(pat, content.strip(), re.IGNORECASE):
                return True
        except re.error:
            continue
    stripped = strip_urls(content).strip()
    if len(stripped) < noise_config.get("min_content_after_url_removal", 20):
        return True
    stripped_q = strip_quotes(content).strip()
    if len(stripped_q) < noise_config.get("min_content_after_quote_removal", 30):
        return True
    return False


def is_short_positive_vehicle_experience(content, vehicles_found):
    """Keep terse but meaningful ownership/driving praise from being treated as noise."""
    text = strip_urls(content or "").strip().lower()
    if not text or len(text) > 180 or not vehicles_found:
        return False
    positive_signal = any(
        phrase in text
        for phrase in [
            "really enjoying", "i'm enjoying", "i am enjoying", "enjoying my",
            "fun to drive", "love driving", "drives great", "drives well"
        ]
    )
    driving_signal = any(
        phrase in text
        for phrase in ["performance", "driving", "drive", "drives", "handling", "steering"]
    )
    return positive_signal and driving_signal


# ============================================================
# 车型检测
# ============================================================

def detect_vehicles_in_text(text, registry):
    found = {match["canonical"] for match in detect_vehicle_mentions_in_current_text(text, registry)}
    found.update(match["canonical"] for match in fallback_explicit_model_mentions(text))
    return list(found)


def detect_vehicle_mentions_in_current_text(text, registry):
    matches = []
    text_lower = (text or "").lower()
    for pattern_lower, canonical in registry.items():
        if len(pattern_lower.strip()) < 3 and not re.search(r"\d", pattern_lower):
            continue
        start = 0
        while True:
            idx = text_lower.find(pattern_lower, start)
            if idx == -1:
                break
            if pattern_lower and pattern_lower[0].isalnum() and idx > 0 and text_lower[idx - 1].isalnum():
                start = idx + len(pattern_lower)
                continue
            if pattern_lower.isalnum() and len(pattern_lower) <= 4:
                before = text_lower[idx - 1] if idx > 0 else " "
                after_idx = idx + len(pattern_lower)
                after = text_lower[after_idx] if after_idx < len(text_lower) else " "
                if before.isalnum() or after.isalnum():
                    start = idx + len(pattern_lower)
                    continue
            matches.append({
                "canonical": canonical,
                "pattern": pattern_lower,
                "start": idx,
                "end": idx + len(pattern_lower)
            })
            start = idx + len(pattern_lower)
    matches.sort(key=lambda item: (item["start"], -(item["end"] - item["start"])))
    deduped = []
    seen_spans = set()
    for match in matches:
        span = (match["start"], match["end"], match["canonical"])
        if span in seen_spans:
            continue
        seen_spans.add(span)
        if deduped and match["start"] == deduped[-1]["start"] and match["end"] <= deduped[-1]["end"]:
            continue
        deduped.append(match)
    return deduped


# ============================================================
# SubRatings映射 (ProductReview第零层)
# ============================================================

SUBRATING_TO_TAG = {
    "noiseLevel": "ride_comfort",
    "buildQuality": "interior_build",
    "valueForMoney": "price_value",
    "comfort": "ride_comfort",
    "techAndInfotainment": "tech_software",
    "safety": "reliability_safety",
    "performance": "driving_dynamics",
    "practicality": "practicality",
}

def rating_to_sentiment(rating):
    if rating is None:
        return "neutral"
    r = int(rating)
    return "positive" if r >= 4 else ("neutral" if r == 3 else "negative")

def extract_subratings_tags(post):
    sub = post.get("subRatings", {})
    if not sub:
        return []
    topics = []
    for field, tag in SUBRATING_TO_TAG.items():
        r = sub.get(field)
        if r is not None:
            topics.append({"tag": tag, "sentiment": rating_to_sentiment(r),
                           "weight": "primary", "source": "subratings"})
    return topics

def extract_purchase_meta(post):
    info = post.get("purchaseInfo", {})
    if not info:
        return None
    price = info.get("price")
    if price is not None:
        try:
            price = float(price)
        except (TypeError, ValueError):
            price = None
    return {
        "price_aud": price,
        "badge": info.get("badge", ""),
        "condition": info.get("condition", ""),
        "year": str(info.get("year", ""))[:4] if info.get("year") else ""
    }


# ============================================================
# 情感规则 (附加在规则层)
# ============================================================

def apply_sentiment_patterns(content, sentiment_patterns):
    """Check content against sentiment keyword patterns, return sentiment string (case-insensitive)."""
    if not sentiment_patterns:
        return "neutral"
    content_lower = content.lower()
    has_positive = any(kw.lower() in content_lower for kw in sentiment_patterns.get("positive", []))
    has_negative = any(kw.lower() in content_lower for kw in sentiment_patterns.get("negative", []))

    if has_positive and has_negative:
        return "mixed"
    elif has_positive:
        return "positive"
    elif has_negative:
        return "negative"
    else:
        return "neutral"


DEFAULT_COMPETITION_TRIGGERS = [
    "vs", "versus", "compared", "comparison", "comparing",
    "between", "cross-shop", "cross shop", "alternative",
    "deciding", "decide between", "torn between", "considering",
    "options", "which one", "should i get", "which is better", " or "
]

PURCHASE_SERVICE_SIGNALS = [
    "price", "pricing", "cost", "insurance", "premium", "fbt", "lease",
    "order", "ordered", "deposit", "test drive", "delivery", "delivered",
    "dealer", "dealership", "finance", "loan", "trade in", "trade-in",
    "warranty", "service", "servicing", "maintenance", "repair", "parts",
    "wait time", "lead time", "eta"
]

OWNERSHIP_EXPERIENCE_SIGNALS = [
    "i own", "we own", "my car", "our car", "owned", "had it", "have had",
    "after", "months", "years", "km", "kms", "issue", "problem", "fault",
    "love", "hate", "happy", "disappointed", "regret", "recommend"
]

def has_any_keyword(text, keywords):
    return any(keyword_matches(text, keyword) for keyword in keywords)


def is_tool_recommendation_context(text):
    if not has_any_keyword(text, ["recommend", "recommendation", "recommending", "highly recommend"]):
        return False
    return has_any_keyword(text, [
        "abrp", "a better routeplanner", "routeplanner", "route planner",
        "tool", "calculator", "website", "link", "app"
    ])


def has_delivery_tracking_context(text, matched_keyword=""):
    direct_terms = [
        "delivery wait", "delivery delay", "delivery time", "estimated delivery",
        "delivery date", "eta", "edd", "allocation", "handover", "order wait",
        "wait time", "lead time", "waited for", "vessel", "shipping", "docked",
        "docking", "unloading", "port kembla", "port of brisbane",
        "morning clara", "morning crystal", "paganella", "viking passama", "armacup"
    ]
    if has_any_keyword(text, direct_terms):
        return True

    matched = (matched_keyword or "").lower()
    if matched in {"vin", "ship", "tracking", "onboard"}:
        context_terms = [
            "delivery", "delivered", "eta", "edd", "order", "ordered", "assigned",
            "allocation", "handover", "vessel", "port", "dock", "unload", "tracking",
            "vin", "ship", "shipping", "build date", "pickup", "pick up"
        ]
        return sum(1 for term in context_terms if keyword_matches(text, term)) >= 2

    return False


def has_reliability_context_for_keyword(text, matched_keyword=""):
    matched = (matched_keyword or "").lower()
    if matched not in {"long term", "long-term"}:
        return True
    return has_any_keyword(text, [
        "car", "vehicle", "ev", "ice", "hybrid", "phev", "ownership", "owner",
        "battery", "engine", "transmission", "km", "kms", "reliable", "reliability",
        "durable", "durability", "fault", "defect", "issue", "problem", "recall",
        "safety", "ancap", "airbag"
    ])


def rule_keyword_matches(rule_name, content_lower, keyword):
    keyword_lower = keyword.lower()
    if not keyword_matches(content_lower, keyword_lower):
        return False
    if rule_name == "delivery_tracking":
        return has_delivery_tracking_context(content_lower, keyword_lower)
    if rule_name == "reliability_safety":
        return has_reliability_context_for_keyword(content_lower, keyword_lower)
    if rule_name == "purchase_motivation" and "recommend" in keyword_lower:
        return not is_tool_recommendation_context(content_lower)
    return True


INTENT_COLLAPSE_SIGNALS = [
    "?", "should i", "would you", "recommend", "avoid", "stay away",
    "thinking of", "considering", "deciding", "torn between", "which",
    "ordered", "bought", "buying", "own", "owned", "love", "hate",
    "issue", "problem", "wait", "delivery", "dealer", "probably",
    "maybe", "rumour", "rumor", "guess", "expect", "platform", "architecture"
]


def should_enrich_post(content, rule_topics, vehicles_found, source,
                       purchase_meta=None, vehicle_detection=None):
    """Decide whether a rule-sufficient post needs AI enrichment."""
    clean_content = strip_urls(content or "").strip()
    content_lower = clean_content.lower()
    topic_names = {t.get("tag") for t in rule_topics}
    has_targets = any(t.get("sentiment_targets") for t in rule_topics)
    has_non_neutral = any(t.get("sentiment") in {"positive", "negative", "mixed"} for t in rule_topics)
    raw_triggers = (vehicle_detection or {}).get("competition_triggers") or DEFAULT_COMPETITION_TRIGGERS
    triggers = [t for t in raw_triggers if t.strip().lower() != "or"]

    reasons = []

    if len(clean_content) < 80 and len(vehicles_found) < 2 and not has_non_neutral and not purchase_meta:
        return False, []

    has_competition_trigger = any(t.lower() in content_lower for t in triggers)
    if "competition" in topic_names or has_competition_trigger:
        reasons.append("competition_risk")

    if len(vehicles_found) >= 2:
        reasons.append("multi_vehicle_mentions")

    if has_non_neutral and not has_targets:
        reasons.append("non_neutral_no_targets")

    if topic_names.intersection({"price_value", "buying_process", "after_sales", "purchase_motivation", "fbt_lease"}):
        reasons.append("purchase_or_service_signal")
    elif any(sig in content_lower for sig in PURCHASE_SERVICE_SIGNALS):
        reasons.append("purchase_or_service_signal")

    if len(clean_content) >= 350 and (
        source == "productreview" or any(sig in content_lower for sig in OWNERSHIP_EXPERIENCE_SIGNALS)
    ):
        reasons.append("ownership_experience_signal")

    if source == "productreview" and len(clean_content) >= 120:
        reasons.append("product_review_signal")

    if any(sig in content_lower for sig in INTENT_COLLAPSE_SIGNALS):
        reasons.append("intent_collapse_risk")

    # Preserve order while removing duplicates.
    deduped = []
    seen = set()
    for reason in reasons:
        if reason not in seen:
            deduped.append(reason)
            seen.add(reason)

    return bool(deduped), deduped


# ============================================================
# 规则层 (第一层)
# ============================================================

def apply_rules(content, rules_config, vehicles_found, sentiment_patterns=None):
    matched_tags = []
    content_lower = content.lower()

    for rule_name, rule_def in rules_config.items():
        if rule_name == "off_topic":
            continue

        kw_list = rule_def.get("keywords", [])
        patterns = rule_def.get("patterns", [])
        is_multi_model = rule_def.get("multi_model", False)
        matched = False

        if is_multi_model and len(vehicles_found) < 2:
            continue

        for kw in kw_list:
            if rule_keyword_matches(rule_name, content_lower, kw):
                matched = True
                break

        if not matched:
            for pat in patterns:
                try:
                    if re.search(pat, content, re.IGNORECASE):
                        matched = True
                        break
                except re.error:
                    continue

        if not matched and is_multi_model:
            triggers = ["vs", "versus", "compared", "comparison", "comparing",
                        "between", "cross-shop", "cross shop", "alternative",
                        "deciding", "decide between", "torn between", "considering",
                        "options", "which one", "should i get", "which is better", " or "]
            has_trigger = any(t in content_lower for t in triggers)
            if has_trigger:
                matched = True

        if matched:
            matched_tags.append(rule_name)

    # Apply sentiment patterns to rule-matched topics
    rule_sentiment = apply_sentiment_patterns(content, sentiment_patterns)

    topics = []
    for i, tag_name in enumerate(matched_tags):
        topics.append({
            "tag": tag_name,
            "sentiment": rule_sentiment,
            "weight": "primary" if i < 3 else "secondary",
            "source": "rule"
        })

    primary_count = sum(1 for t in topics if t["weight"] == "primary")
    return topics, primary_count >= 2


# ============================================================
# AI层 (第二层) - 双模式: openai SDK 或 urllib
# ============================================================

SYSTEM_PROMPT_TEMPLATE = """You are a forum post tagging system for Australian premium mid-size SUV market analysis.
Tag the post with structured labels. This covers ALL powertrain types (EV, ICE, Hybrid, PHEV).

## TOPIC TAGS (assign 1-5, mark each as primary/secondary):

### Universal (EV + ICE):
- price_value: purchase price, TCO (total cost of ownership), resale/depreciation, insurance cost, value for money. NOTE: insurance is a growing EV pain point — tag negative sentiment when users express insurance cost shock.
- driving_dynamics: steering feel, cornering, body control, driving fun/engagement, throttle/pedal response. EV: one-pedal driving feel, regen braking strength. ICE: transmission smoothness (DSG/CVT/ZF), turbo lag, engine refinement.
- ride_comfort: suspension compliance, NVH (wind/tyre/motor noise isolation), seat comfort. Does NOT include handling (see driving_dynamics).
- interior_build: interior material quality, fit/finish, build solidity, exterior design/styling, paint quality, panel gaps.
- tech_software: infotainment UX, OTA updates, ADAS (adaptive cruise/lane keep/blind spot), CarPlay/Android Auto, voice control, V2L, app connectivity, digital instrument cluster, HUD.
- practicality: boot/frunk space, towing capacity, rear seat legroom, child seat (ISOFIX), 3rd row/7-seat, storage compartments, roof rails, fold-flat seats.
- fuel_efficiency: energy/fuel running costs. ICE: fuel consumption L/100km, fuel type (91/95/98 RON, diesel), range per tank. EV: energy consumption Wh/km or kWh/100km, home vs public charging cost. Hybrid/PHEV: combined fuel economy.
- after_sales: service experience, maintenance cost/interval, parts availability/wait, warranty terms, dealer network coverage, mobile service, customer service quality.
- brand_perception: brand trust/reputation, Chinese brand acceptance, Elon Musk factor, badge prestige, brand loyalty, perceived quality.
- competition: model comparison, cross-shopping between specific models, "vs" discussions. MUST mention at least 2 specific vehicle models from the vehicle list. Single-model complaints, ownership experience, or feature discussion are NOT competition.
- buying_process: ordering experience, delivery wait time, test drive availability/experience, financing/loan/interest rate, trade-in, dealer negotiation (ICE) vs online ordering (Tesla/EV). NOTE: test drive is a critical funnel step — tag and track it specifically.
- purchase_motivation: why buy/not buy, satisfaction/regret, recommendation to others, key decision factors.
- reliability_safety: long-term durability/reliability, ANCAP safety rating, active safety feature confidence, recall history. EV: battery degradation anxiety. ICE: engine/transmission longevity.
- au_conditions: Australian road conditions (coarse-chip, unsealed), summer heat 40C+, regional/outback driving, road trips.
- au_policy: ADR regulations, LCT luxury car tax, state EV rebates/incentives, NVES, import tariffs.

### EV-specific:
- range_charging: EV ONLY. Battery range (WLTP), battery type (LFP/NMC), charging speed (400V/800V), charging network (Tesla Supercharger/Chargefox/Evie), home charging setup. ICE fuel range goes to fuel_efficiency.
- fbt_lease: FBT exemption, novated lease, salary sacrifice (AU-specific, applies to both EV and ICE/PHEV under current rules).
- delivery_tracking: delivery wait, ETA/EDD updates, allocation, handover timing, VIN assignment, ship/vessel tracking, port docking.

### Noise:
- off_topic: low-effort replies, meme-only, link-only, no substance.

## SENTIMENT (per topic): positive / negative / neutral / mixed
IMPORTANT: price complaints are NEGATIVE not neutral. "Overpriced", "not worth the money", "rip-off" = negative. Insurance shock = negative. Long service wait = negative.

## SENTIMENT TARGETS (per topic):
Extract targets when the author mentions a concrete object behind the sentiment.
A target can be a vehicle feature, service process, price/cost item, purchase step, safety item, software function, or ownership factor.
Required when topic sentiment is positive or negative AND the text names or clearly implies a concrete object being praised/criticised.
Do NOT invent a target when the post only expresses a general opinion without a concrete object.
- feature: common object name like "wireless_apple_carplay", "road_noise", "seat_adjustment", "center_console", "delivery_wait", "dealer_service", "warranty_claim", "buyback_refusal", "fuel_economy", "insurance_premium", "resale_value"
- sentiment: positive / negative / neutral
- detail: short quote or paraphrase (max 80 chars)
- topic_rationale: short reason why this target belongs to this topic

Topic routing rules for targets:
- tech_software: CarPlay/Android Auto, infotainment, app/connected services, OTA, HUD, cameras/sensors, ACC/adaptive cruise, lane departure/lane keep, blind spot, AEB, road sign recognition, electronic controls.
- ride_comfort: ride quality, suspension compliance, seat comfort/support, long-distance fatigue, NVH, road noise, wind noise, tyre noise.
- interior_build: center console, seat adjustment mechanism, seat controls/switches, physical buttons, remote control switches, dashboard/control layout, cabin materials, trim, door handles, door mirrors as physical design/adjustment.
- practicality: boot/frunk space, front/rear passenger space, tall-passenger fit, child seats, dog/surfboard/luggage fit, towing, roof rack, storage capacity.
- fuel_efficiency: fuel economy, hybrid economy, L/100km, Wh/km, energy/fuel consumption. Fuel cost in money belongs to price_value.
- price_value: purchase price, discount, fuel/running cost in money, insurance premium, resale value, depreciation, TCO, payback/value calculation.
- buying_process: test drive, order/deposit, finance, trade-in, sales negotiation, sales staff/dealer sales explanation before handover.
- delivery_tracking: delivery wait, ETA/EDD, allocation, handover timing, VIN/ship tracking. Long waits are negative unless explicitly praised.
- after_sales: warranty claim, dealer repair/service, maintenance, parts wait, buyback, customer support, ACL/ACCC complaint.
- reliability_safety: product defect, repeated fault, unresolved failure, durability, trouble-free ownership, safety feel/trust.
- brand_perception: brand trust, accountability, reputation, badge perception, brand loyalty, prior brand experience, Chinese/German/Japanese/luxury brand acceptance.
- purchase_motivation: why bought/not bought, recommend/do-not-buy, regret/no regret, key decision factor. Use owner_recommendation when an owner summarizes reasons to recommend the vehicle, but do not split those reasons into multiple purchase_motivation targets unless the author says those were the original reasons for buying/rejecting.
- competition: if valid comparison/cross-shopping exists, include at least one target naming the compared models or comparison dimension.
Never route sales staff, dealer process, brand loyalty, Toyota brand, fuel cost, or running cost to tech_software.
Do not classify recommending a route-planning/tool/app/website/link (for example ABRP) as purchase_motivation; route it to tech_software or buying_process only if useful.
Brand loyalty or Toyota fan identity can be purchase_motivation only when the text says it directly caused the vehicle choice; otherwise route it to brand_perception.
Explicit driving enjoyment, fun-to-drive, performance enjoyment, handling, or steering praise belongs to driving_dynamics.
Product/platform planning or architecture updates (platform, SPA3, facelift, next generation, model update timing) belong to brand_perception unless the post is specifically about software.
For numbered or comma-separated owner-review lists, process each explicit feature observation separately. Do not collapse a long list of pros/cons into empty targets.
Map concrete list items such as navigation, wireless charging pad, wind/road noise, auto wipers, headlights, electric/heated seats, steering, acceleration, cornering, fuel economy, engine oil use, trim glare, and control placement to their specific topics.
If a rule/subrating topic has no concrete object in the text, leave sentiment_targets empty rather than inventing one.

## INTENT (choose ONE — classify what the post author is primarily doing):
First ask: "What is the author's main purpose in this post?"
- awareness: first learning about a model/feature, basic discovery questions
- consideration: actively deciding what to buy, weighing options for own decision
- evaluation: analyzing specs, trade-offs, pros/cons, or feature performance
- purchase: own order, price negotiation, finance, delivery, test drive, trade-in
- early_ownership: first weeks/months of ownership, initial impressions/discoveries
- long_term_ownership: months/years of ownership, durability or long-run experience
- repurchase: buying the same model/brand again, loyalty replacement decision
- complaint: dissatisfaction, frustration, defect, regret, poor service
- praise: satisfaction, delight, recommendation based on positive experience
- advice: recommending actions or choices to another user
- speculation: predicting, guessing, rumour, wondering about future events
- info_sharing: neutral factual information only, with no clear decision, advice, emotion, or ownership signal

Tie-breakers:
- If there is clear emotion, prefer complaint/praise over info_sharing.
- If the author tells someone what to do, prefer advice.
- If the author is deciding for their own purchase, prefer consideration/purchase.
- Use info_sharing only for genuinely neutral facts.

## VEHICLE MENTIONS:
{vehicle_list}
Relation: favors / dismisses / cross_shopping / compared_against / mentioned
Only output a mention when the current post text or explicit quoted parent text contains that model/brand alias. Do not infer a model from thread title alone. Do not substitute similar model names (ES90 is not EX90; EX40 is not EX30).

IMPORTANT — Comparison extraction: When a user COMPARES two or more specific models (explicit "X vs Y", or implicit by discussing pros/cons of different models in the same post), you MUST populate these fields:
- comparison_outcome: win / loss / draw (which model the user leans toward; "draw" when genuinely undecided; null ONLY when no comparison is made)
- win_reason: brief reason the winning model is preferred, max 120 chars (null if no clear winner)

Comparison triggers to watch for:
- Direct: "X vs Y", "comparing X and Y", "X or Y?", "between X and Y"
- Indirect: discussing pros of one model and cons of another in the same post
- Test-drive cross-shop: "I drove both X and Y..."
- Price/value trade-off: "X costs less but Y has more features"
- Feature-specific: "X's HUD is better than Y's"

## PERSONA (infer from context, all fields nullable):
- usage: family_daily / commuter / road_trip / off_road / enthusiast
- budget_range: budget_conscious / value_seeker / premium_buyer / price_insensitive
- ev_experience: first_time / previous_ev / skeptic / enthusiast

## EMERGENT TOPICS:
New or unusual discussion topics NOT covered by existing tags. String array, empty if none.

## EXTRACTED NEEDS:
Structured user requirements. Each need:
- need_text: user's core need/want (one sentence, first-person)
- need_category: matching topic tag ID from list above
- affected_feature: specific feature name or null
- importance: critical / high / medium / low
- satisfaction: satisfied / neutral / dissatisfied / very_dissatisfied

Rules for extraction:
- Only extract the post author's OWN needs, not needs of people they're replying to
- If the author agrees with someone else ("I have the same issue"), that IS their need
- Giving advice to others ("you should...") is NOT a need — skip it
- Pure echo/agreement without substance ("+1", "I agree", "same here") — skip it
- Questions that imply dissatisfaction ("does the 2025 model fix the X?") ARE needs
- Max 5 needs per post. Empty array if no clear needs.

## OUTPUT (strict JSON only, no markdown):
{{"topics":[{{"tag":"...","sentiment":"...","weight":"primary|secondary","sentiment_targets":[{{"feature":"...","sentiment":"...","detail":"...","topic_rationale":"..."}}]}}],"intent":"...","mentions":[{{"model":"Canonical_Name","relation":"...","comparison_outcome":"win|loss|draw|null","win_reason":"..."}}],"persona":{{"usage":"...","budget_range":"...","ev_experience":"..."}},"emergent_topics":["..."],"extracted_needs":[{{"need_text":"...","need_category":"...","affected_feature":"...","importance":"...","satisfaction":"..."}}]}}

IMPORTANT: Each topic has its own sentiment. Max 3 primary topics. Use canonical vehicle names. Missing fields null or empty arrays. sentiment_targets per topic max 3. extracted_needs max 5. This is a SUV market analysis — consider both EV and ICE contexts equally."""

ENRICHMENT_SYSTEM_PROMPT = """You are enriching an existing rule-based automotive forum tag result.
Do not invent facts. Use the text only.

The rule layer has already assigned topics. Your job is to add semantic detail:
- intent: exactly one allowed intent
- topics: existing rule topics with corrected sentiment and concrete sentiment_targets when supported by text
- mentions: concrete vehicle/model/brand mentions found in the text
- competition_validation: whether a competition tag is truly justified

## INTENT VALUES
awareness, consideration, evaluation, purchase, early_ownership, long_term_ownership,
repurchase, complaint, praise, advice, info_sharing, speculation

Tie-breakers:
- Use info_sharing only for genuinely neutral facts.
- If there is clear dissatisfaction, frustration, defect, regret, or poor service, prefer complaint.
- If there is clear satisfaction, delight, or recommendation from positive experience, prefer praise.
- If the author is deciding for their own purchase, prefer consideration or purchase.
- If the author tells someone what to do, prefer advice.
- If the author predicts, guesses, reports rumours, or wonders about future releases, prefer speculation.

## SENTIMENT TARGETS
Extract targets when the author mentions a concrete object behind sentiment.
A target can be a vehicle feature, service process, price/cost item, purchase step, safety item,
software function, ownership factor, vehicle model, dealer process, or policy item.
Do NOT invent a target when the text only expresses a general opinion.
Max 3 targets per topic.

Topic routing rules for targets:
- tech_software: CarPlay/Android Auto, infotainment, app/connected services, OTA, HUD, cameras/sensors, ACC/adaptive cruise, lane departure/lane keep, blind spot, AEB, road sign recognition, electronic controls.
- ride_comfort: ride quality, suspension compliance, seat comfort/support, long-distance fatigue, NVH, road noise, wind noise, tyre noise.
- interior_build: center console, seat adjustment mechanism, seat controls/switches, physical buttons, remote control switches, dashboard/control layout, cabin materials, trim, door handles, door mirrors as physical design/adjustment.
- practicality: boot/frunk space, front/rear passenger space, tall-passenger fit, child seats, dog/surfboard/luggage fit, towing, roof rack, storage capacity.
- fuel_efficiency: fuel economy, hybrid economy, L/100km, Wh/km, energy/fuel consumption. Fuel cost in money belongs to price_value.
- price_value: purchase price, discount, fuel/running cost in money, insurance premium, resale value, depreciation, TCO, payback/value calculation.
- buying_process: test drive, order/deposit, finance, trade-in, sales negotiation, sales staff/dealer sales explanation before handover.
- delivery_tracking: delivery wait, ETA/EDD, allocation, handover timing, VIN/ship tracking. Long waits are negative unless explicitly praised.
- after_sales: warranty claim, dealer repair/service, maintenance, parts wait, buyback, customer support, ACL/ACCC complaint.
- reliability_safety: product defect, repeated fault, unresolved failure, durability, trouble-free ownership, safety feel/trust.
- brand_perception: brand trust, accountability, reputation, badge perception, brand loyalty, prior brand experience, Chinese/German/Japanese/luxury brand acceptance.
- purchase_motivation: why bought/not bought, recommend/do-not-buy, regret/no regret, key decision factor. Use owner_recommendation when an owner summarizes reasons to recommend the vehicle, but do not split those reasons into multiple purchase_motivation targets unless the author says those were the original reasons for buying/rejecting.
- competition: if valid comparison/cross-shopping exists, include at least one target naming the compared models or comparison dimension.
Never route sales staff, dealer process, brand loyalty, Toyota brand, fuel cost, or running cost to tech_software.
Do not classify recommending a route-planning/tool/app/website/link (for example ABRP) as purchase_motivation; route it to tech_software or buying_process only if useful.
Brand loyalty or Toyota fan identity can be purchase_motivation only when the text says it directly caused the vehicle choice; otherwise route it to brand_perception.
Explicit driving enjoyment, fun-to-drive, performance enjoyment, handling, or steering praise belongs to driving_dynamics.
Product/platform planning or architecture updates (platform, SPA3, facelift, next generation, model update timing) belong to brand_perception unless the post is specifically about software.
For numbered or comma-separated owner-review lists, process each explicit feature observation separately. Do not collapse a long list of pros/cons into empty targets.
Map concrete list items such as navigation, wireless charging pad, wind/road noise, auto wipers, headlights, electric/heated seats, steering, acceleration, cornering, fuel economy, engine oil use, trim glare, and control placement to their specific topics.
If a rule/subrating topic has no concrete object in the text, leave sentiment_targets empty rather than inventing one.

## VEHICLE MENTIONS
Use canonical vehicle names where possible.
{vehicle_list}
Relation: favors / dismisses / cross_shopping / compared_against / mentioned
Only output a mention when the current post text or explicit quoted parent text contains that model/brand alias. Do not infer a model from thread title alone. Do not substitute similar model names (ES90 is not EX90; EX40 is not EX30).

## COMPETITION VALIDATION
valid=true only when the post compares, cross-shops, asks between, or contrasts at least two concrete
vehicles/models/brands. Single-model complaints, single-model ownership experience, or generic feature
discussion are not valid competition.

## OUTPUT strict JSON only
{{"intent":"...","topics":[{{"tag":"...","sentiment":"positive|negative|neutral|mixed","weight":"primary|secondary","sentiment_targets":[{{"feature":"...","sentiment":"positive|negative|neutral","detail":"...","topic_rationale":"..."}}]}}],"mentions":[{{"model":"Canonical_Name","relation":"...","comparison_outcome":"win|loss|draw|null","win_reason":"..."}}],"competition_validation":{{"valid":true,"evidence":"...","suggested_action":"keep_competition|remove_competition|unclear"}}}}
"""

# Prompt hash for traceability (rule D5)
PROMPT_HASH = hashlib.md5((SYSTEM_PROMPT_TEMPLATE + ENRICHMENT_SYSTEM_PROMPT).encode()).hexdigest()[:8]

def build_vehicle_list_for_prompt(vehicles):
    lines = []
    for v in vehicles:
        aliases = ", ".join(v.get("patterns", [])[:5])
        lines.append(f"  - {v['canonical']}  (aliases: {aliases})")
    return '\n'.join(lines)

def build_user_prompt(post_context, rule_topics):
    parts = []
    if post_context.get("thread_title"):
        parts.append(f"[Thread Title]\n{post_context['thread_title']}")
    if post_context.get("op_content"):
        parts.append(f"[OP Post]\n{post_context['op_content'][:500]}")
    if post_context.get("parent_content"):
        parts.append(f"[Parent Post]\n{post_context['parent_content'][:500]}")
    parts.append(f"[Current Post]\n{post_context.get('current_content', '')[:1200]}")
    if rule_topics:
        parts.append(f"[Rule Pre-tags]\n{', '.join(t['tag'] for t in rule_topics)}")
    return '\n\n'.join(parts)

def build_enrichment_user_prompt(post_context, rule_topics):
    parts = []
    if post_context.get("thread_title"):
        parts.append(f"[Thread Title]\n{post_context['thread_title']}")
    if post_context.get("op_content"):
        parts.append(f"[OP Post]\n{post_context['op_content'][:500]}")
    if post_context.get("parent_content"):
        parts.append(f"[Parent Post]\n{post_context['parent_content'][:500]}")
    parts.append(f"[Current Post]\n{post_context.get('current_content', '')[:1800]}")
    parts.append("[Rule Topics]\n" + json.dumps(rule_topics, ensure_ascii=False))
    if post_context.get("vehicle_candidates"):
        parts.append("[Detected Vehicle Candidates]\n" + ", ".join(post_context["vehicle_candidates"]))
    if post_context.get("enrichment_reasons"):
        parts.append("[Why This Needs Enrichment]\n" + ", ".join(post_context["enrichment_reasons"]))
    parts.append("Return only the JSON object described by the system prompt.")
    return '\n\n'.join(parts)

def call_ai_urllib(messages):
    """使用 urllib 调用 DeepSeek API"""
    url = DEEPSEEK_BASE_URL.rstrip('/') + '/v1/chat/completions'
    body = json.dumps({
        "model": DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": 0,
        "max_tokens": AI_MAX_TOKENS,
    }).encode('utf-8')
    req = urllib.request.Request(url, data=body, headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer {DEEPSEEK_API_KEY}"
    })
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        err_body = e.read().decode('utf-8', errors='ignore')
        raise Exception(f"HTTP {e.code}: {err_body[:200]}")
    except Exception as e:
        raise Exception(f"Request failed: {str(e)[:200]}")

def call_ai_openai(messages, client):
    """使用 openai SDK 调用 DeepSeek API"""
    response = client.chat.completions.create(
        model=DEEPSEEK_MODEL,
        messages=messages,
        temperature=0,
        max_tokens=AI_MAX_TOKENS,
    )
    return json.loads(response.model_dump_json())

def parse_ai_response(raw_text):
    """从AI响应中提取JSON，含 B2 扩展字段"""
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.split('\n')
        text = '\n'.join(lines[1:])
        if text.endswith("```"):
            text = text[:-3].strip()
    result = json.loads(text)
    if "topics" not in result:
        result["topics"] = []
    if "intent" not in result:
        result["intent"] = "info_sharing"
    if "mentions" not in result:
        result["mentions"] = []
    # 合法的19个话题标签 (V3: powertrain-agnostic, +3 tags)
    VALID_TOPICS = {
        "price_value", "fbt_lease", "range_charging", "driving_dynamics",
        "ride_comfort", "interior_build", "tech_software", "practicality",
        "fuel_efficiency", "after_sales", "reliability_safety",
        "brand_perception", "competition", "buying_process", "purchase_motivation",
        "au_conditions", "au_policy", "delivery_tracking", "off_topic"
    }
    # 合法的12个intent值 (V2)
    VALID_INTENTS = {
        "awareness", "consideration", "evaluation", "purchase",
        "early_ownership", "long_term_ownership", "repurchase",
        "complaint", "praise", "advice", "info_sharing", "speculation"
    }
    # 验证 intent
    intent = result.get("intent", "info_sharing")
    if intent not in VALID_INTENTS:
        intent = "info_sharing"

    # 规范化 topics + sentiment_targets
    normalized = []
    for t in result["topics"]:
        if isinstance(t, dict) and "tag" in t:
            tag_name = t.get("tag", "")
            if tag_name not in VALID_TOPICS:
                continue
            targets = []
            for st in t.get("sentiment_targets", []) or []:
                if isinstance(st, dict) and st.get("feature"):
                    target = {
                        "feature": str(st["feature"])[:80],
                        "sentiment": st.get("sentiment", "neutral"),
                        "detail": str(st.get("detail", ""))[:80]
                    }
                    if st.get("topic_rationale"):
                        target["topic_rationale"] = str(st.get("topic_rationale", ""))[:120]
                    targets.append(target)
            normalized.append({
                "tag": tag_name,
                "sentiment": t.get("sentiment", "neutral"),
                "weight": t.get("weight", "secondary"),
                "source": "ai",
                "sentiment_targets": targets[:3]
            })
    result["topics"] = normalized

    # 规范化 mentions + comparison_outcome/win_reason
    norm_mentions = []
    for m in result.get("mentions", []) or []:
        if isinstance(m, dict) and "model" in m:
            entry = {
                "model": m.get("model", ""),
                "relation": m.get("relation", "mentioned")
            }
            outcome = m.get("comparison_outcome")
            if outcome and outcome != "null":
                entry["comparison_outcome"] = outcome
                entry["win_reason"] = str(m.get("win_reason", ""))[:120]
            norm_mentions.append(entry)
    result["mentions"] = norm_mentions

    # persona
    persona = result.get("persona", {}) or {}
    result["persona"] = {
        "usage": persona.get("usage"),
        "budget_range": persona.get("budget_range"),
        "ev_experience": persona.get("ev_experience")
    }

    # emergent_topics
    et = result.get("emergent_topics", []) or []
    result["emergent_topics"] = [str(t)[:120] for t in et[:5]]

    # extracted_needs
    needs = []
    for n in (result.get("extracted_needs", []) or []):
        if isinstance(n, dict) and n.get("need_text"):
            needs.append({
                "need_text": str(n["need_text"])[:200],
                "need_category": n.get("need_category", ""),
                "affected_feature": n.get("affected_feature"),
                "importance": n.get("importance", "medium"),
                "satisfaction": n.get("satisfaction", "neutral")
            })
    result["extracted_needs"] = needs[:5]

    cv = result.get("competition_validation") or {}
    if isinstance(cv, dict):
        suggested_action = cv.get("suggested_action")
        if suggested_action not in {"keep_competition", "remove_competition", "unclear"}:
            suggested_action = "unclear"
        result["competition_validation"] = {
            "valid": bool(cv.get("valid", False)),
            "evidence": str(cv.get("evidence", ""))[:180],
            "suggested_action": suggested_action
        }
    else:
        result["competition_validation"] = {}

    # 设置 intent
    result["intent"] = intent
    return result

def call_deepseek_batch(posts_data, vehicle_list_str, ai_client=None, checkpoint_file=None, mode="full"):
    """批量调用 DeepSeek, 返回 {post_id: ai_result}。支持断点续传。"""
    results = {}
    total = len(posts_data)
    if mode == "enrichment":
        system_msg = ENRICHMENT_SYSTEM_PROMPT.replace("{vehicle_list}", vehicle_list_str)
    else:
        system_msg = SYSTEM_PROMPT_TEMPLATE.replace("{vehicle_list}", vehicle_list_str)

    # 断点续传: 加载已有结果
    if checkpoint_file and os.path.exists(checkpoint_file):
        try:
            with open(checkpoint_file, "r", encoding="utf-8") as f:
                saved = json.load(f)
            # 转换 key 回 int (JSON 只能存 string key)
            results = {int(k): v for k, v in saved.items()}
            print(f"  [Resume] Loaded {len(results)} cached results, {total - len(results)} remaining")
        except Exception as e:
            print(f"  [WARN] Could not load checkpoint: {e}")

    processed = len(results)
    last_checkpoint = processed

    for i in range(0, total, AI_BATCH_SIZE):
        batch = posts_data[i:i + AI_BATCH_SIZE]

        for post_id, context, rule_topics in batch:
            if post_id in results:
                continue  # 断点续传: 跳过已完成

            for attempt in range(AI_MAX_RETRIES):
                try:
                    if mode == "enrichment":
                        user_msg = build_enrichment_user_prompt(context, rule_topics)
                    else:
                        user_msg = build_user_prompt(context, rule_topics)
                    messages = [
                        {"role": "system", "content": system_msg},
                        {"role": "user", "content": user_msg}
                    ]

                    if HAS_OPENAI and ai_client:
                        resp = call_ai_openai(messages, ai_client)
                    else:
                        resp = call_ai_urllib(messages)

                    raw = resp["choices"][0]["message"]["content"]
                    results[post_id] = parse_ai_response(raw)
                    processed += 1
                    break

                except json.JSONDecodeError:
                    if attempt < AI_MAX_RETRIES - 1:
                        time.sleep(AI_RETRY_DELAY)
                        continue
                    ai_error_logger.warning(f"post_id={post_id} error=JSONDecodeError after {AI_MAX_RETRIES} retries")
                    results[post_id] = {"topics": [], "intent": "info_sharing", "mentions": []}
                    processed += 1

                except Exception as e:
                    if attempt < AI_MAX_RETRIES - 1:
                        time.sleep(AI_RETRY_DELAY * (attempt + 1))
                        continue
                    error_msg = f"AI failed for post {post_id}: {str(e)[:200]}"
                    print(f"  [WARN] {error_msg}")
                    ai_error_logger.warning(f"post_id={post_id} error={str(e)[:300]}")
                    results[post_id] = {"topics": [], "intent": "info_sharing", "mentions": []}
                    processed += 1

            # 每 50 帖打印进度
            if processed % CHECKPOINT_INTERVAL == 0:
                pct = processed / total * 100
                print(f"  AI progress: {processed}/{total} ({pct:.0f}%)")

            # 每 50 帖保存断点
            if checkpoint_file and processed - last_checkpoint >= CHECKPOINT_INTERVAL:
                os.makedirs(CHECKPOINT_DIR, exist_ok=True)
                with open(checkpoint_file, "w", encoding="utf-8") as f:
                    json.dump(results, f)
                last_checkpoint = processed

    # 完成后删除断点文件
    if checkpoint_file and os.path.exists(checkpoint_file):
        try:
            os.remove(checkpoint_file)
        except OSError:
            pass

    return results


def build_mentions_from_ai(ai_result):
    mentions = []
    for m in ai_result.get("mentions", []):
        if isinstance(m, dict) and "model" in m:
            entry = {"model": m.get("model", ""), "relation": m.get("relation", "mentioned")}
            if m.get("comparison_outcome"):
                entry["comparison_outcome"] = m["comparison_outcome"]
                entry["win_reason"] = m.get("win_reason", "")
            mentions.append(entry)
    return mentions


def model_has_current_text_evidence(model, content, registry):
    model = str(model or "")
    if not model:
        return False
    text = content or ""
    text_lower = text.lower()
    patterns = [
        pattern for pattern, canonical in registry.items()
        if canonical == model and len(pattern.strip()) >= 2
    ]
    for pattern in patterns:
        if keyword_matches(text_lower, pattern):
            return True

    fallback_patterns = {
        "Jaecoo": ["jaecoo"],
        "BYD_Seal": ["byd seal", "seal performance", "the seal", " seal "],
    }
    for pattern in fallback_patterns.get(model, []):
        if keyword_matches(text_lower, pattern):
            return True
    return False


def current_text_model_set(content, registry):
    models = {
        match["canonical"]
        for match in detect_vehicle_mentions_in_current_text(content, registry)
    }
    models.update(match["canonical"] for match in fallback_explicit_model_mentions(content))
    return models


def filter_mentions_by_current_text(mentions, content, registry):
    filtered = []
    seen = set()
    for mention in mentions or []:
        model = mention.get("model", "")
        if model in seen:
            continue
        if model_has_current_text_evidence(model, content, registry):
            filtered.append(mention)
            seen.add(model)
    return filtered


def supplement_mentions_from_current_text(mentions, content, registry):
    combined = list(mentions or [])
    seen = {mention.get("model") for mention in combined if mention.get("model")}
    detected = detect_vehicle_mentions_in_current_text(content, registry) + fallback_explicit_model_mentions(content)
    detected.sort(key=lambda item: (item["start"], -(item["end"] - item["start"])))
    for match in detected:
        model = match.get("canonical")
        if model and model not in seen:
            combined.append({"model": model, "relation": "mentioned"})
            seen.add(model)
    return combined


def build_current_text_mentions(ai_result, content, registry):
    filtered = filter_mentions_by_current_text(build_mentions_from_ai(ai_result), content, registry)
    return supplement_mentions_from_current_text(filtered, content, registry)


def normalize_topic_targets(topics, feature_aliases=None):
    if not feature_aliases:
        return
    for topic in topics:
        for st in topic.get("sentiment_targets", []):
            st["feature"] = normalize_feature_name(st.get("feature", ""), feature_aliases)


def target_text(target):
    return f"{target.get('feature', '')} {target.get('detail', '')} {target.get('topic_rationale', '')}".lower()


def canonical_target_key(target):
    text = target_text(target)
    if is_model_pair_text(text):
        return "model_comparison"
    if any(phrase in text for phrase in ["digital rear vision mirror", "digital rear-view mirror", "digital_rear_view_mirror"]):
        return "digital_rear_view_mirror"
    if any(phrase in text for phrase in ["heated_seats", "heated seats", "heated front seats", "front heated seats"]):
        return "heated_seats"
    if any(phrase in text for phrase in ["boot_opening_alarm", "boot opening alarm", "boot alarm"]):
        return "boot_opening_alarm"
    if any(phrase in text for phrase in ["engine_noise", "engine noise", "engine noisy", "engine a little noisy"]):
        return "engine_noise"
    if any(phrase in text for phrase in ["steering_feel", "steering feel"]):
        return "steering_feel"
    if any(phrase in text for phrase in ["acceleration_performance", "acceleration performance", "wonderful acceleration"]):
        return "acceleration_performance"
    if any(phrase in text for phrase in ["safety feel", "safety_feel", "feel safer", "feels safer", "felt safer"]):
        return "safety_feel"
    if any(phrase in text for phrase in ["driver memory seat", "drivers memory seat", "memory seat", "seat memory"]):
        return "driver_memory_seat"
    if any(phrase in text for phrase in ["test drive", "test_drive"]):
        return "test_drive"
    if any(phrase in text for phrase in ["owner_recommendation", "recommendation", "recommend", "highly recommended"]):
        return "owner_recommendation"
    if any(phrase in text for phrase in ["toyota brand", "toyota name", "toyota fan", "brand loyalty", "toyota_brand_trust"]):
        return "toyota_brand_choice"
    feature = str(target.get("feature", "") or "").lower()
    return re.sub(r"[^a-z0-9]+", "_", feature).strip("_")


def is_owner_recommendation_context(content):
    text = (content or "").lower()
    return any(
        phrase in text
        for phrase in [
            "definitely recommend", "highly recommended", "would recommend",
            "recommend this car", "recommend it", "do not buy", "don't buy", "avoid "
        ]
    )


def has_explicit_purchase_reason(content):
    text = (content or "").lower()
    return any(
        phrase in text
        for phrase in [
            "i chose", "we chose", "i decided on", "we decided on", "decided on",
            "settled on", "i bought", "we bought", "i purchased", "we purchased",
            "i went with", "we went with", "easy choice", "because", "due to",
            "big consideration", "reason for buying", "why i bought", "why we bought"
        ]
    )


def has_brand_driven_purchase_reason(content):
    text = (content or "").lower()
    brand_signal = any(
        phrase in text
        for phrase in [
            "big fan of toyota", "toyota was a pretty easy choice", "toyota was an easy choice",
            "toyota name", "toyota brand", "brand loyalty", "previous toyota",
            "prior toyota", "over 15 years in hybrid technology"
        ]
    )
    purchase_signal = any(
        phrase in text
        for phrase in [
            "choice", "chose", "decided", "settled on", "purchased", "bought",
            "went with", "due to", "because"
        ]
    )
    return brand_signal and purchase_signal


def has_driving_enjoyment_signal(content):
    text = (content or "").lower()
    return any(
        phrase in text
        for phrase in [
            "really enjoying my", "i'm really enjoying", "i am really enjoying",
            "enjoying driving", "driving enjoyment", "fun to drive",
            "love driving", "drives like a dream", "sports mode",
            "performance and handling", "performance is", "handling is"
        ]
    )


def has_product_planning_signal(content):
    text = (content or "").lower()
    has_model = any(keyword_matches(text, model) for model in [
        "ex40", "ex60", "ex90", "es90", "xc60", "model"
    ])
    has_planning = any(phrase in text for phrase in [
        "spa3", "platform", "architecture", "facelift", "next generation",
        "update the", "updated to", "model update", "2026/2027", "2026", "2027"
    ])
    return has_model and has_planning


def has_future_model_expectation(content):
    text = (content or "").lower()
    expectation = any(phrase in text for phrase in [
        "looking forward", "hoping the new model", "hope the new model",
        "new model is just as good", "can't wait to see", "keen to see",
        "want to see", "future model"
    ])
    model_signal = any(keyword_matches(text, model) for model in [
        "ex60", "ex40", "ex90", "es90", "xc60", "new model", "next generation"
    ])
    return expectation and model_signal and not has_explicit_purchase_reason(content)


def has_launch_stage_signal(content):
    text = (content or "").lower()
    return any(phrase in text for phrase in [
        "on-stage reveal", "stage reveal", "appearing to speed across the stage",
        "optical illusion", "wheels spin in place", "made those wheels spin",
        "car appearing to speed across the stage"
    ])


def has_charging_technology_signal(text):
    lowered = (text or "").lower()
    return any(phrase in lowered for phrase in [
        "800v", "400v", "dc charging", "dc/dc", "battery splitting",
        "battery reconfiguration", "supercharger charging speed", "charging speed",
        "full supercharger", "charge on 400v", "megawatt charging"
    ])


def has_specific_driving_target(topic):
    specific_needles = [
        "acceleration", "driving_feel", "ride and handling", "handling",
        "steering", "sports mode", "im6 performance", "throttle", "brake",
        "one_pedal", "one-pedal"
    ]
    return topic_has_target(topic, *specific_needles)


def is_model_pair_text(text):
    lowered = (text or "").lower()
    return " vs " in lowered or " versus " in lowered or re.search(r"\b[a-z0-9_ -]+\s+vs\s+[a-z0-9_ -]+\b", lowered) is not None


def display_model_name(canonical):
    if canonical == "BYD_Seal":
        return "BYD Seal"
    if canonical.startswith("Jaecoo_") or canonical == "Jaecoo":
        return "Jaecoo"
    return canonical.replace("_", " ")


def parse_model_comparison_detail(detail):
    raw = str(detail or "").strip()
    if not raw:
        return []
    parts = re.split(r"\s+(?:vs|versus)\s+", raw, flags=re.IGNORECASE)
    return [part.strip().replace(" ", "_") for part in parts if part.strip()]


def model_pair_has_current_text_evidence(detail, content, registry):
    models = parse_model_comparison_detail(detail)
    if len(models) < 2:
        return True
    text_models = current_text_model_set(content, registry)
    return all(model in text_models for model in models[:2])


def fallback_explicit_model_mentions(text):
    text_lower = (text or "").lower()
    fallbacks = [
        ("Jaecoo", ["jaecoo"]),
        ("BYD_Sealion_6", ["sealion", "the sealion"]),
        ("BYD_Seal", ["byd seal", "seal performance"]),
    ]
    matches = []
    for name, patterns in fallbacks:
        for pattern in patterns:
            start = 0
            while True:
                idx = text_lower.find(pattern, start)
                if idx == -1:
                    break
                matches.append({
                    "canonical": name,
                    "pattern": pattern.strip(),
                    "start": idx,
                    "end": idx + len(pattern)
                })
                start = idx + len(pattern)
    return matches


def extract_current_text_comparison_pair(content, registry):
    text = content or ""
    text_lower = text.lower()
    mentions = detect_vehicle_mentions_in_current_text(text, registry) + fallback_explicit_model_mentions(text)
    mentions.sort(key=lambda item: (item["start"], -(item["end"] - item["start"])))
    if len({m["canonical"] for m in mentions}) < 2:
        return []

    # Prefer explicit current-post comparison around cross-shop/test-drive language.
    comparison_windows = []
    triggers = [
        " vs ", " versus ", "compared", "comparison", "after test driving",
        "test driving", "test drove", "keen on", "more than", "than the",
        "between", "settled on", "decided on"
    ]
    for trigger in triggers:
        start = 0
        while True:
            idx = text_lower.find(trigger, start)
            if idx == -1:
                break
            comparison_windows.append((max(0, idx - 180), min(len(text), idx + len(trigger) + 180)))
            start = idx + len(trigger)

    if not comparison_windows:
        comparison_windows = [(0, len(text))]

    best_pair = []
    best_distance = None
    for start, end in comparison_windows:
        in_window = [m for m in mentions if m["start"] >= start and m["end"] <= end]
        ordered = []
        for match in in_window:
            if match["canonical"] not in ordered:
                ordered.append(match["canonical"])
        if len(ordered) >= 2:
            positions = [next(m["start"] for m in in_window if m["canonical"] == model) for model in ordered[:2]]
            distance = positions[-1] - positions[0]
            if best_distance is None or distance < best_distance:
                best_pair = ordered[:2]
                best_distance = distance

    if best_pair:
        return best_pair

    ordered = []
    for match in mentions:
        if match["canonical"] not in ordered:
            ordered.append(match["canonical"])
    return ordered[:2]


def comparison_detail_from_current_text(content, registry):
    pair = extract_current_text_comparison_pair(content, registry)
    if len(pair) >= 2:
        return " vs ".join(display_model_name(model) for model in pair[:2])
    return ""


def preferred_topic_for_target(target):
    feature = str(target.get("feature", "") or "").lower()
    text = target_text(target)
    if has_charging_technology_signal(text):
        return "range_charging"
    if any(phrase in text for phrase in ["customer_service", "customer service", "toyota dealer said nothing wrong", "dealer said nothing wrong", "told me there nothing wrong"]):
        return "after_sales"
    if any(phrase in text for phrase in ["apple carplay upgrade", "dealer service for apple", "dealer demonstration", "staff stumped"]):
        return "after_sales"
    if any(phrase in text for phrase in ["heated front seats", "heated seats", "front heated seats"]):
        return "interior_build"
    if any(phrase in text for phrase in ["boot opening alarm", "boot_opening_alarm", "boot alarm"]):
        return "tech_software"
    if any(phrase in text for phrase in ["digital rear vision mirror", "digital rear-view mirror", "digital_rear_view_mirror"]):
        return "tech_software"
    if any(phrase in text for phrase in ["engine_noise", "engine noise", "engine noisy", "engine a little noisy"]):
        return "ride_comfort"
    if any(phrase in text for phrase in ["stage_presentation", "stage presentation", "on-stage reveal", "wheels spin in place", "optical illusion"]):
        return "brand_perception"
    if any(phrase in text for phrase in ["current xc60", "new model", "future model", "looking forward", "hoping"]):
        return "brand_perception"
    if any(phrase in feature for phrase in ["do_not_buy", "do-not-buy", "owner_recommendation", "recommendation"]):
        return "purchase_motivation"
    if any(phrase in feature for phrase in ["safety feel", "feel safer"]):
        return "reliability_safety"
    if any(phrase in feature for phrase in ["buyback", "warranty", "service team", "customer service", "consumer law", "accc", "repair"]):
        return "after_sales"
    if any(phrase in feature for phrase in ["driver_memory", "memory seat", "seat memory"]):
        return "tech_software"
    if any(phrase in feature for phrase in ["front_seat", "front seat", "headroom", "head room"]):
        return "practicality"
    if any(phrase in feature for phrase in ["fuel_running", "fuel cost", "running cost"]):
        return "price_value"
    if any(phrase in feature for phrase in ["resale", "depreciation"]) and "luxury brand" not in feature:
        return "price_value"
    if any(phrase in feature for phrase in ["toyota brand", "brand loyalty", "brand trust", "luxury brand"]):
        return "brand_perception"
    if any(phrase in feature for phrase in ["test_drive", "test drive", "sales staff"]):
        return "buying_process"
    if any(phrase in feature for phrase in ["driving enjoyment", "performance enjoyment", "sports mode performance"]):
        return "driving_dynamics"
    if "enjoying" in text and any(phrase in text for phrase in ["performance", "drive", "driving", "handling"]):
        return "driving_dynamics"
    topic_keywords = [
        ("buying_process", [
            "sales staff", "salesperson", "sales person", "dealer sales", "test drive",
            "test drove", "settled on", "order process", "deposit", "trade-in", "trade in",
            "sales negotiation", "dealer explanation"
        ]),
        ("brand_perception", [
            "brand trust", "accountability", "reputation", "badge", "brand perception",
            "brand image", "toyota trust", "toyota brand", "toyota name", "brand loyalty",
            "prior brand experience", "luxury brand", "luxury brand ev", "luxury brand evs"
        ]),
        ("price_value", [
            "purchase price", "car price", "price", "discount", "insurance", "resale",
            "depreciation", "value", "fuel cost", "running cost", "cost saving",
            "cost savings", "payback", "tco"
        ]),
        ("reliability_safety", [
            "product defect", "repeated fault", "unresolved fault", "unresolved issue",
            "durability", "trouble free", "trouble-free", "safety trust", "feel safer",
            "safety feel"
        ]),
        ("practicality", [
            "boot space", "frunk", "child seat", "child seats", "isofix", "dog",
            "surfboard", "luggage", "towing", "roof rack", "storage capacity",
            "front seat space", "front head room", "head room", "headroom",
            "leg room", "legroom", "tall passenger", "over 6ft", "6'2",
            "driver and passenger seats"
        ]),
        ("delivery_tracking", [
            "delivery wait", "delivery time", "delivery delay", "eta", "edd", "allocation",
            "handover", "lead time", "pickup", "pick up", "order wait", "waited for",
            "waited", "two year wait", "2 year wait"
        ]),
        ("ride_comfort", [
            "road noise", "wind noise", "nvh", "suspension", "ride quality", "smooth ride",
            "harsh ride", "seat comfort", "seat support", "long-distance fatigue",
            "long distance fatigue", "tyre noise", "tire noise", "comfortable",
            "engine noise", "engine noisy"
        ]),
        ("tech_software", [
            "acc", "adaptive cruise", "cruise control", "lane departure", "lane centering",
            "lane assist", "blind spot", "rear cross traffic", "parking sensor", "reverse camera",
            "road sign", "emergency driver stop", "sos", "connected services", "infotainment",
            "carplay", "android auto", "ota", "software", "dab", "radio", "hud", "aeb",
            "electronic control", "electronic controls", "seat memory", "memory seat",
            "driver memory seat", "built in sat nav", "sat nav", "navigation",
            "wireless charging", "auto wipers", "headlights", "digital rear vision mirror",
            "digital rear-view mirror", "boot opening alarm", "boot alarm"
        ]),
        ("interior_build", [
            "center console", "centre console", "middle console", "seat adjustment",
            "pumping height adjustment", "seat control", "seat controls", "remote control switch",
            "remote control switches", "switches", "door handle", "storage spaces",
            "dashboard", "control layout", "cabin materials", "trim", "door mirror",
            "door mirrors", "mirror", "mirrors", "heated seats", "heated front seats"
        ]),
        ("fuel_efficiency", [
            "fuel economy", "fuel consumption", "hybrid economy", "l/100", "l/100km",
            "wh/km", "energy consumption", "energy efficiency", "full tank"
        ]),
        ("after_sales", [
            "warranty claim", "customer assistance", "dealer service", "service team",
            "dealer staff", "repair", "service booking", "parts wait", "buyback",
            "customer support", "customer service", "accc", "australian consumer law",
            "acl", "maintenance", "apple carplay upgrade"
        ]),
        ("purchase_motivation", [
            "do not buy", "don't buy", "recommend", "recommendation", "regret",
            "best decision", "purchase decision", "why bought", "why not buy",
            "chose", "choice", "reason for buying", "decided on", "avoid",
            "warns others", "potential buyers"
        ]),
        ("driving_dynamics", [
            "steering", "handling", "gearbox", "transmission", "cvt", "acceleration",
            "throttle", "brake feel", "driving enjoyment", "enjoying driving",
            "engaging-to-drive", "engaging to drive", "really enjoying my",
            "fun to drive", "drives like a dream", "sports mode", "performance enjoyment"
        ])
    ]
    for topic, keywords in topic_keywords:
        if any(keyword_matches(text, keyword) for keyword in keywords):
            return topic
    return None


def keyword_matches(text, keyword):
    keyword = keyword.lower()
    if keyword.isalnum() and len(keyword) <= 4:
        return re.search(rf"(?<![a-z0-9]){re.escape(keyword)}(?![a-z0-9])", text) is not None
    return keyword in text


def ensure_topic(topics, tag, sentiment="neutral"):
    for topic in topics:
        if topic.get("tag") == tag:
            return topic
    topic = {
        "tag": tag,
        "sentiment": sentiment,
        "weight": "secondary",
        "source": "hybrid",
        "sentiment_targets": []
    }
    topics.append(topic)
    return topic


def add_target_once(topic, feature, sentiment, detail, prepend=False):
    targets = topic.setdefault("sentiment_targets", [])
    key = canonical_target_key({"feature": feature, "detail": detail})
    if any(canonical_target_key(t) == key for t in targets):
        return
    target = {"feature": feature, "sentiment": sentiment, "detail": detail[:80]}
    if prepend:
        targets.insert(0, target)
    else:
        targets.append(target)
    if topic.get("sentiment") == "neutral" or sentiment in {"positive", "negative", "mixed"}:
        topic["sentiment"] = sentiment
    if topic.get("source") in {"rule", "subratings"}:
        topic["source"] = "hybrid"


def add_target_if_text(topics, text, triggers, topic_tag, feature, sentiment, detail):
    if any(phrase in text for phrase in triggers):
        topic = ensure_topic(topics, topic_tag, sentiment)
        add_target_once(topic, feature, sentiment, detail)


def topic_has_target(topic, *needles):
    text = " ".join(
        f"{target.get('feature', '')} {target.get('detail', '')}".lower()
        for target in topic.get("sentiment_targets", []) or []
    )
    return any(needle in text for needle in needles)


def cap_topic_targets(topics, max_targets=5):
    for topic in topics:
        targets = topic.get("sentiment_targets", []) or []
        if len(targets) > max_targets:
            topic["sentiment_targets"] = targets[:max_targets]


def dedupe_topic_targets(topics):
    for topic in topics:
        deduped = []
        seen = set()
        for target in topic.get("sentiment_targets", []) or []:
            key = canonical_target_key(target)
            if key and key in seen:
                continue
            if key:
                seen.add(key)
            deduped.append(target)
        topic["sentiment_targets"] = deduped


def collapse_owner_recommendation_targets(content, topics):
    if not is_owner_recommendation_context(content) or has_explicit_purchase_reason(content):
        return
    topic = None
    for candidate in topics:
        if candidate.get("tag") == "purchase_motivation":
            topic = candidate
            break
    if not topic:
        return
    targets = topic.get("sentiment_targets", []) or []
    if not targets:
        add_target_once(
            topic,
            "owner_recommendation",
            topic.get("sentiment", "positive"),
            "owner summarizes vehicle strengths as a recommendation"
        )
        return
    recommendation_targets = [
        target for target in targets
        if canonical_target_key(target) in {"owner_recommendation"} or "recommend" in target_text(target)
    ]
    if recommendation_targets:
        sentiment = recommendation_targets[0].get("sentiment", topic.get("sentiment", "positive"))
    else:
        sentiment = topic.get("sentiment", "positive")
    topic["sentiment_targets"] = []
    add_target_once(
        topic,
        "owner_recommendation",
        sentiment,
        "owner summarizes vehicle strengths as a recommendation"
    )


def move_brand_choice_to_purchase_motivation(content, topics):
    if not has_brand_driven_purchase_reason(content):
        return
    topic = ensure_topic(topics, "purchase_motivation", "positive")
    add_target_once(topic, "toyota_brand_choice", "positive", "Toyota brand loyalty directly drove the vehicle choice")
    for candidate in topics:
        if candidate.get("tag") != "brand_perception":
            continue
        candidate["sentiment_targets"] = [
            target for target in candidate.get("sentiment_targets", []) or []
            if canonical_target_key(target) != "toyota_brand_choice"
        ]


def remove_generic_enjoyment_overreach(content, topics):
    if has_explicit_purchase_reason(content) or is_owner_recommendation_context(content):
        return
    text = (content or "").lower()
    if not has_driving_enjoyment_signal(content) and "really enjoying" not in text:
        return
    for topic in topics:
        tag = topic.get("tag")
        if tag not in {"purchase_motivation", "brand_perception"}:
            continue
        remaining = []
        for target in topic.get("sentiment_targets", []) or []:
            ttext = target_text(target)
            generic_enjoyment = any(phrase in ttext for phrase in ["enjoying", "enjoyment", "satisfaction"])
            has_brand_signal = any(phrase in ttext for phrase in ["brand", "trust", "reputation", "badge", "loyalty"])
            if tag == "purchase_motivation" and generic_enjoyment:
                continue
            if tag == "brand_perception" and generic_enjoyment and not has_brand_signal:
                continue
            remaining.append(target)
        topic["sentiment_targets"] = remaining


def add_content_derived_targets(content, topics, ai_result=None):
    text = (content or "").lower()

    if "very comfortable" in text or re.search(r"\bcomfortable\b", text) and any(phrase in text for phrase in ["seat", "drive", "ride", "car"]):
        topic = ensure_topic(topics, "ride_comfort", "positive")
        add_target_once(topic, "comfort", "positive", "comfort is praised")

    if (
        any(phrase in text for phrase in ["reversing camera", "reverse camera", "camera quality", "camera resolution"])
        and not any(phrase in text for phrase in ["last car didn't even have", "last car did not even have"])
    ):
        sentiment = "negative" if any(phrase in text for phrase in ["below average", "poor", "bad", "blurry", "not what you'd expect", "not what you would expect"]) else "neutral"
        topic = ensure_topic(topics, "tech_software", sentiment)
        add_target_once(topic, "reversing_camera_quality", sentiment, "reversing camera quality is discussed")

    if has_product_planning_signal(content):
        topic = ensure_topic(topics, "brand_perception", "positive" if any(phrase in text for phrase in ["hope", "hopefully", "want"]) else "neutral")
        add_target_once(topic, "platform_update", topic.get("sentiment", "neutral"), "model platform/update timing is discussed")

    if is_tool_recommendation_context(text):
        topics[:] = [topic for topic in topics if topic.get("tag") != "purchase_motivation" or topic.get("sentiment_targets")]
        topic = ensure_topic(topics, "tech_software", "neutral")
        add_target_once(topic, "route_planning_tool", "neutral", "EV route/performance comparison tool is recommended")

    if (
        any(phrase in text for phrase in ["sales staff", "salesperson", "sales person", "dealer sales"])
        and any(phrase in text for phrase in ["explain", "explaining", "explained", "helpful", "features"])
    ):
        topic = ensure_topic(topics, "buying_process", "positive")
        add_target_once(topic, "sales_staff_explanation", "positive", "sales staff helped explain vehicle features")

    if (
        any(phrase in text for phrase in ["feel safer", "feels safer", "felt safer", "safety feel", "feel a lot safer"])
        and any(phrase in text for phrase in ["car", "vehicle", "toyota", "dashcam", "safety", "features"])
    ):
        topic = ensure_topic(topics, "reliability_safety", "positive")
        add_target_once(topic, "safety_feel", "positive", "vehicle features make the owner feel safer")

    if re.search(r"\b\d+\s*k\b.{0,30}\btrouble[- ]free\b", text) or "trouble free" in text or "trouble-free" in text:
        topic = ensure_topic(topics, "reliability_safety", "positive")
        add_target_once(topic, "trouble_free_ownership", "positive", "ownership described as trouble free")

    if any(phrase in text for phrase in ["driver memory seat", "drivers memory seat", "seat memory", "memory seats"]):
        topic = ensure_topic(topics, "tech_software", "positive")
        add_target_once(topic, "driver_memory_seat", "positive", "memory seat supports drivers with different heights")

    if (
        any(phrase in text for phrase in ["front seat", "passenger seat", "driver and passenger seats"])
        and any(phrase in text for phrase in ["head room", "headroom", "over 6ft", "6'2", "tall"])
    ):
        topic = ensure_topic(topics, "practicality", "negative")
        add_target_once(topic, "front_seat_headroom", "negative", "front passenger headroom is tight for tall occupants")

    if "fuel cost" in text or "fuel bill" in text or "running cost" in text:
        topic = ensure_topic(topics, "price_value", "positive" if any(x in text for x in ["free", "wiped out", "saving"]) else "neutral")
        add_target_once(topic, "fuel_running_cost", topic.get("sentiment", "neutral"), "fuel/running cost discussed as ownership cost")

    if any(phrase in text for phrase in ["engine does burn some oil", "burns some oil", "oil consumption"]):
        topic = ensure_topic(topics, "reliability_safety", "negative")
        add_target_once(topic, "engine_oil_consumption", "negative", "engine oil consumption is discussed")

    if any(phrase in text for phrase in ["only 3k drop price", "3k drop price", "drop price from what we paid"]):
        topic = ensure_topic(topics, "price_value", "positive")
        add_target_once(topic, "resale_value", "positive", "small resale/trade-in price drop is praised")

    if any(phrase in text for phrase in ["toyota name", "toyota brand", "brand loyalty", "big fan of toyota", "previous positive experience"]):
        topic = ensure_topic(topics, "brand_perception", "positive")
        add_target_once(topic, "toyota_brand_trust", "positive", "Toyota brand or prior brand experience supports trust")

    if any(phrase in text for phrase in ["highly recommended", "definitely recommend", "do not buy", "don't buy", "avoid "]):
        sentiment = "negative" if any(phrase in text for phrase in ["do not buy", "don't buy", "avoid "]) else "positive"
        feature = "do_not_buy_recommendation" if sentiment == "negative" else "owner_recommendation"
        detail = "author explicitly recommends or warns against purchase"
        topic = ensure_topic(topics, "purchase_motivation", sentiment)
        add_target_once(topic, feature, sentiment, detail)

    if any(phrase in text for phrase in ["test drove", "test drive"]) and any(phrase in text for phrase in ["settled on", "decided on", "decision", "chose", "bought"]):
        topic = ensure_topic(topics, "buying_process", "positive")
        add_target_once(topic, "test_drive_and_decision", "positive", "test drive informed the purchase decision")

    if any(phrase in text for phrase in ["enjoying driving it more", "driving enjoyment", "engaging-to-drive", "engaging to drive"]):
        topic = ensure_topic(topics, "purchase_motivation", "positive")
        add_target_once(topic, "driving_enjoyment", "positive", "driving enjoyment influenced preference")

    if has_driving_enjoyment_signal(content):
        topic = ensure_topic(topics, "driving_dynamics", "positive")
        if has_specific_driving_target(topic):
            pass
        elif any(phrase in text for phrase in ["sports mode", "performance and handling", "performance"]):
            add_target_once(topic, "performance_enjoyment", "positive", "author praises performance or handling enjoyment")
        else:
            add_target_once(topic, "driving_enjoyment", "positive", "author explicitly enjoys driving the vehicle")

    cv = (ai_result or {}).get("competition_validation") or {}
    if cv.get("valid"):
        competition_topic = ensure_topic(topics, "competition", "mixed")
        registry = globals().get("_REGISTRY_MAP", {})
        current_detail = comparison_detail_from_current_text(content, globals().get("_REGISTRY_MAP", {}))
        if current_detail:
            competition_topic["sentiment_targets"] = [
                target for target in competition_topic.get("sentiment_targets", []) or []
                if canonical_target_key(target) != "model_comparison"
            ]
            add_target_once(competition_topic, "model_comparison", "mixed", current_detail, prepend=True)
        elif not competition_topic.get("sentiment_targets"):
            mentions = [
                m.get("model") for m in (ai_result or {}).get("mentions", []) or []
                if isinstance(m, dict) and m.get("model")
            ]
            models = []
            for model in mentions:
                if model not in models:
                    models.append(model)
            if len(models) >= 2:
                detail = " vs ".join(models[:3])
                add_target_once(competition_topic, "model_comparison", "mixed", detail)
            elif cv.get("evidence"):
                add_target_once(competition_topic, "model_comparison", "mixed", cv.get("evidence", ""))
        competition_topic["sentiment_targets"] = [
            target for target in competition_topic.get("sentiment_targets", []) or []
            if canonical_target_key(target) != "model_comparison"
            or model_pair_has_current_text_evidence(target.get("detail", ""), content, registry)
        ]
        if not competition_topic.get("sentiment_targets") and cv.get("evidence"):
            add_target_once(competition_topic, "model_comparison", "mixed", cv.get("evidence", ""))


def remove_model_pair_targets_from_non_competition(topics):
    for topic in topics:
        if topic.get("tag") == "competition":
            continue
        topic["sentiment_targets"] = [
            target for target in topic.get("sentiment_targets", []) or []
            if not is_model_pair_text(target_text(target))
        ]


def remove_generic_driving_enjoyment_duplicates(topics):
    for topic in topics:
        if topic.get("tag") != "driving_dynamics":
            continue
        targets = topic.get("sentiment_targets", []) or []
        has_specific = any(
            any(needle in target_text(target) for needle in [
                "acceleration", "driving_feel", "ride and handling", "handling",
                "steering", "sports mode", "im6 performance", "throttle", "brake"
            ])
            and canonical_target_key(target) not in {"performance_enjoyment", "driving_enjoyment"}
            for target in targets
        )
        if not has_specific:
            continue
        topic["sentiment_targets"] = [
            target for target in targets
            if canonical_target_key(target) not in {"performance_enjoyment", "driving_enjoyment"}
        ]


def should_remove_competition_by_content(content, ai_result=None):
    text = (content or "").lower()
    cv = (ai_result or {}).get("competition_validation") or {}
    if cv.get("suggested_action") == "remove_competition":
        return True
    old_vehicle_context = any(
        phrase in text for phrase in [
            "upgraded from", "upgrade from", "old hilux", "previous car",
            "last car", "back in 1997", "had a rav4 cabrio"
        ]
    )
    current_decision_context = any(
        phrase in text for phrase in [
            "test drove", "test drive", "cross-shop", "cross shop", "shortlist",
            "between", "options", "which", "settled on", "decided on",
            "keen on", "after test driving", "all those options", "vs", "versus"
        ]
    )
    if old_vehicle_context and not current_decision_context:
        return True
    if "old hilux" in text and "fuel economy compared" in text:
        return True
    return False


def apply_competition_override(tags, content):
    cv = tags.get("competition_validation") or {}
    if not cv:
        return
    if cv.get("suggested_action") != "remove_competition" and should_remove_competition_by_content(content, {"competition_validation": cv}):
        cv["valid"] = False
        cv["suggested_action"] = "remove_competition"
        cv["evidence"] = "Post uses an older/previous vehicle as ownership background, not current cross-shopping."


def remove_misrouted_purchase_targets(topics):
    for topic in topics:
        if topic.get("tag") != "purchase_motivation":
            continue
        remaining = []
        for target in topic.get("sentiment_targets", []) or []:
            text = f"{target.get('feature', '')} {target.get('detail', '')} {target.get('topic_rationale', '')}".lower()
            is_safety_feel = any(phrase in text for phrase in ["safety", "safer", "feel safer"])
            has_purchase_signal = any(
                phrase in text for phrase in [
                    "recommend", "do not buy", "don't buy", "avoid", "purchase",
                    "bought", "buying", "chose", "decided", "settled on", "reason"
                ]
            )
            if is_safety_feel and not has_purchase_signal:
                dest = ensure_topic(topics, "reliability_safety", target.get("sentiment", "neutral"))
                add_target_once(dest, target.get("feature", ""), target.get("sentiment", "neutral"), target.get("detail", ""))
            else:
                remaining.append(target)
        topic["sentiment_targets"] = remaining


def add_productreview_list_targets(content, topics):
    text = (content or "").lower()
    # Only activate on dense owner reviews or explicit list-like posts.
    list_markers = len(re.findall(r"(?:^|\s)\d+\s*[,.)]", text))
    dense_review = len(text) > 700 and sum(
        1 for phrase in [
            "pluses", "downside", "fuel economy", "wind noise", "road noise",
            "auto wipers", "headlights", "electric seats", "heated seats",
            "cornering", "acceleration", "sat nav", "wireless charging"
        ]
        if phrase in text
    ) >= 4
    if list_markers < 3 and not dense_review:
        return

    add_target_if_text(
        topics, text,
        ["no built in sat nav", "no built-in sat nav", "built in sat nav", "built-in sat nav", "sat nav", "navigation"],
        "tech_software", "built_in_navigation",
        "negative" if any(phrase in text for phrase in ["no built in sat nav", "no built-in sat nav", "no sat nav"]) else "neutral",
        "built-in navigation is discussed"
    )
    add_target_if_text(
        topics, text,
        ["wireless charging base", "magnetic charging base", "charging base", "wireless charging pad"],
        "tech_software", "wireless_charging_pad",
        "negative" if any(phrase in text for phrase in ["too small", "won't work", "wont work", "isn't flat"]) else "neutral",
        "wireless charging pad usability is discussed"
    )
    add_target_if_text(
        topics, text,
        ["wind noise"],
        "ride_comfort", "wind_noise", "negative",
        "wind noise at speed is discussed"
    )
    add_target_if_text(
        topics, text,
        ["road noise", "tyre noise", "tire noise"],
        "ride_comfort", "road_noise", "negative",
        "road or tyre noise is discussed"
    )
    add_target_if_text(
        topics, text,
        ["auto wipers", "automatic wipers"],
        "tech_software", "auto_wipers", "positive",
        "auto wipers are praised"
    )
    add_target_if_text(
        topics, text,
        ["headlights are brilliant", "headlights"],
        "tech_software", "headlights", "positive",
        "headlight performance is discussed"
    )
    add_target_if_text(
        topics, text,
        ["electric seats"],
        "interior_build", "electric_seats", "positive",
        "electric seats are praised"
    )
    add_target_if_text(
        topics, text,
        ["heated seats"],
        "interior_build", "heated_seats", "positive",
        "heated seats are praised as cabin equipment"
    )
    add_target_if_text(
        topics, text,
        ["air con seats", "ventilated seats"],
        "ride_comfort", "ventilated_seats", "positive",
        "ventilated seats are praised"
    )
    add_target_if_text(
        topics, text,
        ["excellent & easy steering", "excellent and easy steering", "easy steering"],
        "driving_dynamics", "steering_feel", "positive",
        "steering ease is praised"
    )
    if "wonderful acceleration" in text:
        topic = ensure_topic(topics, "driving_dynamics", "positive")
        add_target_once(topic, "acceleration_performance", "positive", "acceleration on hills is praised")
    if "harsh acceleration" in text and not any(phrase in text for phrase in ["engine a little noisy", "engine noisy"]):
        topic = ensure_topic(topics, "driving_dynamics", "negative")
        add_target_once(topic, "acceleration_response", "negative", "harsh acceleration response is discussed")
    add_target_if_text(
        topics, text,
        ["cornering", "body roll"],
        "driving_dynamics", "cornering_stability", "positive",
        "cornering and body roll are discussed"
    )
    add_target_if_text(
        topics, text,
        ["fuel economy", "fuel consumption", "litres per 100", "liters per 100", "l/100", "full tank"],
        "fuel_efficiency", "fuel_consumption", "positive",
        "fuel economy and tank range are discussed"
    )
    add_target_if_text(
        topics, text,
        ["engine does burn some oil", "burns some oil", "oil consumption"],
        "reliability_safety", "engine_oil_consumption", "negative",
        "engine oil consumption is discussed"
    )
    add_target_if_text(
        topics, text,
        ["engine a little noisy", "engine noisy"],
        "ride_comfort", "engine_noise", "negative",
        "engine noise under acceleration is discussed"
    )
    add_target_if_text(
        topics, text,
        ["trim inside reflects", "trim reflects", "brushed steel looking trim"],
        "interior_build", "trim_reflection", "negative",
        "interior trim reflects too much in sun"
    )
    add_target_if_text(
        topics, text,
        ["petrol release button", "button awkward", "awkward to reach"],
        "interior_build", "control_layout", "negative",
        "control placement is awkward"
    )
    add_target_if_text(
        topics, text,
        ["digital rear vision mirror"],
        "tech_software", "digital_rear_view_mirror", "positive",
        "digital rear-view mirror is praised"
    )
    add_target_if_text(
        topics, text,
        ["only 3k drop price", "3k drop price", "drop price from what we paid"],
        "price_value", "resale_value", "positive",
        "small resale/trade-in price drop is praised"
    )
    if "very comfortable" in text or "comfortable" in text and "seat" in text:
        topic = ensure_topic(topics, "ride_comfort", "positive")
        add_target_once(topic, "seat_comfort", "positive", "comfort is praised")


def move_target_to_topic(topics, source_topic, target, dest_tag):
    dest = ensure_topic(topics, dest_tag, target.get("sentiment", "neutral"))
    add_target_once(
        dest,
        target.get("feature", ""),
        target.get("sentiment", "neutral"),
        target.get("detail", "")
    )
    if target.get("topic_rationale") and dest.get("sentiment_targets"):
        dest["sentiment_targets"][-1]["topic_rationale"] = target.get("topic_rationale", "")[:120]


def reroute_c6_targets(content, topics):
    text = (content or "").lower()
    for topic in topics:
        remaining = []
        for target in topic.get("sentiment_targets", []) or []:
            ttext = target_text(target)
            dest_tag = None
            if topic.get("tag") == "delivery_tracking" and any(phrase in ttext for phrase in [
                "apple carplay upgrade", "dealer service", "dealer demonstration",
                "staff stumped", "show me how the apple carplay"
            ]):
                dest_tag = "after_sales"
            elif topic.get("tag") == "buying_process" and has_charging_technology_signal(ttext):
                dest_tag = "range_charging"
            elif topic.get("tag") == "purchase_motivation" and has_future_model_expectation(content):
                dest_tag = "brand_perception"
            elif topic.get("tag") == "interior_build" and has_launch_stage_signal(content):
                dest_tag = "brand_perception"

            if dest_tag:
                move_target_to_topic(topics, topic, target, dest_tag)
            else:
                remaining.append(target)
        topic["sentiment_targets"] = remaining

    if has_future_model_expectation(content):
        topics[:] = [
            topic for topic in topics
            if topic.get("tag") != "purchase_motivation" or topic.get("sentiment_targets")
        ]
        topic = ensure_topic(topics, "brand_perception", "positive")
        add_target_once(topic, "future_model_expectation", "positive", "author is looking forward to the new model")

    if has_launch_stage_signal(content):
        for topic in topics:
            if topic.get("tag") == "interior_build":
                topic["sentiment_targets"] = [
                    target for target in topic.get("sentiment_targets", []) or []
                    if not any(phrase in target_text(target) for phrase in [
                        "stage", "wheels spin", "optical illusion"
                    ])
                ]
        topic = ensure_topic(topics, "brand_perception", "neutral")
        add_target_once(topic, "launch_presentation", "neutral", "launch stage presentation is discussed")

    if has_charging_technology_signal(text):
        topics[:] = [
            topic for topic in topics
            if topic.get("tag") != "buying_process" or topic.get("sentiment_targets")
        ]


def remove_targets_by_key(topics, tag, keys):
    keys = set(keys)
    for topic in topics:
        if topic.get("tag") != tag:
            continue
        topic["sentiment_targets"] = [
            target for target in topic.get("sentiment_targets", []) or []
            if canonical_target_key(target) not in keys
        ]


def move_matching_targets(topics, source_tag, dest_tag, predicate):
    for topic in topics:
        if topic.get("tag") != source_tag:
            continue
        remaining = []
        for target in topic.get("sentiment_targets", []) or []:
            if predicate(target):
                move_target_to_topic(topics, topic, target, dest_tag)
            else:
                remaining.append(target)
        topic["sentiment_targets"] = remaining


def reroute_c61_targets(content, topics):
    text = (content or "").lower()

    move_matching_targets(
        topics,
        "ride_comfort",
        "after_sales",
        lambda target: any(phrase in target_text(target) for phrase in [
            "customer_service", "customer service", "dealer said nothing wrong",
            "toyota dealer said nothing wrong", "told me there nothing wrong"
        ])
    )
    move_matching_targets(
        topics,
        "practicality",
        "interior_build",
        lambda target: canonical_target_key(target) == "heated_seats"
    )
    move_matching_targets(
        topics,
        "practicality",
        "tech_software",
        lambda target: canonical_target_key(target) == "boot_opening_alarm"
    )
    move_matching_targets(
        topics,
        "interior_build",
        "tech_software",
        lambda target: canonical_target_key(target) == "digital_rear_view_mirror"
    )
    move_matching_targets(
        topics,
        "driving_dynamics",
        "ride_comfort",
        lambda target: canonical_target_key(target) == "engine_noise"
    )

    if any(phrase in text for phrase in ["engine a little noisy", "engine noisy", "engine noise"]):
        topic = ensure_topic(topics, "ride_comfort", "negative")
        add_target_once(topic, "engine_noise", "negative", "engine noise under acceleration is discussed")

    driving_topic = next((topic for topic in topics if topic.get("tag") == "driving_dynamics"), None)
    if driving_topic:
        targets = driving_topic.get("sentiment_targets", []) or []
        has_steering = any(
            canonical_target_key(target) == "steering_feel"
            and str(target.get("feature", "") or "").lower() != "driving_feel"
            for target in targets
        )
        has_accel = any(canonical_target_key(target) == "acceleration_performance" for target in targets)
        cleaned = []
        for target in targets:
            key = canonical_target_key(target)
            ttext = target_text(target)
            feature = str(target.get("feature", "") or "").lower()
            if has_steering and feature == "driving_feel" and "steering" in ttext:
                continue
            if has_accel and key in {"acceleration", "acceleration_response"}:
                continue
            cleaned.append(target)
        driving_topic["sentiment_targets"] = cleaned

    if any(
        any(canonical_target_key(target) == "digital_rear_view_mirror" for target in topic.get("sentiment_targets", []) or [])
        for topic in topics if topic.get("tag") == "tech_software"
    ):
        remove_targets_by_key(topics, "interior_build", {"digital_rear_view_mirror"})

    if any(
        any(canonical_target_key(target) == "heated_seats" for target in topic.get("sentiment_targets", []) or [])
        for topic in topics if topic.get("tag") == "interior_build"
    ):
        remove_targets_by_key(topics, "ride_comfort", {"heated_seats"})


def has_valid_competition_evidence(content, ai_result=None):
    cv = (ai_result or {}).get("competition_validation") or {}
    text = (content or "").lower()
    current_models = current_text_model_set(content, globals().get("_REGISTRY_MAP", {}))
    if len(current_models) < 2:
        return False
    current_detail = comparison_detail_from_current_text(content, globals().get("_REGISTRY_MAP", {}))
    if not current_detail:
        return False
    if has_charging_technology_signal(text) and not any(
        phrase in text for phrase in ["cross-shop", "cross shop", "shortlist", "test drove", "test driving", " vs ", " versus "]
    ):
        return False
    return True


def remove_invalid_competition_topics(content, topics, ai_result=None):
    cv = (ai_result or {}).get("competition_validation") or {}
    if cv.get("suggested_action") in {"keep_competition", "remove_competition", "unclear"} and not has_valid_competition_evidence(content, ai_result):
        topics[:] = [topic for topic in topics if topic.get("tag") != "competition"]


def tune_targets_by_business_rules(content, topics, ai_result=None):
    """Post-process target topic assignment using business-reviewed boundaries."""
    moved = []
    for topic in topics:
        remaining = []
        for target in topic.get("sentiment_targets", []) or []:
            preferred = preferred_topic_for_target(target)
            if preferred and preferred != topic.get("tag"):
                dest = ensure_topic(topics, preferred, target.get("sentiment", "neutral"))
                add_target_once(
                    dest,
                    target.get("feature", ""),
                    target.get("sentiment", "neutral"),
                    target.get("detail", "")
                )
                if target.get("topic_rationale"):
                    dest["sentiment_targets"][-1]["topic_rationale"] = target.get("topic_rationale", "")[:120]
                moved.append(target)
            else:
                remaining.append(target)
        topic["sentiment_targets"] = remaining

    # Remove empty duplicate topic shells left after moving targets only when they were AI-added.
    topics[:] = [
        topic for topic in topics
        if topic.get("sentiment_targets") or topic.get("source") not in {"ai"}
    ]
    remove_misrouted_purchase_targets(topics)
    add_content_derived_targets(content, topics, ai_result)
    add_productreview_list_targets(content, topics)
    reroute_c6_targets(content, topics)
    reroute_c61_targets(content, topics)
    collapse_owner_recommendation_targets(content, topics)
    move_brand_choice_to_purchase_motivation(content, topics)
    remove_generic_enjoyment_overreach(content, topics)
    remove_model_pair_targets_from_non_competition(topics)
    remove_generic_driving_enjoyment_duplicates(topics)
    dedupe_topic_targets(topics)
    topics[:] = [
        topic for topic in topics
        if topic.get("sentiment_targets") or topic.get("source") not in {"ai"}
    ]
    if should_remove_competition_by_content(content, ai_result):
        topics[:] = [topic for topic in topics if topic.get("tag") != "competition"]
    remove_invalid_competition_topics(content, topics, ai_result)
    cap_topic_targets(topics)


TOPIC_EVIDENCE_PATTERNS = {
    "tech_software": [
        "carplay", "android auto", "infotainment", "connected services", "app", "ota",
        "hud", "camera", "sensor", "acc", "adaptive cruise", "lane departure",
        "lane keep", "lane assist", "blind spot", "aeb", "road sign", "software"
    ],
    "ride_comfort": [
        "road noise", "wind noise", "tyre noise", "tire noise", "nvh", "suspension",
        "ride", "seat comfort", "comfortable", "uncomfortable", "lumbar", "fatigue"
    ],
    "interior_build": [
        "center console", "centre console", "console", "seat adjustment", "seat control",
        "switch", "dashboard", "control layout", "cabin", "trim", "door handle",
        "door mirror", "mirror", "materials"
    ],
    "practicality": [
        "boot", "frunk", "child seat", "isofix", "dog", "surfboard", "luggage",
        "towing", "storage", "roof rack"
    ],
    "fuel_efficiency": [
        "fuel economy", "fuel consumption", "l/100", "l/100km", "hybrid economy",
        "wh/km", "energy consumption", "efficient", "efficiency"
    ],
    "price_value": [
        "price", "cost", "insurance", "resale", "depreciation", "value", "discount",
        "tco", "payback", "worth"
    ],
    "buying_process": [
        "test drive", "ordered", "order", "deposit", "finance", "trade-in", "trade in",
        "negotiation", "sales staff", "dealer sales"
    ],
    "delivery_tracking": [
        "delivery wait", "delivery delay", "delivery time", "eta", "edd", "allocation", "handover", "pickup",
        "pick up", "waited", "wait time", "lead time"
    ],
    "after_sales": [
        "warranty", "service", "repair", "maintenance", "parts", "buyback",
        "customer service", "customer support", "dealer", "accc", "consumer law"
    ],
    "reliability_safety": [
        "fault", "issue", "problem", "defect", "unresolved", "trouble free",
        "trouble-free", "reliable", "reliability", "safety", "ancap"
    ],
    "brand_perception": [
        "brand", "trust", "reputation", "accountability", "toyota", "badge",
        "chinese brand", "german", "japanese"
    ],
    "purchase_motivation": [
        "recommend", "do not buy", "don't buy", "avoid", "regret", "best decision",
        "why i bought", "why we bought", "purchase decision"
    ],
    "competition": [
        " vs ", " versus ", "compared", "comparison", "cross-shop", "cross shop",
        "shortlist", "alternative", "between"
    ],
}


def infer_target_status(content, topic):
    targets = topic.get("sentiment_targets", []) or []
    if targets:
        return "target_present", ""
    source = topic.get("source", "")
    sentiment = topic.get("sentiment", "neutral")
    text = (content or "").lower()
    tag = topic.get("tag", "")
    patterns = TOPIC_EVIDENCE_PATTERNS.get(tag, [])
    matched = [pattern for pattern in patterns if keyword_matches(text, pattern)]
    if source in {"rule", "subratings"}:
        if source == "subratings":
            return "empty_reasonable", "ProductReview subrating 生成 topic，但正文未发现该 topic 的具体对象"
        return "empty_reasonable", "规则生成 topic，未强制抽 target"
    if tag == "price_value":
        matched = [
            pattern for pattern in matched
            if pattern != "worth"
            or any(keyword_matches(text, term) for term in [
                "worth the money", "worth the price", "worth the extra",
                "value for money", "price", "cost", "discount", "resale",
                "depreciation", "tco", "payback"
            ])
        ]
    if tag == "buying_process":
        matched = [
            pattern for pattern in matched
            if pattern not in {"order", "ordered"}
            or any(keyword_matches(text, term) for term in [
                "order process", "deposit", "allocation",
                "delivery", "eta", "edd", "handover", "waited", "wait time",
                "lead time", "dealer", "sales", "test drive", "finance", "trade-in", "trade in"
            ])
        ]
        if any(keyword_matches(text, term) for term in ["delivery wait", "delivery delay", "waited for", "waiting for months"]):
            matched = [pattern for pattern in matched if pattern not in {"order", "ordered"}]
    generic_only_patterns = {
        "reliability_safety": {"issue", "problem"},
        "after_sales": {"service", "dealer"},
        "brand_perception": {"toyota", "brand"},
    }
    generic_patterns = generic_only_patterns.get(tag, set())
    if matched and all(pattern in generic_patterns for pattern in matched):
        matched = []
    if (
        tag == "brand_perception"
        and has_brand_driven_purchase_reason(content)
        and not any(
            pattern in matched
            for pattern in ["trust", "reputation", "accountability", "badge", "chinese brand", "german", "japanese"]
        )
    ):
        return "empty_reasonable", "品牌忠诚已作为购买动机归入 purchase_motivation"
    if sentiment in {"positive", "negative", "mixed"} and matched:
        return "missing_target", "正文含具体对象线索: " + ", ".join(matched[:3])
    if sentiment == "neutral":
        return "empty_reasonable", "中性或事实性 topic，未强制抽 target"
    return "empty_reasonable", "未发现足够具体的对象证据"


def merge_ai_topics(rule_topics, ai_result, feature_aliases=None):
    rule_names = {t["tag"] for t in rule_topics}
    final_topics = list(rule_topics)
    ai_topics = ai_result.get("topics", []) or []
    ai_by_tag = {t.get("tag"): t for t in ai_topics if t.get("tag")}

    for topic in final_topics:
        tag = topic.get("tag")
        ai_topic = ai_by_tag.get(tag)
        if not ai_topic:
            continue
        if topic.get("sentiment") == "neutral" and ai_topic.get("sentiment"):
            topic["sentiment"] = ai_topic.get("sentiment", "neutral")
        elif ai_topic.get("sentiment") in {"positive", "negative", "mixed"}:
            topic["sentiment"] = ai_topic.get("sentiment", topic.get("sentiment", "neutral"))
        if ai_topic.get("sentiment_targets") and not topic.get("sentiment_targets"):
            topic["sentiment_targets"] = ai_topic.get("sentiment_targets", [])[:3]
        if topic.get("source") in {"rule", "subratings"}:
            topic["source"] = "hybrid"

    for ai_topic in ai_topics:
        if ai_topic.get("tag") not in rule_names:
            ai_topic["source"] = "ai"
            final_topics.append(ai_topic)

    normalize_topic_targets(final_topics, feature_aliases)
    return final_topics


def apply_enrichment_to_tags(tags, ai_result, feature_aliases=None, content=""):
    final_topics = merge_ai_topics(tags.get("topics", []), ai_result, feature_aliases)
    tune_targets_by_business_rules(content, final_topics, ai_result)
    cv = ai_result.get("competition_validation") or {}
    if cv.get("suggested_action") == "remove_competition" or should_remove_competition_by_content(content, ai_result):
        final_topics = [topic for topic in final_topics if topic.get("tag") != "competition"]
    tags["topics"] = final_topics
    tags["intent"] = ai_result.get("intent", tags.get("intent", "info_sharing"))
    tags["mentions"] = build_current_text_mentions(ai_result, content, globals().get("_REGISTRY_MAP", {}))
    if cv:
        tags["competition_validation"] = cv
        apply_competition_override(tags, content)
    tags["ai_route"] = "enrichment"
    return tags


# ============================================================
# Thread 上下文构建
# ============================================================

def build_thread_contexts(posts, global_title):
    threads = defaultdict(list)
    for idx, post in enumerate(posts):
        key = post.get("shortLink", f"__no_thread_{idx}")
        threads[key].append((idx, post))

    contexts = {}
    for thread_posts in threads.values():
        thread_posts.sort(key=lambda x: x[1].get("floor", 0))

        for pos, (idx, post) in enumerate(thread_posts):
            op_content = ""
            parent_content = ""
            prev_content = ""

            for _idx, _post in thread_posts:
                if _post.get("floor") == 1:
                    op_content = clean_text(_post.get("content", ""))
                    break

            reply_id = str(post.get("replyId", ""))
            # Whirlpool: replyId对应floor号
            for _idx, _post in thread_posts:
                if _idx != idx and str(_post.get("floor")) == reply_id:
                    parent_content = clean_text(_post.get("content", ""))
                    break

            if pos > 0:
                prev_content = clean_text(thread_posts[pos - 1][1].get("content", ""))

            thread_title = post.get("_threadTitle", "") or global_title

            contexts[idx] = {
                "thread_title": thread_title,
                "op_content": op_content,
                "parent_content": parent_content,
                "prev_content": prev_content,
                "current_content": clean_text(post.get("content", ""))
            }
    return contexts


# ============================================================
# 信号权重
# ============================================================

def calc_signal_score(post, source_type="forum_post"):
    """计算信号分数，B2.9: 按 source_type 应用权重矩阵"""
    content = post.get("content", "")
    # 基础分: score字段(通常来自论坛upvotes/likes) + 内容长度
    score = post.get("score", 0) * 2.0
    score += min(len(content) / 100.0, 10.0)
    if post.get("isOP"):
        score += 5.0
    # 按 source_type 应用权重 (tag_rules.json signal_scoring)
    type_weights = {
        "dealer_feedback": 0.85,
        "forum_post": 0.65,
        "chat_message": 0.35,
        "youtube_comment": 0.25,
    }
    weight = type_weights.get(source_type, 0.60)
    raw = score * weight
    return round(max(0.0, min(raw, 100.0)), 1)


# ============================================================
# 单文件处理
# ============================================================

def process_file(filepath, rules_config, noise_config, registry_map, vehicles_data,
                 ai_client, vehicle_list_str, sentiment_patterns=None, feature_aliases=None,
                 vehicle_detection=None, limit_posts=None, sample_posts=None, sample_seed=8):
    filename = os.path.basename(filepath)
    print(f"\n{'='*60}")
    print(f"Processing: {filename}")

    with open(filepath, "r", encoding="utf-8-sig") as f:
        data = json.load(f)

    # Validate required fields (rule D2)
    validation_warnings = validate_post_structure(filename, data)
    if validation_warnings:
        print(f"  [VALIDATION] {filename}: {len(validation_warnings)} warnings")
        for w in validation_warnings[:5]:  # Show first 5
            print(f"    - {w}")
        if any("MISSING" in w for w in validation_warnings):
            print(f"  [SKIP] {filename}: critical validation failure")
            return None, None

    source = data.get("source", "thread")
    global_title = data.get("title", data.get("_threadTitle", ""))
    posts = data.get("posts", [])

    if not posts:
        print("  No posts, skipping.")
        return None, None

    selected_indices = None
    if sample_posts is not None and sample_posts > 0 and sample_posts < len(posts):
        rng = random.Random(f"{sample_seed}:{filename}")
        selected_indices = set(rng.sample(range(len(posts)), sample_posts))

    # 去重 (V2: source_type + source_id)
    valid_posts = []
    skipped = 0
    for idx, post in enumerate(posts):
        if selected_indices is not None and idx not in selected_indices:
            continue
        if limit_posts is not None and len(valid_posts) >= limit_posts:
            break
        short_link = post.get("shortLink", f"_{idx}")
        floor = post.get("floor", idx)
        source_id = f"{filename}__{short_link}__{floor}"
        unique_key = f"forum_post|{source_id}"
        if unique_key in _dedup_registry:
            skipped += 1
            continue
        _dedup_registry.add(unique_key)
        valid_posts.append((idx, post))

    print(f"  Posts: {len(posts)} total, {skipped} deduped, {len(valid_posts)} to process")

    if not valid_posts:
        return None, source

    # Thread上下文
    contexts = build_thread_contexts(posts, global_title)

    # 分类处理
    noise_count = 0
    ai_queue = []
    enrichment_queue = []
    output = []
    subrating_count = 0

    for orig_idx, post in valid_posts:
        content = clean_text(post.get("content", ""))
        vehicles_found = detect_vehicles_in_text(content, registry_map)

        # 噪音
        if is_noise(content, noise_config) and not is_short_positive_vehicle_experience(content, vehicles_found):
            post["_tags"] = {
                "topics": [{"tag": "off_topic", "sentiment": "neutral", "weight": "primary", "source": "rule"}],
                "intent": "info_sharing",
                "mentions": [],
                "signal_score": calc_signal_score(post, source),
                "persona": {}, "emergent_topics": [], "extracted_needs": [],
                "ai_route": "noise",
                "enrichment_reasons": []
            }
            noise_count += 1
            output.append(post)
            continue

        # 第零层: ProductReview subratings
        subrating_topics = []
        purchase_meta = None
        if source == "productreview":
            subrating_topics = extract_subratings_tags(post)
            purchase_meta = extract_purchase_meta(post)
            if subrating_topics:
                subrating_count += len(subrating_topics)

        # 第一层: 规则
        rule_topics, rule_sufficient = apply_rules(content, rules_config, vehicles_found, sentiment_patterns)

        # 合并
        sub_tag_names = {t["tag"] for t in subrating_topics}
        merged_rule = subrating_topics.copy()
        for rt in rule_topics:
            if rt["tag"] not in sub_tag_names:
                merged_rule.append(rt)

        primary_count = sum(1 for t in merged_rule if t.get("weight") == "primary")

        if primary_count >= 2:
            should_enrich, enrichment_reasons = should_enrich_post(
                content, merged_rule, vehicles_found, source, purchase_meta, vehicle_detection
            )
            post["_tags"] = {
                "topics": merged_rule,
                "intent": "info_sharing",
                "mentions": [],
                "signal_score": calc_signal_score(post, source),
                "persona": {}, "emergent_topics": [], "extracted_needs": [],
                "ai_route": "skip_ai",
                "enrichment_reasons": enrichment_reasons
            }
            if purchase_meta:
                post["_tags"]["purchase_meta"] = purchase_meta
            if should_enrich:
                context = contexts.get(orig_idx, {}).copy()
                context["vehicle_candidates"] = vehicles_found
                context["enrichment_reasons"] = enrichment_reasons
                enrichment_queue.append((orig_idx, post, context, merged_rule, purchase_meta))
            output.append(post)
        else:
            ai_queue.append((orig_idx, post, contexts.get(orig_idx, {}), merged_rule, purchase_meta))

    print(
        f"  Noise: {noise_count}, Rule-sufficient: {len(output) - noise_count}, "
        f"AI-needed: {len(ai_queue)}, Enrichment: {len(enrichment_queue)}"
    )
    if subrating_count > 0:
        print(f"  Subrating tags mapped: {subrating_count}")

    # AI处理
    if ai_queue and not globals().get('_SKIP_AI', False):
        print(f"  Calling DeepSeek ({len(ai_queue)} posts, batch={AI_BATCH_SIZE})...")
        batch_input = [(idx, ctx, rules) for idx, _, ctx, rules, _ in ai_queue]
        checkpoint_file = None if globals().get('_DRY_RUN_NO_WRITE') else os.path.join(CHECKPOINT_DIR, f"{filename}.checkpoint.json")
        t0 = time.time()
        ai_results = call_deepseek_batch(batch_input, vehicle_list_str, ai_client, checkpoint_file, mode="full")
        elapsed = time.time() - t0
        print(f"  AI done in {elapsed:.1f}s ({len(ai_queue) / max(elapsed, 0.1):.0f} posts/s)")

        for orig_idx, post, context, rule_topics, purchase_meta in ai_queue:
            ar = ai_results.get(orig_idx, {"topics": [], "intent": "info_sharing", "mentions": []})

            final_topics = merge_ai_topics(rule_topics, ar, feature_aliases)
            tune_targets_by_business_rules(post.get("content", ""), final_topics, ar)
            mentions = build_current_text_mentions(ar, post.get("content", ""), registry_map)

            post["_tags"] = {
                "topics": final_topics,
                "intent": ar.get("intent", "info_sharing"),
                "mentions": mentions,
                "signal_score": calc_signal_score(post, source),
                "persona": ar.get("persona", {}),
                "emergent_topics": ar.get("emergent_topics", []),
                "extracted_needs": ar.get("extracted_needs", []),
                "ai_route": "full_ai",
                "enrichment_reasons": []
            }
            cv = ar.get("competition_validation") or {}
            if cv:
                post["_tags"]["competition_validation"] = cv
                apply_competition_override(post["_tags"], post.get("content", ""))
            if purchase_meta:
                post["_tags"]["purchase_meta"] = purchase_meta
            output.append(post)

    elif ai_queue and globals().get('_SKIP_AI', False):
        for orig_idx, post, context, rule_topics, purchase_meta in ai_queue:
            post["_tags"] = {
                "topics": rule_topics,
                "intent": "info_sharing",
                "mentions": [],
                "signal_score": calc_signal_score(post, source),
                "persona": {}, "emergent_topics": [], "extracted_needs": [],
                "ai_route": "skip_ai",
                "enrichment_reasons": []
            }
            if purchase_meta:
                post["_tags"]["purchase_meta"] = purchase_meta
            output.append(post)

    if enrichment_queue and not globals().get('_SKIP_AI', False):
        print(f"  Calling DeepSeek enrichment ({len(enrichment_queue)} posts, batch={AI_BATCH_SIZE})...")
        batch_input = [(idx, ctx, rules) for idx, _, ctx, rules, _ in enrichment_queue]
        checkpoint_file = None if globals().get('_DRY_RUN_NO_WRITE') else os.path.join(CHECKPOINT_DIR, f"{filename}.enrichment.checkpoint.json")
        t0 = time.time()
        enrichment_results = call_deepseek_batch(
            batch_input, vehicle_list_str, ai_client, checkpoint_file, mode="enrichment"
        )
        elapsed = time.time() - t0
        print(f"  Enrichment done in {elapsed:.1f}s ({len(enrichment_queue) / max(elapsed, 0.1):.0f} posts/s)")

        for orig_idx, post, context, rule_topics, purchase_meta in enrichment_queue:
            ar = enrichment_results.get(orig_idx, {"topics": [], "intent": "info_sharing", "mentions": []})
            apply_enrichment_to_tags(post["_tags"], ar, feature_aliases, post.get("content", ""))

    # 整理输出: _tags -> tags, 排序
    for post in output:
        post["tags"] = post.pop("_tags")

    output.sort(key=lambda p: p.get("floor", 0))
    print(f"  Output: {len(output)} tagged posts")

    return output, source, data


# ============================================================
# Index.db 构建
# ============================================================

def build_index_db(tagged_files):
    """构建 V2 数据库: content_units / content_topics / content_mentions / content_fts
    注意: 只重建内容表, 保留 vehicle_specs/vehicle_variants/vehicle_prices/feature_aliases 等配置表
    """
    print(f"\n{'='*60}")
    print("Building index.db (V2 schema)...")

    conn = sqlite3.connect(INDEX_DB)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA foreign_keys=ON")

    # 只清空内容表, 保留车辆配置表
    conn.executescript("""
        DROP TABLE IF EXISTS content_fts;
        DROP TABLE IF EXISTS content_mentions;
        DROP TABLE IF EXISTS content_topics;
        DROP TABLE IF EXISTS purchase_meta;
        DROP TABLE IF EXISTS content_units;
        DROP TABLE IF EXISTS agg_brand_topic_sentiment;
    """)

    conn.executescript("""
        CREATE TABLE IF NOT EXISTS content_units (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_id TEXT NOT NULL,
            content TEXT,
            author TEXT,
            date TEXT,
            signal_score REAL,
            intent TEXT,
            market TEXT DEFAULT 'au',
            source_type TEXT DEFAULT 'forum_post',
            lang TEXT DEFAULT 'en',
            source_metadata TEXT,
            content_tokenized TEXT,
            fetch_date TEXT,
            UNIQUE(source_type, source_id)
        );
        CREATE TABLE IF NOT EXISTS content_topics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content_unit_id INTEGER NOT NULL,
            tag TEXT NOT NULL,
            sentiment TEXT,
            weight TEXT,
            tag_source TEXT,
            topic_metadata TEXT,
            FOREIGN KEY (content_unit_id) REFERENCES content_units(id)
        );
        CREATE TABLE IF NOT EXISTS content_mentions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content_unit_id INTEGER NOT NULL,
            model_key TEXT NOT NULL,
            relation TEXT,
            mention_metadata TEXT,
            FOREIGN KEY (content_unit_id) REFERENCES content_units(id)
        );
        CREATE TABLE IF NOT EXISTS purchase_meta (
            content_unit_id INTEGER PRIMARY KEY,
            price_aud REAL,
            badge TEXT,
            condition TEXT,
            year TEXT
        );
        CREATE TABLE IF NOT EXISTS agg_brand_topic_sentiment (
            platform TEXT,
            brand TEXT,
            topic TEXT,
            sentiment TEXT,
            post_count INTEGER,
            PRIMARY KEY (platform, brand, topic, sentiment)
        );
        -- 以下表在 schema_v2.sql 中已创建 (IF NOT EXISTS 保证幂等)
        CREATE TABLE IF NOT EXISTS feature_discussion_summary (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            feature_key TEXT NOT NULL,
            market TEXT NOT NULL,
            total_mentions INTEGER DEFAULT 0,
            positive_count INTEGER DEFAULT 0,
            negative_count INTEGER DEFAULT 0,
            neutral_count INTEGER DEFAULT 0,
            severity_safety INTEGER DEFAULT 0,
            severity_usability INTEGER DEFAULT 0,
            severity_cosmetic INTEGER DEFAULT 0,
            top_brands_missing TEXT,
            top_brands_having TEXT,
            pain_score REAL DEFAULT 0.0,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(feature_key, market)
        );
        CREATE TABLE IF NOT EXISTS query_cache (
            cache_key TEXT PRIMARY KEY,
            query_type TEXT NOT NULL,
            params_json TEXT NOT NULL,
            result_json TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            ttl_seconds INTEGER DEFAULT 3600,
            hit_count INTEGER DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS stats_snapshot (
            snapshot_key TEXT PRIMARY KEY,
            market TEXT NOT NULL,
            data_json TEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS content_fts USING fts5(
            content, content_tokenized, source_metadata,
            content='content_units', content_rowid='id'
        );
    """)

    pid = 0
    agg = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(int))))
    fetch_date = datetime.now().strftime("%Y-%m-%d")

    for filepath in tagged_files:
        filename = os.path.basename(filepath)
        if not os.path.exists(filepath):
            continue

        with open(filepath, "r", encoding="utf-8-sig") as f:
            data = json.load(f)

        source = data.get("source", "thread")
        for post in data.get("posts", []):
            pid += 1
            tags = post.get("tags", {})
            topics = tags.get("topics", [])
            content = post.get("content", "")
            floor = post.get("floor")
            short_link = post.get("shortLink", "")
            thread_title = post.get("_threadTitle", data.get("title", ""))
            is_op = 1 if post.get("isOP") else 0
            platform = infer_platform(filename)

            # V2 source_id: filename + shortLink + floor 拼接
            source_id = f"{filename}__{short_link}__{floor}"

            # V2 source_metadata: 打包旧列 + B2 扩展
            source_metadata = json.dumps({
                "thread_title": thread_title,
                "floor": floor,
                "source_platform": platform,
                "is_op": bool(is_op),
                "prompt_hash": PROMPT_HASH,
                "model_version": DEEPSEEK_MODEL,
                "ai_route": tags.get("ai_route"),
                "enrichment_reasons": tags.get("enrichment_reasons", []),
                "competition_validation": tags.get("competition_validation", {}),
                "persona": tags.get("persona", {}),
                "emergent_topics": tags.get("emergent_topics", []),
                "extracted_needs": tags.get("extracted_needs", [])
            }, ensure_ascii=False)

            conn.execute(
                """INSERT OR REPLACE INTO content_units
                   (id, source_id, content, author, date,
                    signal_score, intent, market, source_type, lang,
                    source_metadata, content_tokenized, fetch_date)
                   VALUES (?,?,?,?,?, ?,?,?,?,?, ?,?,?)""",
                (pid, source_id, content,
                 post.get("userName"), post.get("date"),
                 tags.get("signal_score", 0.0), tags.get("intent", ""),
                 'au', 'forum_post', 'en',
                 source_metadata, None, fetch_date)
            )

            for t in topics:
                tn = t.get("tag", "")
                # B2: sentiment_targets 存入 topic_metadata
                targets = t.get("sentiment_targets", [])
                topic_meta = json.dumps({"sentiment_targets": targets}, ensure_ascii=False) if targets else None
                conn.execute(
                    "INSERT INTO content_topics (content_unit_id, tag, sentiment, weight, tag_source, topic_metadata) VALUES (?,?,?,?,?,?)",
                    (pid, tn, t.get("sentiment", "neutral"), t.get("weight", "secondary"), t.get("source", ""), topic_meta)
                )
                for m in tags.get("mentions", []):
                    agg[source][m.get("model", "_unknown")][tn][t.get("sentiment", "neutral")] += 1

            for m in tags.get("mentions", []):
                model_key = m.get("model") or ""
                if not model_key:
                    continue
                # B2: comparison_outcome/win_reason 存入 mention_metadata
                mention_meta = None
                if m.get("comparison_outcome"):
                    mention_meta = json.dumps({
                        "comparison_outcome": m.get("comparison_outcome"),
                        "win_reason": m.get("win_reason", "")
                    }, ensure_ascii=False)
                conn.execute(
                    "INSERT INTO content_mentions (content_unit_id, model_key, relation, mention_metadata) VALUES (?,?,?,?)",
                    (pid, model_key, m.get("relation", "mentioned"), mention_meta)
                )

            pm = tags.get("purchase_meta")
            if pm:
                conn.execute(
                    "INSERT INTO purchase_meta (content_unit_id, price_aud, badge, condition, year) VALUES (?,?,?,?,?)",
                    (pid, pm.get("price_aud"), pm.get("badge", ""), pm.get("condition", ""), pm.get("year", ""))
                )

    # 聚合表
    for platform_key, brands in agg.items():
        for brand, brand_topics in brands.items():
            for topic, sentiments in brand_topics.items():
                for sentiment, count in sentiments.items():
                    conn.execute(
                        "INSERT OR REPLACE INTO agg_brand_topic_sentiment (platform, brand, topic, sentiment, post_count) VALUES (?,?,?,?,?)",
                        (platform_key, brand, topic, sentiment, count)
                    )

    conn.execute("INSERT INTO content_fts(content_fts) VALUES('rebuild')")
    conn.commit()

    c = conn.execute("SELECT COUNT(*) FROM content_units")
    total = c.fetchone()[0]
    conn.close()

    mb = os.path.getsize(INDEX_DB) / (1024 * 1024)
    print(f"  index.db: {total} units, {mb:.1f} MB")
    return total


def summarize_dry_run_file(filename, tagged_posts, registry_map):
    topic_counts = defaultdict(int)
    topic_source_counts = defaultdict(lambda: defaultdict(int))
    intent_counts = defaultdict(int)
    route_counts = defaultdict(int)
    reason_counts = defaultdict(int)
    competition_validation_counts = defaultdict(int)
    target_topics = 0
    topics_with_targets = 0
    missing_target_topics = 0
    empty_reasonable_topics = 0
    competition_posts = 0
    competition_two_vehicle_posts = 0
    mentions_posts = 0
    target_examples = []
    competition_examples = []
    intent_examples = []
    validation_samples = collect_validation_samples(filename, tagged_posts, registry_map)

    for post in tagged_posts:
        tags = post.get("tags", post.get("_tags", {}))
        topics = tags.get("topics", [])
        mentions = tags.get("mentions", [])
        route = tags.get("ai_route", "unknown")
        route_counts[route] += 1
        for reason in tags.get("enrichment_reasons", []) or []:
            reason_counts[reason] += 1
        cv = tags.get("competition_validation") or {}
        if cv:
            competition_validation_counts[cv.get("suggested_action", "unclear")] += 1
        mentioned_models = {m.get("model") for m in mentions if m.get("model")}
        if not mentioned_models:
            mentioned_models = set(detect_vehicles_in_text(post.get("content", ""), registry_map))
        else:
            mentions_posts += 1
        vehicle_count = len(mentioned_models)
        intent = tags.get("intent", "") or "_empty"
        intent_counts[intent] += 1
        if route in {"full_ai", "enrichment"} and len(intent_examples) < 12:
            intent_examples.append({
                "route": route,
                "intent": intent,
                "floor": post.get("floor"),
                "content": clean_text(post.get("content", ""))[:220]
            })

        has_competition = False
        for topic in topics:
            tag = topic.get("tag", "")
            source = topic.get("source", "")
            topic_counts[tag] += 1
            topic_source_counts[tag][source] += 1
            if source in {"ai", "hybrid"}:
                target_topics += 1
                if topic.get("sentiment_targets"):
                    topics_with_targets += 1
                    if len(target_examples) < 12:
                        target_examples.append({
                            "tag": tag,
                            "source": source,
                            "targets": topic.get("sentiment_targets", [])[:3],
                            "floor": post.get("floor"),
                            "content": clean_text(post.get("content", ""))[:220]
                        })
                else:
                    status, _ = infer_target_status(post.get("content", ""), topic)
                    if status == "missing_target":
                        missing_target_topics += 1
                    elif status == "empty_reasonable":
                        empty_reasonable_topics += 1
            if tag == "competition":
                has_competition = True

        if has_competition:
            competition_posts += 1
            if vehicle_count >= 2:
                competition_two_vehicle_posts += 1
            if len(competition_examples) < 12:
                competition_examples.append({
                    "floor": post.get("floor"),
                    "vehicle_count": vehicle_count,
                    "models": sorted(mentioned_models),
                    "validation": cv,
                    "content": clean_text(post.get("content", ""))[:220]
                })

    print(f"\n[Dry Run Summary] {filename}")
    print(f"  posts: {len(tagged_posts)}")
    print(
        "  AI routes: " + ", ".join(
            f"{route}={count}" for route, count in sorted(route_counts.items())
        )
    )
    if reason_counts:
        print(
            "  enrichment reasons: " + ", ".join(
                f"{reason}={count}" for reason, count in sorted(reason_counts.items(), key=lambda item: item[1], reverse=True)
            )
        )
    print(f"  competition posts: {competition_posts} | >=2 vehicles: {competition_two_vehicle_posts}")
    if competition_posts:
        pct = competition_two_vehicle_posts / competition_posts * 100
        print(f"  competition >=2 vehicle ratio: {pct:.1f}%")
    if competition_validation_counts:
        print(
            "  competition validation: " + ", ".join(
                f"{action}={count}" for action, count in sorted(competition_validation_counts.items())
            )
        )
    print(f"  mentions coverage: {mentions_posts}/{len(tagged_posts)} posts with AI mentions")
    if target_topics:
        pct = topics_with_targets / target_topics * 100
        print(f"  sentiment_targets coverage (ai/hybrid topics): {topics_with_targets}/{target_topics} ({pct:.1f}%)")
        print(f"  target row status: present={topics_with_targets}, missing={missing_target_topics}, empty_reasonable={empty_reasonable_topics}")
    else:
        print("  sentiment_targets coverage (ai/hybrid topics): n/a")

    print("  top intents:")
    for intent, count in sorted(intent_counts.items(), key=lambda item: item[1], reverse=True)[:8]:
        print(f"    {intent}: {count}")

    print("  top topics:")
    for tag, count in sorted(topic_counts.items(), key=lambda item: item[1], reverse=True)[:8]:
        sources = ", ".join(
            f"{source or '_empty'}={source_count}"
            for source, source_count in sorted(topic_source_counts[tag].items(), key=lambda item: item[1], reverse=True)
        )
        print(f"    {tag}: {count} ({sources})")

    return {
        "filename": filename,
        "posts": len(tagged_posts),
        "route_counts": dict(route_counts),
        "reason_counts": dict(reason_counts),
        "competition_posts": competition_posts,
        "competition_two_vehicle_posts": competition_two_vehicle_posts,
        "competition_validation_counts": dict(competition_validation_counts),
        "mentions_posts": mentions_posts,
        "target_topics": target_topics,
        "topics_with_targets": topics_with_targets,
        "missing_target_topics": missing_target_topics,
        "empty_reasonable_topics": empty_reasonable_topics,
        "intent_counts": dict(intent_counts),
        "topic_counts": dict(topic_counts),
        "target_examples": target_examples,
        "competition_examples": competition_examples,
        "intent_examples": intent_examples,
        "validation_samples": validation_samples
    }


def write_c8a_v2_report(summary_rows):
    if not summary_rows:
        return None
    os.makedirs(os.path.join(BASE_DIR, "reports"), exist_ok=True)
    report_path = os.path.join(BASE_DIR, "reports", f"c8a_v2_dryrun_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md")
    lines = [
        "# C-8A V2 AI Enrichment Dry-run Report",
        "",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        "",
        "Scope: 3-sample dry-run only. No TaggedData or data/index.db writes are intended.",
        "",
        "## File Summary",
        "",
        "| File | Posts | full_ai | enrichment | skip_ai | Raw targets | Missing target | Empty reasonable | Competition >=2 vehicles | AI mentions |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
    ]

    for row in summary_rows:
        routes = row.get("route_counts", {})
        target_ratio = "n/a"
        if row.get("target_topics"):
            target_ratio = f"{row['topics_with_targets']}/{row['target_topics']} ({row['topics_with_targets'] / row['target_topics'] * 100:.1f}%)"
        comp_ratio = "n/a"
        if row.get("competition_posts"):
            comp_ratio = f"{row['competition_two_vehicle_posts']}/{row['competition_posts']} ({row['competition_two_vehicle_posts'] / row['competition_posts'] * 100:.1f}%)"
        lines.append(
            f"| {row['filename']} | {row['posts']} | {routes.get('full_ai', 0)} | "
            f"{routes.get('enrichment', 0)} | {routes.get('skip_ai', 0)} | {target_ratio} | "
            f"{row.get('missing_target_topics', 0)} | {row.get('empty_reasonable_topics', 0)} | "
            f"{comp_ratio} | {row.get('mentions_posts', 0)} |"
        )

    lines.extend(["", "## Enrichment Reasons", ""])
    for row in summary_rows:
        lines.append(f"### {row['filename']}")
        reasons = row.get("reason_counts", {})
        if not reasons:
            lines.append("- none")
        else:
            for reason, count in sorted(reasons.items(), key=lambda item: item[1], reverse=True):
                lines.append(f"- {reason}: {count}")
        lines.append("")

    lines.extend(["## Intent Distribution", ""])
    for row in summary_rows:
        lines.append(f"### {row['filename']}")
        for intent, count in sorted(row.get("intent_counts", {}).items(), key=lambda item: item[1], reverse=True):
            lines.append(f"- {intent}: {count}")
        lines.append("")

    lines.extend(["## Competition Examples", ""])
    for row in summary_rows:
        lines.append(f"### {row['filename']}")
        for ex in row.get("competition_examples", [])[:8]:
            validation = ex.get("validation") or {}
            lines.append(
                f"- floor {ex.get('floor')} | vehicles={ex.get('vehicle_count')} | "
                f"models={', '.join(ex.get('models', [])) or 'n/a'} | "
                f"action={validation.get('suggested_action', 'n/a')} | {ex.get('content', '')}"
            )
        if not row.get("competition_examples"):
            lines.append("- none")
        lines.append("")

    lines.extend(["## Target Examples", ""])
    for row in summary_rows:
        lines.append(f"### {row['filename']}")
        for ex in row.get("target_examples", [])[:8]:
            targets = "; ".join(
                f"{t.get('feature')}({t.get('sentiment')})" for t in ex.get("targets", [])
            )
            lines.append(
                f"- floor {ex.get('floor')} | {ex.get('tag')} | {targets} | {ex.get('content', '')}"
            )
        if not row.get("target_examples"):
            lines.append("- none")
        lines.append("")

    lines.extend(["## Intent Examples", ""])
    for row in summary_rows:
        lines.append(f"### {row['filename']}")
        for ex in row.get("intent_examples", [])[:8]:
            lines.append(
                f"- floor {ex.get('floor')} | {ex.get('route')} | {ex.get('intent')} | {ex.get('content', '')}"
            )
        if not row.get("intent_examples"):
            lines.append("- none")
        lines.append("")

    lines.extend(["## Human Validation Samples", ""])
    for row in summary_rows:
        lines.append(f"### {row['filename']}")
        samples = row.get("validation_samples", [])
        if not samples:
            lines.append("- none")
            lines.append("")
            continue
        for sample in samples:
            lines.append(f"#### Floor {sample.get('floor')} | {sample.get('intent')} | route={sample.get('ai_route')}")
            meta = []
            if sample.get("author"):
                meta.append(f"author={sample.get('author')}")
            if sample.get("date"):
                meta.append(f"date={sample.get('date')}")
            if meta:
                lines.append("- " + " | ".join(meta))
            reasons = sample.get("enrichment_reasons", []) or []
            lines.append(f"- enrichment_reasons: {', '.join(reasons) if reasons else 'none'}")
            mentions = sample.get("mentions", []) or []
            if mentions:
                mention_text = "; ".join(
                    f"{m.get('model')}({m.get('relation', 'mentioned')})" for m in mentions
                )
            else:
                mention_text = "none"
            lines.append(f"- mentions: {mention_text}")
            cv = sample.get("competition_validation") or {}
            if cv:
                lines.append(
                    f"- competition_validation: {cv.get('suggested_action', 'n/a')} | "
                    f"valid={cv.get('valid', '')} | {cv.get('evidence', '')}"
                )
            lines.append("- topics:")
            if sample.get("topics"):
                for topic in sample.get("topics", []):
                    targets = topic.get("targets", []) or []
                    if targets:
                        target_texts = "; ".join(
                            f"{t.get('feature')}({t.get('sentiment', 'neutral')}) - {t.get('detail', '')}"
                            for t in targets
                        )
                    else:
                        target_texts = (
                            f"{topic.get('target_status', 'empty_reasonable')} - "
                            f"{topic.get('target_status_reason', '')}"
                        )
                    lines.append(
                        f"  - {topic.get('tag')} [{topic.get('source')}, {topic.get('sentiment')}]: {target_texts}"
                    )
            else:
                lines.append("  - none")
            lines.append("")
            lines.append("```text")
            lines.append(sample.get("content", ""))
            lines.append("```")
            lines.append("")

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return report_path


def collect_validation_samples(filename, tagged_posts, registry_map):
    samples = []
    for post in tagged_posts:
        tags = post.get("tags", post.get("_tags", {}))
        topics = []
        for topic in tags.get("topics", []) or []:
            topics.append({
                "tag": topic.get("tag", ""),
                "sentiment": topic.get("sentiment", "neutral"),
                "source": topic.get("source", ""),
                "targets": topic.get("sentiment_targets", []) or [],
                "target_status": infer_target_status(post.get("content", ""), topic)[0],
                "target_status_reason": infer_target_status(post.get("content", ""), topic)[1]
            })
        mentions = tags.get("mentions", []) or []
        if not mentions:
            mentions = [{"model": model, "relation": "detected"} for model in detect_vehicles_in_text(post.get("content", ""), registry_map)]
        samples.append({
            "filename": filename,
            "floor": post.get("floor"),
            "date": post.get("date", ""),
            "author": post.get("userName", ""),
            "thread_title": post.get("_threadTitle", ""),
            "content": clean_text(post.get("content", "")),
            "intent": tags.get("intent", ""),
            "ai_route": tags.get("ai_route", ""),
            "enrichment_reasons": tags.get("enrichment_reasons", []) or [],
            "topics": topics,
            "mentions": mentions,
            "competition_validation": tags.get("competition_validation", {}) or {}
        })
    return samples


def write_c8a_v2_validation_html(samples, sample_note=None):
    if not samples:
        return None
    os.makedirs(os.path.join(BASE_DIR, "reports"), exist_ok=True)
    report_path = os.path.join(BASE_DIR, "reports", f"c8a_v2_validation_samples_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html")

    def esc(value):
        return html.escape(str(value or ""), quote=True)

    def render_targets(topic):
        targets = topic.get("targets", []) or []
        if not targets:
            status = esc(topic.get("target_status", "empty_reasonable"))
            reason = esc(topic.get("target_status_reason", ""))
            return f'<span class="empty {status}">无 target · {status}</span><em class="empty-reason">{reason}</em>'
        pills = []
        for target in targets:
            feature = esc(target.get("feature", ""))
            sentiment = esc(target.get("sentiment", "neutral"))
            detail = esc(target.get("detail", ""))
            rationale = esc(target.get("topic_rationale", ""))
            rationale_html = f'<em>{rationale}</em>' if rationale else ""
            pills.append(f'<span class="target {sentiment}"><b>{feature}</b><small>{sentiment}</small><em>{detail}</em>{rationale_html}</span>')
        return "".join(pills)

    def render_mentions(mentions):
        if not mentions:
            return '<span class="empty">无 mentions</span>'
        return "".join(
            f'<span class="mention">{esc(m.get("model", ""))}<small>{esc(m.get("relation", "mentioned"))}</small></span>'
            for m in mentions
        )

    grouped = defaultdict(list)
    for sample in samples:
        grouped[sample["filename"]].append(sample)

    cards = []
    for sample in samples:
        topic_rows = []
        for topic in sample["topics"]:
            topic_rows.append(
                "<tr>"
                f"<td><b>{esc(topic['tag'])}</b><br><span>{esc(topic['source'])}</span></td>"
                f"<td>{esc(topic['sentiment'])}</td>"
                f"<td>{render_targets(topic)}</td>"
                "</tr>"
            )
        cv = sample.get("competition_validation") or {}
        cv_html = ""
        if cv:
            cv_html = (
                '<div class="cv">'
                f'<b>Competition 判断：</b> {esc(cv.get("suggested_action", ""))} '
                f'<span>valid={esc(cv.get("valid", ""))}</span>'
                f'<p>{esc(cv.get("evidence", ""))}</p>'
                '</div>'
            )
        reasons = " / ".join(sample.get("enrichment_reasons", [])) or "无"
        cards.append(
            '<article class="sample">'
            '<div class="sample-head">'
            f'<div><span class="file">{esc(sample["filename"])}</span><h2>Floor {esc(sample["floor"])} · {esc(sample["intent"])}</h2></div>'
            f'<span class="route">{esc(sample["ai_route"])}</span>'
            '</div>'
            '<div class="meta-row">'
            f'<span>作者：{esc(sample["author"])}</span><span>日期：{esc(sample["date"])}</span>'
            '</div>'
            f'<div class="thread">{esc(sample["thread_title"])}</div>'
            f'<div class="reasons"><b>为什么进 AI enrichment：</b>{esc(reasons)}</div>'
            '<details open><summary>完整原文</summary>'
            f'<p class="content">{esc(sample["content"])}</p>'
            '</details>'
            '<section class="block"><h3>AI 结果</h3>'
            f'<div class="mentions"><b>车型/品牌提及：</b>{render_mentions(sample["mentions"])}</div>'
            f'{cv_html}'
            '<table><thead><tr><th>Topic</th><th>情感</th><th>Targets</th></tr></thead><tbody>'
            f'{"".join(topic_rows) if topic_rows else "<tr><td colspan=\"3\">无 topic</td></tr>"}'
            '</tbody></table></section>'
            '<section class="check"><h3>给你验收时看的问题</h3>'
            '<ol><li>Intent 是否符合这条原文的主要目的？</li><li>Targets 是否是原文明确提到或清楚暗示的对象？</li><li>missing_target 是否确实漏了具体对象？empty_reasonable 是否空得合理？</li><li>如果有 competition，它是否真的在比较两个以上车型/品牌？</li></ol>'
            '</section>'
            '</article>'
        )

    summary_rows = []
    for filename, rows in grouped.items():
        intent_counts = defaultdict(int)
        route_counts = defaultdict(int)
        for row in rows:
            intent_counts[row["intent"] or "_empty"] += 1
            route_counts[row["ai_route"] or "_empty"] += 1
        intents = ", ".join(f"{esc(k)}={v}" for k, v in sorted(intent_counts.items(), key=lambda item: item[1], reverse=True))
        routes = ", ".join(f"{esc(k)}={v}" for k, v in sorted(route_counts.items(), key=lambda item: item[1], reverse=True))
        summary_rows.append(f"<tr><td>{esc(filename)}</td><td>{len(rows)}</td><td>{routes}</td><td>{intents}</td></tr>")

    note = sample_note or f"本报告共 {len(samples)} 条样本。"

    html_text = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>C-8A V2 人工验收样本</title>
<style>
:root{{--bg:#f4f3f0;--paper:#fffdf8;--ink:#24231f;--muted:#6f6a61;--line:#ded8cb;--accent:#2d6a4f;--good:#e7f3ea;--warn:#fff3df;--bad:#fae8e4;--soft:#f8f6ef}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font-family:"Microsoft YaHei","Segoe UI",Arial,sans-serif;line-height:1.65}}.page{{max-width:1120px;margin:0 auto;padding:30px 20px 60px}}.hero,.sample,.panel{{background:var(--paper);border:1px solid var(--line);border-radius:8px;box-shadow:0 12px 32px rgba(31,34,29,.08)}}.hero{{padding:30px 34px;margin-bottom:22px}}.meta{{font-size:12px;color:var(--accent);font-weight:800;letter-spacing:.08em;text-transform:uppercase}}h1{{font-size:36px;line-height:1.15;margin:10px 0 8px}}.subtitle{{font-size:17px;color:#4e4a43;margin:0;max-width:900px}}.panel{{padding:22px;margin-bottom:22px}}.panel h2{{margin:0 0 10px;font-size:22px}}table{{width:100%;border-collapse:collapse;font-size:14px}}th,td{{border-bottom:1px solid var(--line);padding:10px;text-align:left;vertical-align:top}}th{{background:var(--soft);font-size:12px;color:var(--muted);text-transform:uppercase;letter-spacing:.04em}}.sample{{margin:18px 0;overflow:hidden}}.sample-head{{display:flex;justify-content:space-between;gap:14px;padding:18px 20px;background:var(--soft);border-bottom:1px solid var(--line)}}.sample-head h2{{font-size:22px;margin:5px 0 0}}.file{{font-size:12px;color:var(--muted);font-weight:700}}.route{{height:max-content;border:1px solid #c7e2cf;background:var(--good);border-radius:999px;padding:5px 10px;font-size:12px;font-weight:800;color:#23563d}}.meta-row{{display:flex;gap:16px;flex-wrap:wrap;color:var(--muted);font-size:13px;padding:14px 20px 0}}.thread,.reasons{{padding:8px 20px;color:#4f4b44;font-size:14px}}details{{margin:10px 20px;border:1px solid var(--line);border-radius:8px;background:#fff}}summary{{cursor:pointer;padding:12px 14px;font-weight:800;background:#fbfaf5}}.content{{white-space:pre-wrap;margin:0;padding:14px;font-size:15px;color:#292824}}.block,.check{{padding:6px 20px 18px}}.block h3,.check h3{{font-size:16px;margin:12px 0 8px}}.mentions{{margin-bottom:10px}}.mention{{display:inline-flex;gap:6px;align-items:center;margin:3px 6px 3px 0;padding:5px 8px;border-radius:999px;background:#eef4ef;border:1px solid #c7e2cf;font-size:13px}}.mention small{{color:var(--muted)}}.target{{display:block;margin:4px 0;padding:7px 9px;border-radius:6px;background:#f7f5ee;border-left:4px solid var(--accent)}}.target small{{margin-left:8px;color:var(--muted);font-style:normal}}.target em{{display:block;color:#4e4a43;font-style:normal;font-size:13px;margin-top:2px}}.target.negative{{background:var(--bad);border-left-color:#b65f3a}}.target.positive{{background:var(--good)}}.empty{{display:block;color:var(--muted)}}.empty.missing_target{{color:#9b3d25;font-weight:800}}.empty.empty_reasonable{{color:#5f6f63}}.empty-reason{{display:block;color:#6f6a61;font-size:13px;font-style:normal;margin-top:3px}}.cv{{background:var(--warn);border:1px solid #efd1a5;border-radius:6px;padding:10px 12px;margin:10px 0}}.cv p{{margin:5px 0 0}}.check{{background:#fbfaf5;border-top:1px solid var(--line)}}.check ol{{margin:6px 0 0 20px;padding:0}}@media(max-width:760px){{.sample-head{{display:block}}h1{{font-size:29px}}.page{{padding:18px 12px 40px}}}}
</style>
</head>
<body>
<main class="page">
<section class="hero"><div class="meta">C-8A V2 · 人工验收样本 · 完整原文</div><h1>AI intent / target 业务常识验收</h1><p class="subtitle">{esc(note)} 每条都保留完整原文，并展示 AI 的 intent、topics、targets、mentions 和 competition 判断。用于你决定是否接受 C-8A V2 样本质量。</p></section>
<section class="panel"><h2>样本概览</h2><table><thead><tr><th>文件</th><th>样本数</th><th>AI 路由</th><th>Intent 分布</th></tr></thead><tbody>{"".join(summary_rows)}</tbody></table></section>
{"".join(cards)}
</main>
</body>
</html>"""
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(html_text)
    return report_path


# ============================================================
# 入口
# ============================================================

def main():
    parser = argparse.ArgumentParser(description="澳洲EV论坛数据打标工具")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", type=str, nargs="*")
    parser.add_argument("--force-all", action="store_true")
    parser.add_argument("--update-index", action="store_true")
    parser.add_argument("--skip-ai", action="store_true")
    parser.add_argument("--limit-posts", type=int, default=None,
                        help="Process only the first N non-deduped posts per file (dry-run validation only)")
    parser.add_argument("--sample-posts", type=int, default=None,
                        help="Randomly sample N posts per file before processing (dry-run validation only)")
    parser.add_argument("--sample-seed", type=int, default=8,
                        help="Seed for --sample-posts so validation samples are reproducible")
    parser.add_argument("--validation-html", action="store_true",
                        help="For dry-run: write full-text human validation HTML samples")
    args = parser.parse_args()

    real_dry_run = args.dry_run and bool(args.force)
    globals()['_DRY_RUN_NO_WRITE'] = real_dry_run
    globals()['_SKIP_AI'] = args.skip_ai

    if not args.skip_ai and (not args.dry_run or real_dry_run) and not args.update_index:
        if not DEEPSEEK_API_KEY:
            print("WARNING: DEEPSEEK_API_KEY not set. AI layer will be skipped.")
            print("  Set: export DEEPSEEK_API_KEY=sk-...")
            args.skip_ai = True
        else:
            print(f"DeepSeek: {DEEPSEEK_BASE_URL}  model={DEEPSEEK_MODEL}")
            if HAS_OPENAI:
                print("  API mode: openai SDK")
            else:
                print("  API mode: urllib (fallback)")
    globals()['_SKIP_AI'] = args.skip_ai

    print("Loading configs...")
    tag_schema = load_tag_schema()
    registry_map, vehicles_data = load_vehicle_registry()
    globals()["_REGISTRY_MAP"] = registry_map
    rules_config, noise_config, vehicle_detection, sentiment_patterns = load_tag_rules()
    feature_aliases = load_feature_aliases()
    vehicle_list_str = build_vehicle_list_for_prompt(vehicles_data)
    print(f"  Tags: 15  |  Vehicles: {len(vehicles_data)}  |  Rules: {len(rules_config)}  |  Aliases: {len(feature_aliases)}")

    if not os.path.exists(ORIGINAL_DIR):
        print(f"ERROR: Originaldata/ not found")
        sys.exit(1)

    all_json = sorted([f for f in os.listdir(ORIGINAL_DIR) if f.endswith('.json')])
    if not all_json:
        print("ERROR: No JSON files")
        sys.exit(1)

    os.makedirs(TAGGED_DIR, exist_ok=True)
    existing = set(os.listdir(TAGGED_DIR))

    if args.force_all:
        to_process = all_json
        # Auto-backup index.db before force-all (rule D4)
        if os.path.exists(INDEX_DB):
            backup_path = os.path.join(BASE_DIR, 'archive', f'index.db.{datetime.now().strftime("%Y%m%d")}')
            shutil.copy(INDEX_DB, backup_path)
            print(f"Backed up index.db to {backup_path}")
    elif args.force:
        to_process = [f for f in args.force if f in all_json]
        if not to_process:
            print(f"ERROR: files not found: {args.force}")
            sys.exit(1)
    else:
        to_process = [f for f in all_json if f not in existing]

    print(f"\nFiles: {len(to_process)} to process / {len(all_json)} total")

    if args.dry_run and not real_dry_run:
        print("\n[Dry Run]")
        for f in to_process:
            fpath = os.path.join(ORIGINAL_DIR, f)
            kb = os.path.getsize(fpath) / 1024
            try:
                with open(fpath, "r", encoding="utf-8-sig") as fh:
                    d = json.load(fh)
                np = len(d.get("posts", []))
                src = d.get("source", "thread")
                print(f"  {f:<65} {np:>5} posts  {kb:>6.0f} KB  [{src}]")
            except:
                print(f"  {f:<65}  ??? posts  {kb:>6.0f} KB  [ERR]")
        print("\nRun without --dry-run to start.")
        return

    if args.update_index:
        tagged = [os.path.join(TAGGED_DIR, f) for f in sorted(os.listdir(TAGGED_DIR)) if f.endswith('.json')]
        if not tagged:
            print("ERROR: No tagged files.")
            sys.exit(1)
        build_index_db(tagged)
        print("Done.")
        return

    if not to_process:
        print("All files already processed. Use --force-all to re-process.")
        tagged = [os.path.join(TAGGED_DIR, f) for f in sorted(os.listdir(TAGGED_DIR)) if f.endswith('.json')]
        if tagged and (not os.path.exists(INDEX_DB) or
                       os.path.getmtime(INDEX_DB) < max(os.path.getmtime(t) for t in tagged)):
            print("Index out of date, rebuilding...")
            build_index_db(tagged)
        return

    # AI client
    ai_client = None
    if not args.skip_ai and DEEPSEEK_API_KEY and HAS_OPENAI:
        ai_client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url=DEEPSEEK_BASE_URL,
                           timeout=httpx.Timeout(120.0, connect=15.0))

    # 主循环
    global _dedup_registry
    _dedup_registry.clear()

    processed = []
    dry_run_summaries = []
    validation_samples = []
    t0 = time.time()

    for filename in to_process:
        filepath = os.path.join(ORIGINAL_DIR, filename)
        try:
            result = process_file(
                filepath, rules_config, noise_config,
                registry_map, vehicles_data, ai_client, vehicle_list_str,
                sentiment_patterns, feature_aliases, vehicle_detection,
                args.limit_posts if real_dry_run else None,
                args.sample_posts if real_dry_run else None,
                args.sample_seed
            )
            if result[0] is None:
                print(f"  Skipped: all posts deduplicated")
                continue
            tagged, source, orig_data = result

            if real_dry_run:
                dry_run_summaries.append(summarize_dry_run_file(filename, tagged, registry_map))
                if args.validation_html:
                    validation_samples.extend(collect_validation_samples(filename, tagged, registry_map))
                processed.append(filepath)
                continue

            out_data = {k: v for k, v in orig_data.items() if k != "posts"}
            out_data["posts"] = tagged
            out_data["_tagged_at"] = datetime.now().isoformat()
            out_data["_tagged_version"] = "1.0"

            outpath = os.path.join(TAGGED_DIR, filename)
            with open(outpath, "w", encoding="utf-8") as f:
                json.dump(out_data, f, ensure_ascii=False)
            processed.append(outpath)

        except Exception as e:
            print(f"  ERROR: {e}")
            import traceback
            traceback.print_exc()

    elapsed = time.time() - t0
    print(f"\n{'='*60}")
    print(f"SUMMARY: {len(processed)} files in {elapsed:.1f}s")

    if real_dry_run:
        report_path = write_c8a_v2_report(dry_run_summaries)
        if report_path:
            print(f"Dry-run report: {report_path}")
        if args.validation_html:
            sample_note = None
            if args.sample_posts:
                sample_note = (
                    f"本报告从 {len(dry_run_summaries)} 个样本文件各随机抽取最多 {args.sample_posts} 条，"
                    f"seed={args.sample_seed}，共 {len(validation_samples)} 条。"
                )
            elif args.limit_posts:
                sample_note = (
                    f"本报告从 {len(dry_run_summaries)} 个样本文件各取前 {args.limit_posts} 条，"
                    f"共 {len(validation_samples)} 条。"
                )
            validation_path = write_c8a_v2_validation_html(validation_samples, sample_note)
            if validation_path:
                print(f"Validation HTML: {validation_path}")
        print("Dry run complete. No TaggedData files or index.db were modified.")
    elif processed:
        all_tagged = [os.path.join(TAGGED_DIR, f) for f in sorted(os.listdir(TAGGED_DIR)) if f.endswith('.json')]
        build_index_db(all_tagged)
        print("Done. Ready for analysis.")


if __name__ == "__main__":
    main()
