#!/usr/bin/env python3
"""
Configdata YAML → vehicle_specs 表 导入脚本
==============================================
读取 Configdata/*.yaml, 写入 index.db 的 vehicle_specs / vehicle_variants 表

用法:
  python load_configdata.py              # 全量导入 (覆盖已有数据)
  python load_configdata.py --dry-run    # 预览不写入
  python load_configdata.py --file ModelY_data.yaml  # 仅导入指定文件
"""

import os, sys, json, sqlite3, argparse, yaml
from datetime import date

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # project root
CONFIG_DIR = os.path.join(BASE_DIR, "Configdata")
INDEX_DB = os.path.join(BASE_DIR, "data", "index.db")

# Standard feature names from vehicle_specs_schema.yaml
STANDARD_FEATURES = {
    # 驾驶辅助
    "adaptive_cruise_control", "lane_keep_assist", "blind_spot_monitor",
    "auto_park", "driver_attention_monitor", "surround_view_camera",
    "forward_collision_warning", "traffic_sign_recognition", "auto_emergency_braking",
    # 座舱显示
    "hud", "digital_instrument_cluster", "large_center_screen",
    "passenger_screen", "rear_seat_screen", "wireless_apple_carplay", "wireless_android_auto",
    # 座椅
    "heated_seats", "ventilated_seats", "massage_seats", "power_seats",
    "memory_seats", "lumbar_support", "heated_rear_seats", "foldable_rear_seats",
    "premium_upholstery",
    # 空调/热管理
    "heat_pump", "multi_zone_climate", "rear_ac_vents", "preconditioning",
    # 天窗/玻璃
    "panoramic_roof", "sunroof", "power_sunshade", "acoustic_glass",
    "privacy_glass", "electrochromic_roof",
    # 灯光
    "matrix_headlights", "auto_high_beam", "ambient_lighting", "welcome_light",
    # 音响
    "premium_audio", "entry_audio",
    # 底盘/悬挂
    "adaptive_suspension", "sport_suspension", "adjustable_ride_height", "off_road_mode",
    # 拖拽
    "tow_bar", "tow_package",
    # 便利性
    "powered_tailgate", "kick_sensor_tailgate", "wireless_phone_charger",
    "usb_c_ports", "frunk", "keyless_entry", "remote_climate_control",
    "dashcam", "roof_rails",
    # 安全
    "curtain_airbags", "rear_cross_traffic_alert", "door_exit_warning",
    "tyre_pressure_monitor", "isofix",
    # EV特定
    "v2l", "ota",
}


def validate_variant(variant, canonical_name, filepath):
    """Validate variant data. Returns list of warning strings."""
    warnings = []
    variant_name = variant.get("name", "unnamed")

    # Check price > 0
    price = variant.get("price_aud")
    if price is not None and (not isinstance(price, (int, float)) or price <= 0):
        warnings.append(f"[{canonical_name}/{variant_name}] invalid price_aud: {price}")
    elif price is None:
        warnings.append(f"[{canonical_name}/{variant_name}] missing price_aud")

    # Check features are in standard list
    for feat_type in ["features_standard", "features_notable_missing"]:
        features = variant.get(feat_type, [])
        for f in features:
            if isinstance(f, str) and f not in STANDARD_FEATURES:
                warnings.append(f"[{canonical_name}/{variant_name}] unknown feature '{f}' in {feat_type}")

    # Check optional features
    for opt in variant.get("features_optional", []):
        if isinstance(opt, dict):
            opt_name = opt.get("name", "unnamed option")
            for f in opt.get("includes", []):
                if isinstance(f, str) and f not in STANDARD_FEATURES:
                    warnings.append(f"[{canonical_name}/{variant_name}/{opt_name}] unknown feature '{f}' in includes")

    # Check numeric fields are positive
    for num_field in ["battery_kwh", "range_wltp_km", "acceleration_0_100",
                       "top_speed_kmh", "dc_charge_kw", "seating",
                       "tow_capacity_kg", "ground_clearance_mm", "boot_space_l"]:
        val = variant.get(num_field)
        if val is not None and (not isinstance(val, (int, float)) or val < 0):
            warnings.append(f"[{canonical_name}/{variant_name}] negative {num_field}: {val}")

    return warnings


def load_yaml(path):
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

