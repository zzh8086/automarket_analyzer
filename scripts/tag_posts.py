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

import os, sys, json, re, sqlite3, argparse, time, shutil, urllib.request, urllib.error, hashlib, logging, httpx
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


# ============================================================
# 车型检测
# ============================================================

def detect_vehicles_in_text(text, registry):
    found = set()
    text_lower = text.lower()
    for pattern_lower, canonical in registry.items():
        if pattern_lower in text_lower:
            found.add(canonical)
    return list(found)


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
            if kw.lower() in content_lower:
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
- delivery_tracking: Whirlpool-specific: VIN assignment, ship/vessel tracking, EDD updates, port docking.

### Noise:
- off_topic: low-effort replies, meme-only, link-only, no substance.

## SENTIMENT (per topic): positive / negative / neutral / mixed
IMPORTANT: price complaints are NEGATIVE not neutral. "Overpriced", "not worth the money", "rip-off" = negative. Insurance shock = negative. Long service wait = negative.

## SENTIMENT TARGETS (per topic):
Extract targets when the author mentions a concrete object behind the sentiment.
A target can be a vehicle feature, service process, price/cost item, purchase step, safety item, software function, or ownership factor.
Required when topic sentiment is positive or negative AND the text names or clearly implies a concrete object being praised/criticised.
Do NOT invent a target when the post only expresses a general opinion without a concrete object.
- feature: common name like "HUD", "suspension", "glass roof", "heated seats", "360 camera", "towing", "battery", "charging speed", "steering", "gearbox", "fuel economy", "ANCAP", "warranty", "insurance premium", "service cost", "dealer experience", "delivery time", "finance rate", "trade-in value", "ordering process", "resale value", "running costs", "TCO", "FBT savings"
- sentiment: positive / negative / neutral
- detail: short quote or paraphrase (max 80 chars)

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
{{"topics":[{{"tag":"...","sentiment":"...","weight":"primary|secondary","sentiment_targets":[{{"feature":"...","sentiment":"...","detail":"..."}}]}}],"intent":"...","mentions":[{{"model":"Canonical_Name","relation":"...","comparison_outcome":"win|loss|draw|null","win_reason":"..."}}],"persona":{{"usage":"...","budget_range":"...","ev_experience":"..."}},"emergent_topics":["..."],"extracted_needs":[{{"need_text":"...","need_category":"...","affected_feature":"...","importance":"...","satisfaction":"..."}}]}}

