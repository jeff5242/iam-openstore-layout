"""
排版規則 — 從三個實際平配圖歸納的道具放置規則

規則來源：
  - 駁二 P3 倉庫（大型，3 IP）
  - 松菸藝異空間（小型，1 IP）
  - 夢時代（中型，2 IP）

每條規則包含：
  - 適用的道具功能標籤
  - 偏好放置位置（相對於入口、牆面、場地中心）
  - 優先級（數字越小越優先放置）
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Position(Enum):
    """道具偏好放置位置（相對於入口方向）。"""
    NEAR_ENTRANCE = "near_entrance"
    ALONG_WALL = "along_wall"
    CENTER = "center"
    MIDWAY = "midway"
    FAR_END = "far_end"
    FAR_CORNER = "far_corner"
    OPPOSITE_ENTRANCE = "opposite_entrance"


class PropCategory(Enum):
    """道具功能分類。"""
    LANDMARK = "landmark"
    SALES_SHELF = "sales_shelf"
    EXPERIENCE = "experience"
    GACHA = "gacha"
    CHECKOUT = "checkout"
    DISPLAY = "display"
    UTILITY = "utility"
    PHOTO_SPOT = "photo_spot"


@dataclass(frozen=True)
class PlacementRule:
    """單一道具分類的放置規則。"""
    category: PropCategory
    preferred_positions: tuple[Position, ...]
    along_wall: bool
    near_power: bool
    priority: int
    min_clearance_cm: int = 80
    max_per_venue: int | None = None
    notes: str = ""


# ── 從三個場地平配圖歸納的規則 ────────────────────────────

PLACEMENT_RULES: tuple[PlacementRule, ...] = (
    # ── 第一層：走廊牆壁（定義走道結構）──
    PlacementRule(
        category=PropCategory.SALES_SHELF,
        preferred_positions=(Position.ALONG_WALL,),
        along_wall=True,
        near_power=False,
        priority=1,
        notes="沿牆層架最先放：它們是走廊的「牆壁」，定義走道結構",
    ),
    PlacementRule(
        category=PropCategory.DISPLAY,
        preferred_positions=(Position.NEAR_ENTRANCE, Position.ALONG_WALL),
        along_wall=True,
        near_power=True,
        priority=2,
        notes="主視覺/LED燈殼字沿牆面，入口附近或正對面",
    ),
    # ── 第二層：收銀台（走廊中段固定位置）──
    PlacementRule(
        category=PropCategory.CHECKOUT,
        preferred_positions=(Position.CENTER, Position.MIDWAY),
        along_wall=False,
        near_power=True,
        priority=3,
        notes="收銀台放走廊中段，不擋動線但容易找到",
    ),
    # ── 第三層：設備（扭蛋/拍貼/體驗）──
    PlacementRule(
        category=PropCategory.GACHA,
        preferred_positions=(Position.NEAR_ENTRANCE, Position.MIDWAY),
        along_wall=False,
        near_power=True,
        priority=4,
        notes="扭蛋機放入口附近，高週轉設施路人隨手操作快速消費",
    ),
    PlacementRule(
        category=PropCategory.EXPERIENCE,
        preferred_positions=(Position.NEAR_ENTRANCE, Position.FAR_END),
        along_wall=True,
        near_power=True,
        priority=5,
        notes="拍貼機靠牆放（硬性規則），俯拍/DIY放深處延長停留",
    ),
    # ── 第四層：景觀吸引點（走廊轉角+停留廣場）──
    PlacementRule(
        category=PropCategory.LANDMARK,
        preferred_positions=(Position.MIDWAY, Position.FAR_END),
        along_wall=False,
        near_power=False,
        priority=6,
        min_clearance_cm=150,
        notes="FRP 放走廊轉角/中段引流，周圍留 150cm 停留廣場讓觀眾拍照",
    ),
    PlacementRule(
        category=PropCategory.PHOTO_SPOT,
        preferred_positions=(Position.MIDWAY, Position.FAR_END),
        along_wall=True,
        near_power=False,
        priority=7,
        min_clearance_cm=120,
        notes="打卡點放中段/深處分層引導人流，需退後120cm拍照空間",
    ),
    # ── 第五層：後勤 ──
    PlacementRule(
        category=PropCategory.UTILITY,
        preferred_positions=(Position.MIDWAY, Position.FAR_END),
        along_wall=True,
        near_power=True,
        priority=8,
        notes="後勤道具不佔主要視覺位置",
    ),
)


def get_rule(category: PropCategory) -> PlacementRule | None:
    """依功能分類取得對應放置規則。"""
    for rule in PLACEMENT_RULES:
        if rule.category == category:
            return rule
    return None


def rules_by_priority() -> list[PlacementRule]:
    """回傳依優先級排序的規則列表。"""
    return sorted(PLACEMENT_RULES, key=lambda r: r.priority)


# ── 功能標籤 → 分類對應表（對應 Props_Table 的功能標籤欄） ──

FUNCTION_TAG_TO_CATEGORY: dict[str, PropCategory] = {
    # 地標型 — 打卡景觀含大型裝飾、充氣偶、FRP 等
    "打卡景觀": PropCategory.LANDMARK,
    "背景裝飾": PropCategory.LANDMARK,
    # 銷售層架
    "商品陳列": PropCategory.SALES_SHELF,
    "商品展示": PropCategory.SALES_SHELF,
    "展示架": PropCategory.SALES_SHELF,
    "壁欄": PropCategory.SALES_SHELF,
    "中島": PropCategory.SALES_SHELF,
    # 體驗互動
    "互動機台": PropCategory.EXPERIENCE,
    "互動投影": PropCategory.EXPERIENCE,
    "體驗區": PropCategory.EXPERIENCE,
    # 結帳
    "收銀設備": PropCategory.CHECKOUT,
    "收銀": PropCategory.CHECKOUT,
    # 展示/裝飾
    "燈光投影": PropCategory.DISPLAY,
    "燈光裝飾": PropCategory.DISPLAY,
    "裝飾小物": PropCategory.DISPLAY,
    "活動道具": PropCategory.DISPLAY,
    # 壁面結構 — 洞洞板/木框等牆面展示結構，應沿牆放置
    "壁面結構": PropCategory.SALES_SHELF,
    # 功能性
    "輕食區": PropCategory.UTILITY,
    "監控設備": PropCategory.UTILITY,
    "通訊設備": PropCategory.UTILITY,
}


def categorize_prop(function_tag: str) -> PropCategory | None:
    """從道具功能標籤推斷分類。支援分號分隔與部分匹配。"""
    if not function_tag:
        return None
    # 精確匹配
    if function_tag in FUNCTION_TAG_TO_CATEGORY:
        return FUNCTION_TAG_TO_CATEGORY[function_tag]
    # 分號分隔（如「中島;收銀」），取第一個匹配的
    for sub_tag in function_tag.split(";"):
        sub_tag = sub_tag.strip()
        if sub_tag in FUNCTION_TAG_TO_CATEGORY:
            return FUNCTION_TAG_TO_CATEGORY[sub_tag]
    # 部分匹配
    for tag, cat in FUNCTION_TAG_TO_CATEGORY.items():
        if tag in function_tag or function_tag in tag:
            return cat
    return None