def guess_market(filename, data):
    """推断 market: au / th"""
    fname = filename.lower()
    if "australia" in fname or "_au" in fname:
        return "au"
    if "thailand" in fname or "_th" in fname:
        return "th"
    # fallback: 检查文件内容
    notes = str(data.get("notes", "")).lower()
    if "australia" in notes or "aud" in notes or "australian" in notes:
        return "au"
    # default
    return "au"

def import_file(filepath, db, dry_run=False):
    data = load_yaml(filepath)
    filename = os.path.basename(filepath)
    vehicles = data.get("vehicles", [])
    stats = {"specs": 0, "variants": 0}

    for v in vehicles:
        # Validate vehicle-level fields
        if not v.get("canonical_name"):
            print(f"  [ERROR] Missing canonical_name in {filename}, skipping")
            continue
        if not v.get("brand"):
            print(f"  [WARNING] {v['canonical_name']}: missing brand")
        if v.get("target_price_range_aud"):
            prices = v["target_price_range_aud"]
            if len(prices) == 2:
                if prices[0] <= 0 or prices[1] <= 0 or prices[0] > prices[1]:
                    print(f"  [WARNING] {v['canonical_name']}: invalid price range {prices}")

        canonical = v["canonical_name"]
        market = guess_market(filename, v)

        # Upsert vehicle_specs
        db.execute("""
            INSERT INTO vehicle_specs
                (canonical_name, display_name, brand, category, segment, market,
                 market_position, target_price_range_low, target_price_range_high,
                 notes, source_document, data_verified_by, last_verified_date, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(canonical_name, market) DO UPDATE SET
                display_name=excluded.display_name, brand=excluded.brand,
                category=excluded.category, segment=excluded.segment,
                market_position=excluded.market_position,
                target_price_range_low=excluded.target_price_range_low,
                target_price_range_high=excluded.target_price_range_high,
                notes=excluded.notes, source_document=excluded.source_document,
                data_verified_by=excluded.data_verified_by,
                last_verified_date=excluded.last_verified_date,
                updated_at=CURRENT_TIMESTAMP
        """, (
            canonical, v.get("display_name", canonical), v.get("brand", ""),
            v.get("category", "EV"), v.get("segment", ""), market,
            v.get("market_position", ""),
            v["target_price_range_aud"][0] if v.get("target_price_range_aud") else None,
            v["target_price_range_aud"][1] if v.get("target_price_range_aud") else None,
            v.get("notes", ""), os.path.splitext(filename)[0] + ".pdf",
            "ca_zh", str(date.today())
        ))

        # Get spec_id
        spec_id = db.execute(
            "SELECT id FROM vehicle_specs WHERE canonical_name=? AND market=?",
            (canonical, market)
        ).fetchone()[0]
        stats["specs"] += 1

        # Upsert each variant
        for var in v.get("variants", []):
            # Validate variant before import (rule D2)
            variant_warnings = validate_variant(var, canonical, filepath)
            if variant_warnings:
                print(f"  [VALIDATION] {canonical}:")
                for w in variant_warnings:
                    print(f"    WARNING: {w}")

            db.execute("""
                INSERT INTO vehicle_variants
                    (spec_id, variant_name, price_aud, price_note, drivetrain,
                     battery_kwh, range_wltp_km, acceleration_0_100, top_speed_kmh,
                     dc_charge_kw, seating, tow_capacity_kg, ground_clearance_mm,
                     boot_space_l, launch_date, facelift_date, special_note,
                     features_standard, features_optional, features_notable_missing)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(spec_id, variant_name) DO UPDATE SET
                    price_aud=excluded.price_aud, price_note=excluded.price_note,
                    drivetrain=excluded.drivetrain, battery_kwh=excluded.battery_kwh,
                    range_wltp_km=excluded.range_wltp_km,
                    acceleration_0_100=excluded.acceleration_0_100,
                    top_speed_kmh=excluded.top_speed_kmh,
                    dc_charge_kw=excluded.dc_charge_kw,
                    seating=excluded.seating,
                    tow_capacity_kg=excluded.tow_capacity_kg,
                    ground_clearance_mm=excluded.ground_clearance_mm,
                    boot_space_l=excluded.boot_space_l,
                    launch_date=excluded.launch_date,
                    facelift_date=excluded.facelift_date,
                    special_note=excluded.special_note,
                    features_standard=excluded.features_standard,
                    features_optional=excluded.features_optional,
                    features_notable_missing=excluded.features_notable_missing
            """, (
                spec_id, var.get("name", ""),
                var.get("price_aud"), var.get("price_note", ""),
                var.get("drivetrain", ""),
                var.get("battery_kwh"), var.get("range_wltp_km"),
                var.get("acceleration_0_100"), var.get("top_speed_kmh"),
                var.get("dc_charge_kw"), var.get("seating", 5),
                var.get("tow_capacity_kg"), var.get("ground_clearance_mm"),
                var.get("boot_space_l"),
                var.get("launch_date", ""), var.get("facelift_date", ""),
                var.get("special_note", ""),
                json.dumps(var.get("features_standard", [])),
                json.dumps(var.get("features_optional", [])),
                json.dumps(var.get("features_notable_missing", []))
            ))
            stats["variants"] += 1

    return stats


