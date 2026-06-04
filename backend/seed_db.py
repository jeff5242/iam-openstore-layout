"""
將 道具清單-5大維度.csv 匯入 PostgreSQL props 表。

Usage:
    # 確保 PostgreSQL 已啟動 (docker-compose up db)
    python backend/seed_db.py

    # 或指定不同的 CSV / DB
    DATABASE_URL=postgresql://... python backend/seed_db.py --csv 道具清單-5大維度.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

# 確保 backend 和 project root 都可 import
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.database import Base
from app.models.prop import Prop
from app.models.venue import Venue  # noqa: F401
from app.models.project import Project  # noqa: F401


# CSV 欄位 → Prop model 屬性對照
CSV_TO_ATTR = {
    "prop_id": "prop_id",
    "類別": "category",
    "名稱": "name",
    "可用數量": "available_qty",
    "長_cm": "length_cm",
    "寬_cm": "width_cm",
    "高_cm": "height_cm",
    "功能標籤": "function_tag",
    "電壓_V": "voltage_v",
    "功率_W": "power_w",
    "電流_A": "current_a",
    "IP適配度": "ip_affinity",
    "庫存狀態": "stock_status",
    "購入年月": "purchase_date",
    "注意事項": "notes",
    "防火材質": "fire_retardant",
    "使用類型": "usage_type",
    "建議使用次數_或_保固年限": "recommended_usage",
    "可移動性": "mobility",
}


def _ensure_columns(engine) -> None:
    """Add missing columns to existing tables (poor-man's migration)."""
    from sqlalchemy import text, inspect
    inspector = inspect(engine)
    if inspector.has_table("props"):
        existing = {col["name"] for col in inspector.get_columns("props")}
        if "圖片網址" not in existing:
            with engine.begin() as conn:
                conn.execute(text('ALTER TABLE props ADD COLUMN "圖片網址" VARCHAR'))


def seed_props(csv_path: Path, database_url: str) -> int:
    """讀取 CSV 並寫入 props 表，回傳筆數。"""
    engine = create_engine(database_url)
    Base.metadata.create_all(engine)
    _ensure_columns(engine)

    with open(csv_path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows: list[dict] = []
        for row in reader:
            prop_data = {}
            for csv_col, attr in CSV_TO_ATTR.items():
                val = row.get(csv_col, "").strip()
                prop_data[attr] = val if val else None
            rows.append(prop_data)

    with Session(engine) as session:
        session.execute(text("DELETE FROM props"))
        for data in rows:
            session.add(Prop(**data))
        session.commit()

    return len(rows)


def seed_venues(database_url: str) -> int:
    """將 engine/venues/*.json 匯入 venues 表。"""
    engine = create_engine(database_url)
    venues_dir = ROOT / "engine" / "venues"
    if not venues_dir.exists():
        return 0

    count = 0
    with Session(engine) as session:
        for json_file in venues_dir.glob("*.json"):
            with open(json_file, encoding="utf-8") as f:
                data = json.load(f)
            venue_name = data.get("venue_name", json_file.stem)
            existing = session.query(Venue).filter(Venue.name == venue_name).first()
            if existing:
                existing.dimensions_json = data.get("dimensions")
                existing.entrances_json = data.get("entrances")
                existing.obstacles_json = data.get("obstacles")
                existing.electrical_json = data.get("electrical")
                existing.ip_zones_json = data.get("ip_zones")
                existing.wall_segments_json = data.get("wall_segments")
            else:
                venue = Venue(
                    name=venue_name,
                    dimensions_json=data.get("dimensions"),
                    entrances_json=data.get("entrances"),
                    obstacles_json=data.get("obstacles"),
                    electrical_json=data.get("electrical"),
                    ip_zones_json=data.get("ip_zones"),
                    wall_segments_json=data.get("wall_segments"),
                )
                session.add(venue)
            count += 1
        session.commit()

    return count


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed database from CSV and venue JSONs")
    parser.add_argument(
        "--csv",
        default=str(ROOT / "道具清單-5大維度.csv"),
        help="道具 CSV 路徑",
    )
    args = parser.parse_args()

    database_url = os.environ.get(
        "DATABASE_URL",
        "postgresql://postgres:postgres@localhost:5432/iam_layout",
    )
    # Fly.io Postgres uses "postgres://" but SQLAlchemy requires "postgresql://"
    if database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql://", 1)

    print(f"📦 Database: {database_url}")
    print(f"📄 CSV: {args.csv}")

    prop_count = seed_props(Path(args.csv), database_url)
    print(f"✅ 匯入 {prop_count} 筆道具")

    venue_count = seed_venues(database_url)
    print(f"✅ 匯入 {venue_count} 個場地")

    print("🎉 Seed 完成！")


if __name__ == "__main__":
    main()