IMPORTANT: Each topic has its own sentiment. Max 3 primary topics. Use canonical vehicle names. Missing fields null or empty arrays. sentiment_targets per topic max 3. extracted_needs max 5. This is a SUV market analysis — consider both EV and ICE contexts equally."""

# Prompt hash for traceability (rule D5)
PROMPT_HASH = hashlib.md5(SYSTEM_PROMPT_TEMPLATE.encode()).hexdigest()[:8]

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
                    targets.append({
                        "feature": str(st["feature"])[:80],
                        "sentiment": st.get("sentiment", "neutral"),
                        "detail": str(st.get("detail", ""))[:80]
                    })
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

    # 设置 intent
    result["intent"] = intent
    return result

def call_deepseek_batch(posts_data, vehicle_list_str, ai_client=None, checkpoint_file=None):
    """批量调用 DeepSeek, 返回 {post_id: ai_result}。支持断点续传。"""
    results = {}
    total = len(posts_data)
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
                 ai_client, vehicle_list_str, sentiment_patterns=None, feature_aliases=None):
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

    # 去重 (V2: source_type + source_id)
    valid_posts = []
    skipped = 0
    for idx, post in enumerate(posts):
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
    output = []
    subrating_count = 0

    for orig_idx, post in valid_posts:
        content = clean_text(post.get("content", ""))

        # 噪音
        if is_noise(content, noise_config):
            post["_tags"] = {
                "topics": [{"tag": "off_topic", "sentiment": "neutral", "weight": "primary", "source": "rule"}],
                "intent": "info_sharing",
                "mentions": [],
                "signal_score": calc_signal_score(post, source),
                "persona": {}, "emergent_topics": [], "extracted_needs": []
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
        vehicles_found = detect_vehicles_in_text(content, registry_map)
        rule_topics, rule_sufficient = apply_rules(content, rules_config, vehicles_found, sentiment_patterns)

        # 合并
        sub_tag_names = {t["tag"] for t in subrating_topics}
        merged_rule = subrating_topics.copy()
        for rt in rule_topics:
            if rt["tag"] not in sub_tag_names:
                merged_rule.append(rt)

        primary_count = sum(1 for t in merged_rule if t.get("weight") == "primary")

        if primary_count >= 2:
            post["_tags"] = {
                "topics": merged_rule,
                "intent": "info_sharing",
                "mentions": [],
                "signal_score": calc_signal_score(post, source),
                "persona": {}, "emergent_topics": [], "extracted_needs": []
            }
            if purchase_meta:
                post["_tags"]["purchase_meta"] = purchase_meta
            output.append(post)
        else:
            ai_queue.append((orig_idx, post, contexts.get(orig_idx, {}), merged_rule, purchase_meta))

    print(f"  Noise: {noise_count}, Rule-sufficient: {len(output) - noise_count}, AI-needed: {len(ai_queue)}")
    if subrating_count > 0:
        print(f"  Subrating tags mapped: {subrating_count}")

    # AI处理
    if ai_queue and not globals().get('_SKIP_AI', False):
        print(f"  Calling DeepSeek ({len(ai_queue)} posts, batch={AI_BATCH_SIZE})...")
        batch_input = [(idx, ctx, rules) for idx, _, ctx, rules, _ in ai_queue]
        checkpoint_file = None if globals().get('_DRY_RUN_NO_WRITE') else os.path.join(CHECKPOINT_DIR, f"{filename}.checkpoint.json")
        t0 = time.time()
        ai_results = call_deepseek_batch(batch_input, vehicle_list_str, ai_client, checkpoint_file)
        elapsed = time.time() - t0
        print(f"  AI done in {elapsed:.1f}s ({len(ai_queue) / max(elapsed, 0.1):.0f} posts/s)")

        for orig_idx, post, context, rule_topics, purchase_meta in ai_queue:
            ar = ai_results.get(orig_idx, {"topics": [], "intent": "info_sharing", "mentions": []})

            rule_names = {t["tag"] for t in rule_topics}
            final_topics = list(rule_topics)

            # AI补充情感
            ai_sentiments = {t["tag"]: t.get("sentiment", "neutral") for t in ar.get("topics", [])}
            for t in final_topics:
                if t["tag"] in ai_sentiments and t.get("sentiment") == "neutral":
                    t["sentiment"] = ai_sentiments[t["tag"]]
                if t["source"] == "rule" and t["tag"] in {x["tag"] for x in ar.get("topics", [])}:
                    t["source"] = "hybrid"

            # AI新增话题
            for at in ar.get("topics", []):
                if at["tag"] not in rule_names:
                    at["source"] = "ai"
                    # B2.2: normalize sentiment_targets features
                    if feature_aliases:
                        for st in at.get("sentiment_targets", []):
                            st["feature"] = normalize_feature_name(st.get("feature", ""), feature_aliases)
                    final_topics.append(at)

            # B2.2: also normalize rule/hybrid topic sentiment_targets (if any added later)
            if feature_aliases:
                for t in final_topics:
                    for st in t.get("sentiment_targets", []):
                        st["feature"] = normalize_feature_name(st.get("feature", ""), feature_aliases)

            mentions = []
            for m in ar.get("mentions", []):
                if isinstance(m, dict) and "model" in m:
                    entry = {"model": m.get("model", ""), "relation": m.get("relation", "mentioned")}
                    if m.get("comparison_outcome"):
                        entry["comparison_outcome"] = m["comparison_outcome"]
                        entry["win_reason"] = m.get("win_reason", "")
                    mentions.append(entry)

            post["_tags"] = {
                "topics": final_topics,
                "intent": ar.get("intent", "info_sharing"),
                "mentions": mentions,
                "signal_score": calc_signal_score(post, source),
                "persona": ar.get("persona", {}),
                "emergent_topics": ar.get("emergent_topics", []),
                "extracted_needs": ar.get("extracted_needs", [])
            }
            if purchase_meta:
                post["_tags"]["purchase_meta"] = purchase_meta
            output.append(post)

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
    target_topics = 0
    topics_with_targets = 0
    competition_posts = 0
    competition_two_vehicle_posts = 0

    for post in tagged_posts:
        tags = post.get("tags", post.get("_tags", {}))
        topics = tags.get("topics", [])
        mentions = tags.get("mentions", [])
        mentioned_models = {m.get("model") for m in mentions if m.get("model")}
        if not mentioned_models:
            mentioned_models = set(detect_vehicles_in_text(post.get("content", ""), registry_map))
        vehicle_count = len(mentioned_models)
        intent_counts[tags.get("intent", "") or "_empty"] += 1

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
            if tag == "competition":
                has_competition = True

        if has_competition:
            competition_posts += 1
            if vehicle_count >= 2:
                competition_two_vehicle_posts += 1

    print(f"\n[Dry Run Summary] {filename}")
    print(f"  posts: {len(tagged_posts)}")
    print(f"  competition posts: {competition_posts} | >=2 vehicles: {competition_two_vehicle_posts}")
    if competition_posts:
        pct = competition_two_vehicle_posts / competition_posts * 100
        print(f"  competition >=2 vehicle ratio: {pct:.1f}%")
    if target_topics:
        pct = topics_with_targets / target_topics * 100
        print(f"  sentiment_targets coverage (ai/hybrid topics): {topics_with_targets}/{target_topics} ({pct:.1f}%)")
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
    args = parser.parse_args()

    real_dry_run = args.dry_run and bool(args.force)
    globals()['_DRY_RUN_NO_WRITE'] = real_dry_run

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

    print("Loading configs...")
    tag_schema = load_tag_schema()
    registry_map, vehicles_data = load_vehicle_registry()
    rules_config, noise_config, _, sentiment_patterns = load_tag_rules()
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
    t0 = time.time()

    for filename in to_process:
        filepath = os.path.join(ORIGINAL_DIR, filename)
        try:
            result = process_file(
                filepath, rules_config, noise_config,
                registry_map, vehicles_data, ai_client, vehicle_list_str,
                sentiment_patterns, feature_aliases
            )
            if result[0] is None:
                print(f"  Skipped: all posts deduplicated")
                continue
            tagged, source, orig_data = result

            if real_dry_run:
                summarize_dry_run_file(filename, tagged, registry_map)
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
        print("Dry run complete. No TaggedData files or index.db were modified.")
    elif processed:
        all_tagged = [os.path.join(TAGGED_DIR, f) for f in sorted(os.listdir(TAGGED_DIR)) if f.endswith('.json')]
        build_index_db(all_tagged)
        print("Done. Ready for analysis.")


if __name__ == "__main__":
    main()