def refresh_feature_discussion(db):
    """更新 feature_discussion_summary 缓存表"""
    # 从 content_topics.topic_metadata 的 sentiment_targets 中提取 feature 讨论量
    # JOIN feature_aliases 做标准化
    # JOIN vehicle_variants 检查哪些品牌有/缺失
    # 然后计算 pain_score
    # (简化版 — 先清空再重算)
    db.execute("DELETE FROM feature_discussion_summary")
    db.execute("""
        INSERT INTO feature_discussion_summary
            (feature_key, market, total_mentions, positive_count, negative_count,
             neutral_count, pain_score)
        SELECT
            fa.feature_key,
            cu.market,
            COUNT(*) as total,
            SUM(CASE WHEN ct.sentiment='positive' THEN 1 ELSE 0 END) as pos,
            SUM(CASE WHEN ct.sentiment='negative' THEN 1 ELSE 0 END) as neg,
            SUM(CASE WHEN ct.sentiment='neutral' THEN 1 ELSE 0 END) as neu,
            ROUND(
                COUNT(*) *
                (CAST(SUM(CASE WHEN ct.sentiment='negative' THEN 1 ELSE 0 END) AS REAL) / MAX(COUNT(*),1)) *
                CASE
                    WHEN MAX(json_extract(ct.topic_metadata, '$.severity'))='safety' THEN 1.0
                    WHEN MAX(json_extract(ct.topic_metadata, '$.severity'))='usability' THEN 0.7
                    ELSE 0.4
                END,
                1
            ) as pain
        FROM content_topics ct
        JOIN content_units cu ON ct.content_unit_id = cu.id
        JOIN feature_aliases fa ON ct.topic_metadata LIKE '%' || fa.alias || '%'
        WHERE ct.topic_metadata IS NOT NULL
        GROUP BY fa.feature_key, cu.market
    """)
    return db.total_changes


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Configdata YAML → DB 导入")
    p.add_argument("--dry-run", action="store_true", help="预览不写入")
    p.add_argument("--file", type=str, help="仅导入指定文件")
    p.add_argument("--refresh-discussion", action="store_true", help="导入后刷新 feature_discussion_summary")
    args = p.parse_args()

    db = sqlite3.connect(INDEX_DB)
    db.execute("PRAGMA foreign_keys = ON")

    # Check that V2 tables exist
    tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
    if "vehicle_specs" not in tables:
        print("[ERROR] vehicle_specs table not found. Run schema_v2.sql first.")
        sys.exit(1)

    files = [args.file] if args.file else sorted(
        [f for f in os.listdir(CONFIG_DIR) if f.endswith(".yaml")]
    )
    total_specs = total_variants = 0

    for fname in files:
        fpath = os.path.join(CONFIG_DIR, fname)
        if not os.path.exists(fpath):
            print(f"[SKIP] {fname} — not found")
            continue
        if args.dry_run:
            data = load_yaml(fpath)
            for v in data.get("vehicles", []):
                print(f"  {v['canonical_name']}: {len(v.get('variants',[]))} variants [{guess_market(fname, v)}]")
        else:
            stats = import_file(fpath, db, dry_run=False)
            total_specs += stats["specs"]
            total_variants += stats["variants"]
            print(f"  {fname}: {stats['specs']} specs, {stats['variants']} variants")

    if args.refresh_discussion and not args.dry_run:
        changed = refresh_feature_discussion(db)
        print(f"\nfeature_discussion_summary: {changed} rows updated")

    if args.dry_run:
        print(f"\n[DRY RUN] {len(files)} files would be imported")
    else:
        db.commit()
        print(f"\nDone: {total_specs} specs, {total_variants} variants written to index.db")
    db.close()
