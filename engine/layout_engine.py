"""
IAM 快閃店 2D 佈局演算引擎 — Phase 4

改進：
  1. 通用道具均分到各 IP zone（round-robin）
  2. 主通道保留（zone 間 180cm、沿牆 100cm）
  3. 動線骨架：從入口輻射的 U 型/回字型通道
  4. 走道寬度改為彈性範圍 120-150cm（不硬性固定）
  5. 新增「參考場地」模式：套用歷史案例的佈局設定
  6. 道具可用性檢查：標示不可用/已不存在道具（紅/黃警示色）

使用方式：
    pip install shapely svgwrite
    python -m engine.layout_engine --venue engine/venues/dream_mall.json
    python -m engine.layout_engine --case engine/cases/202508_dream_mall_miffy70_moomin80.json
"""

from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

try:
    from shapely.geometry import Polygon, box, MultiPolygon
    from shapely.ops import unary_union
except ImportError:
    raise ImportError("請安裝 shapely: pip install shapely")

try:
    import svgwrite
except ImportError:
    raise ImportError("請安裝 svgwrite: pip install svgwrite")

from engine.placement_rules import (
    PropCategory,
    Position,
    categorize_prop,
    get_rule,
    rules_by_priority,
)

# ── 通道寬度常數（零售業標準）────────────────────────────────

MAIN_AISLE_CM = 150      # 品牌間走道寬度（兩人可通過）
PERIMETER_AISLE_CM = 60   # 場地周圍留白（實測 38-100cm）
ENTRANCE_CLEAR_CM = 200   # 入口淨空（實測 200-225cm）
SIDE_GAP_CM = 15          # 同排道具側向間距（緊密排列，如靠牆層架）
DEFAULT_AISLE_CM = 140    # 陳列排間走道預設寬度
AISLE_MIN_CM = 120        # 走道寬度下限（消防法規）
AISLE_MAX_CM = 150        # 走道寬度上限（舒適範圍）

# ── 資料模型 ──────────────────────────────────────────────


@dataclass(frozen=True)
class Venue:
    """場地資料。"""
    venue_id: str
    name: str
    width_cm: float
    depth_cm: float
    entrances: list[dict]
    obstacles: list[dict]
    ip_zones: list[dict]
    electrical: dict
    raw: dict
    walls: tuple = ()  # 牆壁可用段落限制（從 venue JSON "walls" 欄位載入）


class PropAvailability(Enum):
    """道具可用性狀態。"""
    AVAILABLE = "available"        # 可用
    UNAVAILABLE = "unavailable"    # 不可用（庫存狀態非「可用」）
    NOT_FOUND = "not_found"        # 案例中提到但道具清單中不存在


@dataclass
class Prop:
    """單一道具。"""
    prop_id: str
    name: str
    category_name: str
    width_cm: float
    depth_cm: float
    height_cm: float
    function_tag: str
    needs_power: bool
    ip_affinity: str
    status: str
    quantity: int
    availability: PropAvailability = PropAvailability.AVAILABLE


@dataclass
class PlacedProp:
    """已放置的道具（含座標）。"""
    prop: Prop
    x_cm: float
    y_cm: float
    zone_ip: str
    rotated: bool = False


# ── 載入函式 ─────────────────────────────────────────────


def load_venue(path: Path) -> Venue:
    """從 JSON 載入場地資料。"""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    dims = data["dimensions"]
    return Venue(
        venue_id=data["venue_id"],
        name=data["name"],
        width_cm=dims["width_cm"],
        depth_cm=dims["depth_cm"],
        entrances=data.get("entrances", []),
        obstacles=data.get("obstacles", []),
        ip_zones=data.get("ip_zones", []),
        electrical=data.get("electrical", {}),
        raw=data,
        walls=tuple(data.get("walls", ())),
    )


def load_props(csv_path: Path, include_all: bool = False) -> list[Prop]:
    """從 CSV 載入道具清單。

    include_all=False（預設）：只回傳「可用」道具。
    include_all=True：回傳所有道具，不可用的標記為 UNAVAILABLE。
    """
    props: list[Prop] = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            status = row.get("庫存狀態", "").strip()
            if not include_all and status != "可用":
                continue
            availability = (
                PropAvailability.AVAILABLE if status == "可用"
                else PropAvailability.UNAVAILABLE
            )
            props.append(Prop(
                prop_id=row["prop_id"],
                name=row["名稱"],
                category_name=row["類別"],
                width_cm=_parse_dim(row.get("長_cm", "")),
                depth_cm=_parse_dim(row.get("寬_cm", "")),
                height_cm=_parse_dim(row.get("高_cm", "")),
                function_tag=row.get("功能標籤", ""),
                needs_power=bool(row.get("電壓_V", "").strip()),
                ip_affinity=row.get("IP適配度", "通用"),
                status=status,
                quantity=_parse_qty(row.get("可用數量", "1")),
                availability=availability,
            ))
    return props


def _parse_dim(val: str) -> float:
    """解析尺寸欄位（可能有 30/50/100 這種多值格式，取最大值）。"""
    if not val or not val.strip():
        return 0.0
    parts = val.replace("／", "/").split("/")
    nums = []
    for p in parts:
        p = p.strip()
        try:
            nums.append(float(p))
        except ValueError:
            pass
    return max(nums) if nums else 0.0


def _parse_qty(val: str) -> int:
    """解析數量欄位（可能是 '多'、'少' 等文字）。"""
    val = val.strip()
    if not val:
        return 1
    try:
        return int(val)
    except ValueError:
        mapping = {"多": 10, "少": 3, "適量": 5}
        return mapping.get(val, 1)


def _extract_keywords(name: str) -> set[str]:
    """從道具名稱中提取關鍵字集合（用於模糊匹配）。"""
    import re
    # 移除括號內容和常見後綴
    clean = re.sub(r"[（(][^)）]*[)）]", "", name)
    clean = re.sub(r"[×x×]", " ", clean)
    clean = re.sub(r"\d+cm|\d+m|\d+mm", "", clean)
    # 分割
    parts = re.split(r"[\s\-_/、，·]+", clean)
    return {p.strip() for p in parts if len(p.strip()) >= 2}


# ── 歷史案例載入 ────────────────────────────────────────────


@dataclass
class ComboConfig:
    """道具組合選擇配置。"""
    # A. 必備組合
    checkout: bool = True
    checkout_mode: str = "shared"       # shared | independent
    gacha: bool = True
    small_gacha: bool = True
    wall_shelves: bool = True
    # B. 常見組合
    photo_booth: bool = True
    center_island: bool = True
    entrance_landmark: bool = True
    brand_boundary: bool = False
    # C. 選配組合
    frp_photo_spots: bool = True
    diy_zone: bool = False
    projection_zone: bool = False


@dataclass(frozen=True)
class CaseConfig:
    """從歷史案例提取的佈局設定。"""
    case_id: str
    event_name: str
    layout_mode: str
    aisle_width_cm: float
    brands: list[str]
    brand_ratios: list[float]
    venue_width_cm: float
    venue_depth_cm: float
    props_used: list[dict]
    raw: dict


class PlacementStrategy(Enum):
    """營運策略模式。"""
    DEPARTMENT_STORE = "department_store"
    # 百貨模式：FRP在入口「破冰」吸引路人進場，扭蛋在中段「驚喜消費」，
    # 拍貼機在最深處引流穿越商品區。適合百貨櫃位、商場走道旁。
    STANDALONE_VENUE = "standalone_venue"
    # 獨立展場模式：FRP在中段/深處引流延長停留，扭蛋/拍貼在門口快速消費
    # 最大化路人轉換率。適合獨立展場、文創園區。


def load_case(path: Path) -> CaseConfig:
    """從歷史案例 JSON 載入佈局設定。"""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    layout_cfg = data.get("layout", {})
    space = data.get("space", {})
    return CaseConfig(
        case_id=data["case_id"],
        event_name=data.get("event_name", ""),
        layout_mode=layout_cfg.get("mode_used", "grid"),
        aisle_width_cm=layout_cfg.get("aisle_width_cm", DEFAULT_AISLE_CM),
        brands=data.get("brands", []),
        brand_ratios=data.get("brand_ratios", []),
        venue_width_cm=space.get("width_cm", 0),
        venue_depth_cm=space.get("depth_cm", 0),
        props_used=data.get("props_used", []),
        raw=data,
    )


def list_cases(cases_dir: Path) -> list[CaseConfig]:
    """列出所有可用的歷史案例（排除 _layout.json）。"""
    cases: list[CaseConfig] = []
    for p in sorted(cases_dir.glob("*.json")):
        if p.name.startswith("_") or p.name.endswith("_layout.json"):
            continue
        cases.append(load_case(p))
    return cases


def find_best_layout(
    venue: Venue,
    cases_dir: Path,
    n_brands: int = 1,
    verbose: bool = False,
) -> tuple[Path, float] | None:
    """根據場地面積和品牌數，找到最相似的精準佈局案例。

    相似度計算：
    - 面積比（越接近 1.0 分數越高，權重 0.5）
    - 寬深比相似度（格局匹配，權重 0.3）
    - 品牌數相同加分（權重 0.2）

    回傳 (layout_json_path, similarity_score) 或 None。
    """
    venue_area = venue.width_cm * venue.depth_cm
    venue_ratio = venue.width_cm / venue.depth_cm if venue.depth_cm > 0 else 1.0

    best_path: Path | None = None
    best_score = -1.0

    for p in sorted(cases_dir.glob("*_layout.json")):
        try:
            layout_data = load_layout_json(p)
        except Exception:
            continue

        # 從 _zones 計算案例的場地尺寸
        zones = layout_data.zones
        if not zones:
            continue
        # 推算場地尺寸：所有 zone 的最大邊界
        max_x = max(z.get("x", 0) + z.get("w", 0) for z in zones.values())
        max_y = max(z.get("y", 0) + z.get("h", 0) for z in zones.values())
        if max_x <= 0 or max_y <= 0:
            continue

        case_area = max_x * max_y
        case_ratio = max_x / max_y
        case_brands = len(zones)

        # 面積相似度（log scale，兩倍面積差 → 0.5 分）
        area_ratio = min(venue_area, case_area) / max(venue_area, case_area)
        area_score = area_ratio  # 0~1

        # 寬深比相似度（越接近越好）
        ratio_diff = abs(venue_ratio - case_ratio)
        ratio_score = max(0, 1.0 - ratio_diff * 0.5)  # 0~1

        # 品牌數匹配
        brand_score = 1.0 if case_brands == n_brands else 0.5

        score = area_score * 0.5 + ratio_score * 0.3 + brand_score * 0.2
        prop_count = len(layout_data.placed_props)

        if verbose:
            print(f"   📊 {p.name}: 面積={case_area/10000:.0f}m² "
                  f"比例={case_ratio:.2f} 品牌={case_brands} "
                  f"道具={prop_count} → 相似度={score:.3f}")

        if score > best_score:
            best_score = score
            best_path = p

    if best_path and best_score > 0:
        return (best_path, best_score)
    return None


class FlowType(Enum):
    """展場動線形態（從 15 案例歸納）。"""
    LOOP = "loop"              # 回字型：沿四面牆繞一圈，中央放中島
    SERPENTINE = "serpentine"   # S型蛇行：層架排形成走道，左右折返
    INLINE = "inline"          # 直通型：入口→深處一條主走道（極狹長）
    ZONED = "zoned"            # 分區型：品牌各自有 zone，zone 內各自排列


class WallMode(Enum):
    """沿牆層架排列模式（從 15 案例歸納）。"""
    DUAL_WALL = "dual_wall"       # 雙牆對排（60%）：北+南牆，中間走道+中島
    THREE_WALL = "three_wall"     # 三面圍繞（25%）：U 字型商品牆
    SINGLE_WALL = "single_wall"   # 單面長排（15%）：長邊一整面


class IslandMode(Enum):
    """中島道具排列模式。"""
    GRID_2X2 = "grid_2x2"      # 2x2 方陣（流水台 4 台）
    ROW = "row"                 # 橫列（2-4 台一排）
    SCATTER = "scatter"         # 散佈（大場地均勻分散）
    CLUSTER = "cluster"         # 群組（2-3 台靠近）


@dataclass(frozen=True)
class FlowConfig:
    """場地動線配置（自動判斷結果）。"""
    flow_type: FlowType
    wall_mode: WallMode
    island_mode: IslandMode
    aisle_width_cm: float      # 主走道寬度
    secondary_aisle_cm: float  # 次走道寬度
    island_depth_ratio: float  # 中島放置深度（0-1, 0=入口, 1=最深）


def detect_flow_config(venue: Venue, n_brands: int = 1) -> FlowConfig:
    """根據場地尺寸、寬深比、品牌數自動判斷最佳動線配置。

    判斷邏輯（從 15 案例歸納）：
    - 寬深比 > 3.0 → 直通型（如巨城B1 780x240）
    - 多品牌(3+) + 面積>200m² → 分區型（如駁二、南西三品牌）
    - 寬深比 0.7-1.4（近正方）→ 回字型（如松菸 830x700、巨城 1072x1048）
    - 其他 → S型蛇行（最通用）
    """
    w, d = venue.width_cm, venue.depth_cm
    area_m2 = w * d / 10000
    ratio = w / d if d > 0 else 1.0

    # ── 動線形態 ──
    if ratio > 3.0 or ratio < 0.33:
        flow_type = FlowType.INLINE
    elif n_brands >= 3 and area_m2 > 200:
        flow_type = FlowType.ZONED
    elif 0.7 <= ratio <= 1.4 and area_m2 < 200:
        flow_type = FlowType.LOOP
    else:
        flow_type = FlowType.SERPENTINE

    # ── 牆面模式 ──
    if flow_type == FlowType.INLINE:
        wall_mode = WallMode.SINGLE_WALL
    elif flow_type == FlowType.LOOP:
        wall_mode = WallMode.THREE_WALL
    elif ratio > 2.0 or ratio < 0.5:
        wall_mode = WallMode.DUAL_WALL
    else:
        wall_mode = WallMode.DUAL_WALL

    # ── 中島模式 ──
    if area_m2 > 300:
        island_mode = IslandMode.SCATTER
    elif area_m2 > 100:
        island_mode = IslandMode.GRID_2X2
    elif area_m2 > 50:
        island_mode = IslandMode.ROW
    else:
        island_mode = IslandMode.CLUSTER

    # ── 走道寬度（從 15 案例統計）──
    if area_m2 < 50:
        aisle = 100.0
        secondary = 100.0
    elif area_m2 < 130:
        aisle = 120.0
        secondary = 100.0
    elif area_m2 < 300:
        aisle = 150.0
        secondary = 120.0
    else:
        aisle = 150.0
        secondary = 130.0

    # 中島深度比（案例平均 38-48%）
    island_depth = 0.43

    return FlowConfig(
        flow_type=flow_type,
        wall_mode=wall_mode,
        island_mode=island_mode,
        aisle_width_cm=aisle,
        secondary_aisle_cm=secondary,
        island_depth_ratio=island_depth,
    )


def _estimate_aisle_for_venue(venue: Venue, base_aisle: float) -> float:
    """根據場地面積彈性調整走道寬度。

    規則（從 15 案例歸納）：
    - 場地 < 50m²：走道 100cm（空間有限）
    - 場地 50-130m²：走道 120cm
    - 場地 130-300m²：走道 150cm（舒適）
    - 場地 > 300m²：走道 150cm 主 / 130cm 次
    如果參考案例的走道寬度在合理範圍內，優先採用。
    """
    area_m2 = (venue.width_cm * venue.depth_cm) / 10000
    if base_aisle > 0:
        return base_aisle
    if area_m2 < 50:
        return 100.0
    elif area_m2 < 130:
        return 120.0
    elif area_m2 < 300:
        return 150.0
    else:
        return 150.0


# 案例 JSON 中英文 category → 中文功能標籤
_CASE_CATEGORY_TO_TAG: dict[str, str] = {
    "landmark": "打卡景觀",
    "display": "燈光裝飾",
    "sales_shelf": "商品陳列",
    "gacha": "互動機台",
    "checkout": "收銀設備",
    "experience": "互動機台",
    "photo_spot": "打卡景觀",
    "utility": "壁面結構",
    "food": "輕食區",
    "decoration": "背景裝飾",
}


def _match_case_props_to_inventory(
    case_props: list[dict],
    inventory: list[Prop],
) -> list[Prop]:
    """將案例中的道具名稱對應到道具清單。

    回傳：匹配的 Prop 列表，找不到的標記為 NOT_FOUND。
    """
    # 建立名稱索引（多層模糊匹配）
    name_index: dict[str, Prop] = {}
    keyword_index: dict[str, list[Prop]] = {}
    for p in inventory:
        name_index[p.name] = p
        # 簡化名稱（去掉尺寸、括號後綴）
        short = p.name.split("(")[0].split("（")[0].strip()
        if short not in name_index:
            name_index[short] = p
        # 關鍵字索引（用於模糊匹配）
        for kw in _extract_keywords(p.name):
            keyword_index.setdefault(kw, []).append(p)

    # 案例常見別名 → 庫存名稱對應
    alias_map: dict[str, str] = {
        "高木層架": "木層架-高",
        "矮木層架": "木層架-矮 A",
        "木層架": "木層架-高",
        "鏡子": "穿衣鏡",
        "穿衣鏡子": "穿衣鏡",
        "LED燈殼字": "moomin燈殼字(一體)",
        "大扭蛋": "大扭蛋機",
        "小扭蛋": "小扭蛋機(上+下一台)",
        "舊-小扭蛋機": "小扭蛋機(上+下一台)",
        "新-網格層板": "網格層板台",
        "網格層板": "網格層板台",
        "白鐵架": "白鐵架(小)",
        "壁櫃": "壁櫃 H200 (3米規格)",
        "IBM桌": "150cm櫃檯(IBM桌)",
        "結帳櫃台": "150cm櫃檯(IBM桌)",
        "櫃台": "150cm櫃檯(IBM桌)",
        "拍貼機": "鐵殼拍貼機",
        "木作拍貼": "木作拍貼機",
        "鐵殼拍貼": "鐵殼拍貼機",
        "充氣miffy": "miffy夜燈",
        "miffy夜燈": "miffy夜燈",
        "FRP moomin角色": "嚕嚕米&可兒坐姿",
        "BB吐司": "BB吐司氣球",
        "洞洞板": "洞洞板",
        "八格櫃": "八格櫃",
        "四格櫃": "四格櫃",
        "流水台": "流水台",
        "摺疊桌": "摺疊桌 180cm (D60)",
        "GOBO": "GOBO投影燈35W旋轉",
        "投影機": "投影機(米飛互動)",
        "廣告機": "廣告機",
        "兌幣機": "兌幣機",
        "DIY手機殼": "DIY手機殼機",
        "俯拍": "操作台俯拍拍貼機",
        "ikea 80cm圓桌": "IKEA 80cm圓桌",
        "IKEA圓桌": "IKEA 80cm圓桌",
        "中格櫃": "中格櫃",
        "轉盤": "轉盤",
        "畫架": "畫架",
        "餐車": "餐車",
    }

    matched: list[Prop] = []
    for cp in case_props:
        case_name = cp.get("name", "")
        qty = cp.get("qty", 1)

        # 1. 精確匹配
        found = name_index.get(case_name)

        # 2. 別名匹配
        if not found:
            for alias, real_name in alias_map.items():
                if alias in case_name or case_name in alias:
                    found = name_index.get(real_name)
                    if found:
                        break

        # 3. 子字串匹配（案例名稱包含庫存名稱，或反過來）
        if not found:
            for inv_name, inv_prop in name_index.items():
                if len(inv_name) >= 2 and (inv_name in case_name or case_name in inv_name):
                    found = inv_prop
                    break

        # 4. 關鍵字匹配
        if not found:
            case_kws = _extract_keywords(case_name)
            best_score = 0
            for kw in case_kws:
                for candidate in keyword_index.get(kw, []):
                    score = len(case_kws & _extract_keywords(candidate.name))
                    if score > best_score:
                        best_score = score
                        found = candidate

        if found:
            for _ in range(qty):
                matched.append(Prop(
                    prop_id=found.prop_id,
                    name=found.name,
                    category_name=found.category_name,
                    width_cm=found.width_cm,
                    depth_cm=found.depth_cm,
                    height_cm=found.height_cm,
                    function_tag=found.function_tag,
                    needs_power=found.needs_power,
                    ip_affinity=found.ip_affinity,
                    status=found.status,
                    quantity=1,
                    availability=found.availability,
                ))
        else:
            # 案例中有但道具清單找不到 → NOT_FOUND
            # 將英文 category 映射為中文功能標籤
            case_cat = cp.get("category", "")
            function_tag = _CASE_CATEGORY_TO_TAG.get(case_cat, case_cat)
            for _ in range(qty):
                matched.append(Prop(
                    prop_id=f"CASE_{case_name}",
                    name=case_name,
                    category_name=case_cat,
                    width_cm=60,  # 預設尺寸
                    depth_cm=60,
                    height_cm=100,
                    function_tag=function_tag,
                    needs_power=False,
                    ip_affinity="通用",
                    status="不存在",
                    quantity=1,
                    availability=PropAvailability.NOT_FOUND,
                ))
    return matched


def layout_from_case(
    case: CaseConfig,
    venue: Venue,
    all_props: list[Prop],
    strategy: PlacementStrategy = PlacementStrategy.STANDALONE_VENUE,
) -> list[PlacedProp]:
    """使用歷史案例的佈局設定來生成佈局。

    從案例中取得：
    - layout_mode（grid/serpentine/loop）
    - aisle_width_cm（走道寬度）
    - props_used（使用的道具列表）

    strategy: 營運策略
    - DEPARTMENT_STORE: 百貨模式（FRP入口破冰、扭蛋中段、拍貼深處引流）
    - STANDALONE_VENUE: 獨立展場模式（FRP深處引流、扭蛋/拍貼門口快消）
    """
    # 對應案例道具到庫存
    matched_props = _match_case_props_to_inventory(case.props_used, all_props)

    # 根據場地面積彈性調整走道寬度
    aisle = _estimate_aisle_for_venue(venue, case.aisle_width_cm)

    strategy_label = "百貨模式" if strategy == PlacementStrategy.DEPARTMENT_STORE else "獨立展場模式"
    print(f"📋 參考案例：{case.event_name}")
    print(f"   營運策略：{strategy_label}")
    print(f"   佈局模式：{case.layout_mode}")
    print(f"   走道寬度：{aisle}cm（案例原值 {case.aisle_width_cm}cm）")

    # 統計道具可用性
    available = [p for p in matched_props if p.availability == PropAvailability.AVAILABLE]
    unavailable = [p for p in matched_props if p.availability == PropAvailability.UNAVAILABLE]
    not_found = [p for p in matched_props if p.availability == PropAvailability.NOT_FOUND]
    print(f"   道具統計：✅ 可用 {len(available)} | ⚠️ 不可用 {len(unavailable)} | ❌ 不存在 {len(not_found)}")

    if unavailable:
        print("   ⚠️ 不可用道具（需用戶確認替換）：")
        seen: set[str] = set()
        for p in unavailable:
            if p.name not in seen:
                print(f"      - {p.name}（{p.status}）")
                seen.add(p.name)
    if not_found:
        print("   ❌ 案例中提到但清單中不存在的道具：")
        seen_nf: set[str] = set()
        for p in not_found:
            if p.name not in seen_nf:
                print(f"      - {p.name}")
                seen_nf.add(p.name)

    return layout(
        venue, matched_props,
        selected_ips=case.brands,
        layout_mode=case.layout_mode,
        aisle_width_cm=aisle,
        strategy=strategy,
        combo=combo if 'combo' in dir() else None,
    )


# ── 精準佈局復刻 ──────────────────────────────────────────


@dataclass(frozen=True)
class LayoutJson:
    """從 _layout.json 載入的精準佈局資料。"""
    case_id: str
    description: str
    zones: dict[str, dict]
    placed_props: list[dict]
    raw: dict


def load_layout_json(path: Path) -> LayoutJson:
    """載入精準佈局 JSON（含精確座標）。"""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return LayoutJson(
        case_id=data.get("_case_id", ""),
        description=data.get("_description", ""),
        zones=data.get("_zones", {}),
        placed_props=data.get("placed_props", []),
        raw=data,
    )


# 精準佈局用別名表（layout JSON 名稱 → 庫存名稱）
_LAYOUT_ALIAS: dict[str, str] = {
    # 木層架系列
    "高木層架": "木層架-高 (H180)",
    "高-木層架": "木層架-高 (H180)",
    "高木層架(沿牆)": "木層架-高 (H180)",
    "木層架-高": "木層架-高 (H180)",
    "木層架": "木層架-高 (H180)",
    "矮木層架": "木層架-矮 A (H150)",
    "木層架-矮": "木層架-矮 A (H150)",
    "木層架矮": "木層架-矮 A (H150)",
    # 壁櫃系列
    "壁櫃 H200": "壁櫃 H200 (3米規格)",
    "壁櫃 H240": "壁櫃 H240 (2.4米規格)",
    "壁櫃 H300": "壁櫃 H300 (2米規格)",
    "壁櫃": "壁櫃 H200 (3米規格)",
    "松菸櫃": "華山新壁櫃 H200",
    # 收銀台系列
    "150cm櫃檯": "150cm櫃檯(IBM桌)",
    "結帳櫃台": "150cm櫃檯(IBM桌)",
    "結帳櫃檯": "150cm櫃檯(IBM桌)",
    "櫃檯": "150cm櫃檯(IBM桌)",
    "200cm櫃檯(BB)": "200cm櫃檯 A",
    "摺疊桌 120cm": "摺疊桌 120cm",
    "摺疊桌 180cm": "摺疊桌 180cm (D60)",
    "八格櫃": "八格櫃",
    # 扭蛋系列
    "小扭蛋機": "小扭蛋機(上+下一台)",
    "小扭蛋": "小扭蛋機(上+下一台)",
    "舊-小扭蛋機": "小扭蛋機(上+下一台)",
    "大扭蛋機": "大扭蛋機",
    "大扭蛋": "大扭蛋機",
    "大扭蛋(封頂)": "大扭蛋機",
    "大扭蛋(AE)": "大扭蛋機",
    "大扭蛋(MF)": "大扭蛋機",
    "大扭蛋(BB)": "大扭蛋機",
    "兌幣機": "兌幣機",
    # 拍貼機系列
    "鐵殼拍貼機": "鐵殼拍貼機",
    "拍貼機": "鐵殼拍貼機",
    "拍貼機(moomin)": "鐵殼拍貼機",
    "木作拍貼機": "木作拍貼機",
    "俯拍機": "操作台俯拍拍貼機",
    "操作台": "操作台俯拍拍貼機",
    # 中島道具
    "白鐵架": "白鐵架(小)",
    "網格層板台": "網格層板台",
    "新-網格層板": "網格層板台",
    "新網格台": "網格層板台",
    "新網格層板": "網格層板台",
    "流水台": "流水台",
    # FRP / 景觀
    "3M充氣miffy": "miffy夜燈",
    "充氣氣球": "miffy夜燈",
    "miffy夜燈": "miffy夜燈",
    "FRP moomin角色": "嚕嚕米&可兒坐姿",
    "FRP角色": "嚕嚕米&可兒坐姿",
    "moomin FRP群": "嚕嚕米&可兒坐姿",
    "FRP 史力奇": "嚕嚕米&可兒坐姿",
    "FRP 小美": "嚕嚕米&可兒坐姿",
    "stinky FRP": "嚕嚕米&可兒坐姿",
    "姆明房子": "姆明房子",
    "姆明與可兒": "嚕嚕米&可兒坐姿",
    "姆明媽媽": "嚕嚕米&可兒坐姿",
    "嚕嚕米爸爸站姿": "嚕嚕米&可兒坐姿",
    "史力奇": "嚕嚕米&可兒坐姿",
    "小美": "嚕嚕米&可兒坐姿",
    "溜溜們划船(5隻)": "溜溜們划船(5隻)",
    "BB吐司氣球": "BB吐司氣球",
    "吐司氣球": "BB吐司氣球",
    "木頭圍欄": "木頭圍欄",
    "大樹木作": "大樹木作",
    # 其他道具
    "穿衣鏡": "穿衣鏡",
    "鏡子": "穿衣鏡",
    "DIY手機殼機": "DIY手機殼機",
    "diy手機殼機": "DIY手機殼機",
    "廣告機": "廣告機",
    "洞洞板": "洞洞板",
    "GOBO投影燈": "GOBO投影燈35W旋轉",
    "LED燈殼字": "moomin燈殼字(一體)",
    "miffy燈殼字": "moomin燈殼字(一體)",
    "ikea 80cm圓桌": "IKEA 80cm圓桌",
    "ikea桌": "IKEA 80cm圓桌",
    "ikea桌+椅": "IKEA 80cm圓桌",
    "帳篷": "帳篷 150cm",
    "餐車": "餐車",
    "投影機+互動投影": "投影機(米飛互動)",
    "翻翻板遊戲": "翻翻板遊戲",
    "畫架": "畫架",
    "轉盤": "轉盤",
    "四格櫃": "四格櫃",
    "中格櫃": "中格櫃",
}


def _match_layout_prop(
    lp_name: str,
    name_index: dict[str, Prop],
) -> Prop | None:
    """將 layout JSON 中的道具名稱對應到庫存。"""
    found = name_index.get(lp_name)
    if found:
        return found
    alias_real = _LAYOUT_ALIAS.get(lp_name)
    if alias_real:
        found = name_index.get(alias_real)
        if found:
            return found
    for inv_name, inv_prop in name_index.items():
        if len(inv_name) >= 2 and (inv_name in lp_name or lp_name in inv_name):
            return inv_prop
    return None


def layout_from_layout_json(
    layout_data: LayoutJson,
    venue: Venue,
    inventory: list[Prop],
    fill_gaps: bool = True,
) -> list[PlacedProp]:
    """精準佈局復刻：直接將道具放到指定座標。

    flow:
    1. 讀取 layout_data.placed_props 中每個道具的精確座標
    2. 對應到庫存道具（名稱匹配），標記可用性
    3. 直接放置到 (x_cm, y_cm) 座標
    4. 若 fill_gaps=True，掃描剩餘空白區域自動補充道具
    """
    name_index: dict[str, Prop] = {}
    for p in inventory:
        name_index[p.name] = p
        short = p.name.split("(")[0].split("（")[0].strip()
        if short not in name_index:
            name_index[short] = p

    placed: list[PlacedProp] = []
    occupied: list[Polygon] = []
    matched_count = 0
    not_found_count = 0

    print(f"📐 精準佈局復刻：{layout_data.description}")
    print(f"   道具數量：{len(layout_data.placed_props)} 件")

    for lp in layout_data.placed_props:
        lp_name = lp.get("name", "")
        x = float(lp.get("x_cm", 0))
        y = float(lp.get("y_cm", 0))
        rotated = lp.get("rotated", False)
        zone_ip = lp.get("zone", "default")

        found = _match_layout_prop(lp_name, name_index)

        if found:
            prop = Prop(
                prop_id=found.prop_id, name=found.name,
                category_name=found.category_name,
                width_cm=found.width_cm, depth_cm=found.depth_cm,
                height_cm=found.height_cm,
                function_tag=found.function_tag,
                needs_power=found.needs_power,
                ip_affinity=found.ip_affinity,
                status=found.status, quantity=1,
                availability=found.availability,
            )
            matched_count += 1
        else:
            prop = Prop(
                prop_id=f"LAYOUT_{lp_name}", name=lp_name,
                category_name="unknown",
                width_cm=60, depth_cm=60, height_cm=100,
                function_tag="", needs_power=False,
                ip_affinity="通用", status="不存在", quantity=1,
                availability=PropAvailability.NOT_FOUND,
            )
            not_found_count += 1

        placed.append(PlacedProp(
            prop=prop, x_cm=x, y_cm=y,
            zone_ip=zone_ip, rotated=rotated,
        ))

        pw = prop.depth_cm if rotated else prop.width_cm
        pd = prop.width_cm if rotated else prop.depth_cm
        pw = pw if pw > 0 else 60
        pd = pd if pd > 0 else 60
        occupied.append(box(x, y, x + pw, y + pd))

    print(f"   匹配結果：✅ {matched_count} 件匹配 | ❌ {not_found_count} 件未找到")

    if fill_gaps:
        gap_fills = _fill_empty_areas(venue, occupied, inventory)
        if gap_fills:
            print(f"   空白補充：+{len(gap_fills)} 件道具")
            placed.extend(gap_fills)

    return placed


# ── 空白區域自動補充 ──────────────────────────────────────


def _fill_empty_areas(
    venue: Venue,
    occupied: list[Polygon],
    inventory: list[Prop],
) -> list[PlacedProp]:
    """掃描場地空白區域，自動補充適合的道具。

    策略：
    1. 將場地切成格子（每格 200x200cm）
    2. 檢查每格的佔用率（超過 15% 即跳過）
    3. 空白格子中央放置流水台、網格層板台、白鐵架等中島道具
    4. 避開入口淨空區域
    """
    fills: list[PlacedProp] = []
    vw, vd = venue.width_cm, venue.depth_cm
    margin = PERIMETER_AISLE_CM
    # 格子大小根據場地面積調整：大場地用更大格子避免過密
    venue_area = (vw * vd) / 10000
    if venue_area > 500:
        grid_size = 350       # 大場地 350cm 格子
        max_fills = 20        # 最多補 20 件
    elif venue_area > 200:
        grid_size = 300       # 中場地 300cm 格子
        max_fills = 12
    else:
        grid_size = 250       # 小場地 250cm 格子
        max_fills = 8

    occ_union = unary_union(occupied) if occupied else None

    fill_candidates: list[Prop] = []
    for name in ("流水台", "網格層板台", "白鐵架(小)"):
        for p in inventory:
            if p.name == name and p.availability == PropAvailability.AVAILABLE:
                fill_candidates.append(p)
                break

    if not fill_candidates:
        return fills

    cand_idx = 0

    for gx in _frange(margin + 50, vw - margin - grid_size, grid_size):
        for gy in _frange(margin + 50, vd - margin - grid_size, grid_size):
            if len(fills) >= max_fills:
                return fills

            cell = box(gx, gy, gx + grid_size, gy + grid_size)
            if occ_union and cell.intersects(occ_union):
                overlap = cell.intersection(occ_union).area
                if overlap / cell.area > 0.05:  # 5% 佔用率即跳過（更保守）
                    continue

            # 入口淨空檢查
            in_entrance = False
            for ent in venue.entrances:
                wall = ent.get("wall", "south")
                offset = ent.get("offset_cm", 0)
                ew = ent.get("width_cm", 200)
                if wall == "south" and gy + grid_size > vd - ENTRANCE_CLEAR_CM:
                    if gx < offset + ew + 50 and gx + grid_size > offset - 50:
                        in_entrance = True
                elif wall == "north" and gy < ENTRANCE_CLEAR_CM:
                    if gx < offset + ew + 50 and gx + grid_size > offset - 50:
                        in_entrance = True
                elif wall == "west" and gx < ENTRANCE_CLEAR_CM:
                    if gy < offset + ew + 50 and gy + grid_size > offset - 50:
                        in_entrance = True
                elif wall == "east" and gx + grid_size > vw - ENTRANCE_CLEAR_CM:
                    if gy < offset + ew + 50 and gy + grid_size > offset - 50:
                        in_entrance = True
            if in_entrance:
                continue

            prop = fill_candidates[cand_idx % len(fill_candidates)]
            cand_idx += 1

            pw = prop.width_cm if prop.width_cm > 0 else 60
            pd = prop.depth_cm if prop.depth_cm > 0 else 60
            px = gx + (grid_size - pw) / 2
            py = gy + (grid_size - pd) / 2

            prop_box = box(px, py, px + pw, py + pd)
            if occ_union and prop_box.intersects(occ_union):
                continue

            fills.append(PlacedProp(
                prop=Prop(
                    prop_id=prop.prop_id, name=prop.name,
                    category_name=prop.category_name,
                    width_cm=prop.width_cm, depth_cm=prop.depth_cm,
                    height_cm=prop.height_cm,
                    function_tag=prop.function_tag,
                    needs_power=prop.needs_power,
                    ip_affinity=prop.ip_affinity,
                    status=prop.status, quantity=1,
                    availability=prop.availability,
                ),
                x_cm=px, y_cm=py,
                zone_ip="fill", rotated=False,
            ))
            occupied.append(box(px - SIDE_GAP_CM, py - SIDE_GAP_CM,
                                px + pw + SIDE_GAP_CM, py + pd + SIDE_GAP_CM))
            occ_union = unary_union(occupied)

    return fills


# ── 道具組合搭配放置 ──────────────────────────────────────


def place_checkout_L_shape(
    checkout_prop: Prop,
    fold_tables: list[Prop],
    storage_cabinets: list[Prop],
    x: float,
    y: float,
) -> list[tuple[Prop, float, float, bool]]:
    """收銀台 L/ㄇ 型組合放置。

    結構（從 15 案例歸納）：
    - IBM桌（150cm）為主桌，面向走道
    - 摺疊桌（120cm/180cm）接在右側，旋轉 90° 形成 L 型
    - 八格櫃在 IBM桌右後方（店員側，L 型內側）
    """
    placements: list[tuple[Prop, float, float, bool]] = []

    cw = checkout_prop.width_cm if checkout_prop.width_cm > 0 else 150
    cd = checkout_prop.depth_cm if checkout_prop.depth_cm > 0 else 60
    placements.append((checkout_prop, x, y, False))

    # 摺疊桌接在主桌右側，旋轉形成 L 型
    cursor_x = x + cw + 10
    for ft in fold_tables[:2]:
        fw = ft.width_cm if ft.width_cm > 0 else 120
        fd = ft.depth_cm if ft.depth_cm > 0 else 60
        placements.append((ft, cursor_x, y, True))
        cursor_x += fd + 10  # 旋轉後寬度 = 原深度

    # 八格櫃在主桌後方（Y 方向偏移，店員側）
    cab_x = x
    for cab in storage_cabinets[:2]:
        cabw = cab.width_cm if cab.width_cm > 0 else 40
        cabd = cab.depth_cm if cab.depth_cm > 0 else 40
        placements.append((cab, cab_x, y + cd + 10, False))
        cab_x += cabw + 5

    return placements


def place_gacha_set(
    big_gacha: Prop,
    prize_cabinet: Prop | None,
    coin_machine: Prop | None,
    x: float,
    y: float,
) -> list[tuple[Prop, float, float, bool]]:
    """大扭蛋機+獎項櫃+兌幣機組合。

    結構：大扭蛋機居中，獎項櫃右側緊鄰，兌幣機左側。
    """
    placements: list[tuple[Prop, float, float, bool]] = []

    gw = big_gacha.width_cm if big_gacha.width_cm > 0 else 80
    placements.append((big_gacha, x, y, False))

    if prize_cabinet:
        placements.append((prize_cabinet, x + gw + 10, y, False))

    if coin_machine:
        cw = coin_machine.width_cm if coin_machine.width_cm > 0 else 50
        placements.append((coin_machine, x - cw - 10, y, False))

    return placements


def place_small_gacha_row(
    small_gachas: list[Prop],
    x: float,
    y: float,
) -> list[tuple[Prop, float, float, bool]]:
    """小扭蛋機連續排列（緊密並排，間距 5cm）。"""
    placements: list[tuple[Prop, float, float, bool]] = []
    cursor_x = x
    for sg in small_gachas:
        sw = sg.width_cm if sg.width_cm > 0 else 50
        placements.append((sg, cursor_x, y, False))
        cursor_x += sw + 5
    return placements


# ── 分區引擎 ─────────────────────────────────────────────


@dataclass
class Zone:
    """一個 IP 分區的矩形範圍（已扣除通道留白）。"""
    ip: str
    x_cm: float
    y_cm: float
    width_cm: float
    depth_cm: float
    color: str

    @property
    def area_m2(self) -> float:
        return (self.width_cm * self.depth_cm) / 10000

    def as_polygon(self) -> Polygon:
        return box(self.x_cm, self.y_cm,
                    self.x_cm + self.width_cm, self.y_cm + self.depth_cm)


def compute_zones(venue: Venue) -> list[Zone]:
    """依 IP 權重動態分割場地為矩形區域。

    改進：zone 之間預留主通道（MAIN_AISLE_CM），
    場地周圍預留 PERIMETER_AISLE_CM 的通道空間。
    """
    zones: list[Zone] = []
    ip_zones = venue.ip_zones
    if not ip_zones:
        zones.append(Zone(
            ip="default",
            x_cm=PERIMETER_AISLE_CM,
            y_cm=PERIMETER_AISLE_CM,
            width_cm=venue.width_cm - PERIMETER_AISLE_CM * 2,
            depth_cm=venue.depth_cm - PERIMETER_AISLE_CM * 2,
            color="#FFFFFF",
        ))
        return zones

    n_zones = len(ip_zones)
    total_ratio = sum(z["area_ratio"] for z in ip_zones)

    # Total aisle space between zones
    inter_aisle_total = MAIN_AISLE_CM * (n_zones - 1) if n_zones > 1 else 0
    # Usable width after subtracting perimeter + inter-zone aisles
    usable_width = venue.width_cm - PERIMETER_AISLE_CM * 2 - inter_aisle_total
    usable_depth = venue.depth_cm - PERIMETER_AISLE_CM * 2

    if usable_width < 200 or usable_depth < 200:
        # Venue too small for full aisles, fall back to minimal margins
        usable_width = venue.width_cm - 40
        usable_depth = venue.depth_cm - 40
        inter_aisle_total = 0

    x_offset = PERIMETER_AISLE_CM

    for i, iz in enumerate(ip_zones):
        ratio = iz["area_ratio"] / total_ratio
        zone_width = usable_width * ratio
        zones.append(Zone(
            ip=iz["ip"],
            x_cm=x_offset,
            y_cm=PERIMETER_AISLE_CM,
            width_cm=zone_width,
            depth_cm=usable_depth,
            color=iz.get("color", "#FFFFFF"),
        ))
        x_offset += zone_width
        # Add main aisle between zones (not after last)
        if i < n_zones - 1:
            x_offset += MAIN_AISLE_CM

    return zones


# ── 動線骨架 ─────────────────────────────────────────────


class AisleGrade(Enum):
    """走道分級（寬度由功能決定，不再全場統一）。"""
    ENTRANCE = "entrance"        # 入口淨空區 250-300cm
    FOCAL = "focal"              # 焦點前方（FRP/打卡點）200cm+
    MAIN = "main"                # 主動線 150-170cm
    SECONDARY = "secondary"      # 次要通道 120-140cm
    PERIMETER = "perimeter"      # 場地周圍留白 60cm


# 每級走道的預設寬度（cm）
AISLE_GRADE_WIDTH: dict[AisleGrade, float] = {
    AisleGrade.ENTRANCE: 250,
    AisleGrade.FOCAL: 200,
    AisleGrade.MAIN: 150,
    AisleGrade.SECONDARY: 130,
    AisleGrade.PERIMETER: 60,
}


def _scale_aisle_widths(venue: Venue) -> dict[AisleGrade, float]:
    """根據場地面積縮放各級走道寬度。小場地整體縮窄，大場地加寬。"""
    area_m2 = (venue.width_cm * venue.depth_cm) / 10000
    if area_m2 < 50:
        factor = 0.75
    elif area_m2 < 100:
        factor = 0.85
    elif area_m2 < 200:
        factor = 0.95
    elif area_m2 < 400:
        factor = 1.0
    else:
        factor = 1.1
    return {
        grade: max(width * factor, 80)
        for grade, width in AISLE_GRADE_WIDTH.items()
    }


@dataclass
class FlowSegment:
    """動線中的一段路徑。"""
    x1: float
    y1: float
    x2: float
    y2: float
    width_cm: float
    grade: AisleGrade
    label: str = ""


@dataclass
class FlowPath:
    """完整的動線路徑（由多段組成）。"""
    segments: list[FlowSegment] = field(default_factory=list)

    def add(self, x1: float, y1: float, x2: float, y2: float,
            width_cm: float, grade: AisleGrade, label: str = "") -> None:
        self.segments.append(FlowSegment(x1, y1, x2, y2, width_cm, grade, label))


def compute_flow_path(venue: Venue, zones: list[Zone],
                      widths: dict[AisleGrade, float] | None = None) -> FlowPath:
    """根據入口、zone 分佈計算動線路徑。

    動線策略（參考松菸/夢時代實際案例）：
    - 從入口開始，沿牆面繞一圈（loop）或 S 型穿越（serpentine）
    - 入口前方留大面積淨空（250cm+）
    - 每段走道依功能標示不同寬度
    """
    if widths is None:
        widths = _scale_aisle_widths(venue)

    flow = FlowPath()
    vw, vd = venue.width_cm, venue.depth_cm
    margin = widths[AisleGrade.PERIMETER]
    main_w = widths[AisleGrade.MAIN]
    entrance_w = widths[AisleGrade.ENTRANCE]
    secondary_w = widths[AisleGrade.SECONDARY]

    # 找入口位置
    if venue.entrances:
        ent = venue.entrances[0]
        ent_wall = ent.get("wall", "south")
        ent_offset = ent.get("offset_cm", 0)
        ew = ent.get("width_cm", 200)
        ent_cx = ent_offset + ew / 2
    else:
        ent_wall = "west"
        ent_cx = 0

    if ent_wall == "west":
        # 左側入口 → 回字型動線（參考松菸設計）
        ent_cy = (venue.entrances[0].get("offset_cm", vd / 2 - 100)
                  + venue.entrances[0].get("width_cm", 200) / 2
                  if venue.entrances else vd / 2)

        # 1: 入口淨空
        flow.add(0, ent_cy, entrance_w, ent_cy,
                 entrance_w, AisleGrade.ENTRANCE, f"{entrance_w:.0f}")

        # 2: 向上到左上角
        flow.add(entrance_w, ent_cy, entrance_w, margin,
                 main_w, AisleGrade.MAIN, f"{main_w:.0f}")

        # 3: 頂部走道（左→右）
        flow.add(entrance_w, margin + main_w / 2,
                 vw - margin, margin + main_w / 2,
                 main_w, AisleGrade.MAIN, f"{main_w:.0f}")

        # 4: 右側走道（上→下）
        flow.add(vw - margin - secondary_w / 2, margin,
                 vw - margin - secondary_w / 2, vd - margin,
                 secondary_w, AisleGrade.SECONDARY, f"{secondary_w:.0f}")

        # 5: 底部走道（右→左）
        flow.add(vw - margin, vd - margin - main_w / 2,
                 entrance_w, vd - margin - main_w / 2,
                 main_w, AisleGrade.MAIN, f"{main_w:.0f}")

        # 6: 回到入口
        flow.add(entrance_w, vd - margin, entrance_w, ent_cy,
                 main_w, AisleGrade.MAIN, f"{main_w:.0f}")

        # 中央橫向次走道
        mid_y = vd / 2
        flow.add(entrance_w, mid_y, vw - margin, mid_y,
                 secondary_w, AisleGrade.SECONDARY, f"{secondary_w:.0f}")

    elif ent_wall == "south":
        # 底部入口 → 向上主走道
        flow.add(ent_cx, vd, ent_cx, vd - entrance_w,
                 entrance_w, AisleGrade.ENTRANCE, f"{entrance_w:.0f}")
        flow.add(ent_cx, vd - entrance_w, ent_cx, margin,
                 main_w, AisleGrade.MAIN, f"{main_w:.0f}")
        # 頂部橫向
        flow.add(margin, margin + main_w / 2,
                 vw - margin, margin + main_w / 2,
                 main_w, AisleGrade.MAIN, f"{main_w:.0f}")
        # 中央橫向
        mid_y = vd / 2
        flow.add(margin, mid_y, vw - margin, mid_y,
                 secondary_w, AisleGrade.SECONDARY, f"{secondary_w:.0f}")

    elif ent_wall == "north":
        flow.add(ent_cx, 0, ent_cx, entrance_w,
                 entrance_w, AisleGrade.ENTRANCE, f"{entrance_w:.0f}")
        flow.add(ent_cx, entrance_w, ent_cx, vd - margin,
                 main_w, AisleGrade.MAIN, f"{main_w:.0f}")
        mid_y = vd / 2
        flow.add(margin, mid_y, vw - margin, mid_y,
                 secondary_w, AisleGrade.SECONDARY, f"{secondary_w:.0f}")

    else:  # east
        ent_cy = (venue.entrances[0].get("offset_cm", vd / 2 - 100)
                  + venue.entrances[0].get("width_cm", 200) / 2
                  if venue.entrances else vd / 2)
        flow.add(vw, ent_cy, vw - entrance_w, ent_cy,
                 entrance_w, AisleGrade.ENTRANCE, f"{entrance_w:.0f}")
        flow.add(vw - entrance_w, ent_cy, margin, ent_cy,
                 main_w, AisleGrade.MAIN, f"{main_w:.0f}")
        mid_x = vw / 2
        flow.add(mid_x, margin, mid_x, vd - margin,
                 secondary_w, AisleGrade.SECONDARY, f"{secondary_w:.0f}")

    # 多入口：第二入口淨空
    for extra_ent in venue.entrances[1:]:
        e_wall = extra_ent.get("wall", "south")
        e_off = extra_ent.get("offset_cm", 0)
        e_w = extra_ent.get("width_cm", 200)
        e_mid = e_off + e_w / 2
        if e_wall == "west":
            flow.add(0, e_mid, entrance_w, e_mid,
                     entrance_w, AisleGrade.ENTRANCE, f"{entrance_w:.0f}")
        elif e_wall == "east":
            flow.add(vw, e_mid, vw - entrance_w, e_mid,
                     entrance_w, AisleGrade.ENTRANCE, f"{entrance_w:.0f}")
        elif e_wall == "south":
            flow.add(e_mid, vd, e_mid, vd - entrance_w,
                     entrance_w, AisleGrade.ENTRANCE, f"{entrance_w:.0f}")
        elif e_wall == "north":
            flow.add(e_mid, 0, e_mid, entrance_w,
                     entrance_w, AisleGrade.ENTRANCE, f"{entrance_w:.0f}")

    # Zone 間主通道
    if len(zones) > 1:
        for i in range(len(zones) - 1):
            bx = zones[i].x_cm + zones[i].width_cm + MAIN_AISLE_CM / 2
            flow.add(bx, margin, bx, vd - margin,
                     MAIN_AISLE_CM, AisleGrade.MAIN, f"{MAIN_AISLE_CM:.0f}")

    return flow


@dataclass
class AisleSkeleton:
    """動線骨架：由通道 polygon 組成的不可放置區域。"""
    polygons: list[Polygon] = field(default_factory=list)

    def as_union(self) -> Polygon | MultiPolygon | None:
        if not self.polygons:
            return None
        return unary_union(self.polygons)


def build_aisle_skeleton(venue: Venue, zones: list[Zone]) -> AisleSkeleton:
    """根據入口位置和 zone 分佈，生成動線骨架。

    動線結構：
    1. 場地周圍通道（perimeter aisle）
    2. Zone 間的主通道
    3. 入口淨空區
    4. 每個 zone 內部的十字通道（將 zone 分成可放置區塊）
    """
    skeleton = AisleSkeleton()
    vw, vd = venue.width_cm, venue.depth_cm

    # 1. Perimeter aisle (場地四周留白通道)
    margin = PERIMETER_AISLE_CM
    skeleton.polygons.append(box(0, 0, vw, margin))           # Top
    skeleton.polygons.append(box(0, vd - margin, vw, vd))     # Bottom
    skeleton.polygons.append(box(0, margin, margin, vd - margin))  # Left
    skeleton.polygons.append(box(vw - margin, margin, vw, vd - margin))  # Right

    # 2. Inter-zone main aisles
    if len(zones) > 1:
        for i in range(len(zones) - 1):
            z_right_edge = zones[i].x_cm + zones[i].width_cm
            aisle_box = box(
                z_right_edge, 0,
                z_right_edge + MAIN_AISLE_CM, vd,
            )
            skeleton.polygons.append(aisle_box)

    # 3. Entrance clear zones
    for ent in venue.entrances:
        wall = ent.get("wall", "south")
        offset = ent.get("offset_cm", 0)
        ew = ent.get("width_cm", 200)
        clear = ENTRANCE_CLEAR_CM
        if wall == "south":
            skeleton.polygons.append(box(
                offset - 50, vd - clear, offset + ew + 50, vd,
            ))
        elif wall == "north":
            skeleton.polygons.append(box(
                offset - 50, 0, offset + ew + 50, clear,
            ))
        elif wall == "west":
            skeleton.polygons.append(box(
                0, offset - 50, clear, offset + ew + 50,
            ))
        elif wall == "east":
            skeleton.polygons.append(box(
                vw - clear, offset - 50, vw, offset + ew + 50,
            ))

    # Internal cross-aisles removed — row-based candidate generation
    # now handles circulation spacing via explicit aisle_width_cm gaps.

    return skeleton


# ── 障礙物處理 ───────────────────────────────────────────


def build_obstacle_union(venue: Venue) -> MultiPolygon | Polygon | None:
    """將所有障礙物合併為一個 Shapely 幾何體。"""
    polys = []
    # Non-solid obstacle types that don't block floor placement
    _SKIP_TYPES = {"low_ceiling"}
    for obs in venue.obstacles:
        if obs.get("type") in _SKIP_TYPES:
            continue
        x = obs.get("x_cm")
        y = obs.get("y_cm")
        w = obs.get("width_cm")
        d = obs.get("depth_cm")
        if x is None or y is None or w is None or d is None:
            continue
        polys.append(box(x, y, x + w, y + d))
    if not polys:
        return None
    return unary_union(polys)


# ── 功能子區 ─────────────────────────────────────────────


class SubZoneType(Enum):
    """功能子區類型。"""
    ENTRANCE_SCENIC = "entrance_scenic"  # 入口景觀（前 20%）
    SHELF_CORRIDOR = "shelf_corridor"    # 商品走廊（沿牆）
    CENTER_ISLAND = "center_island"      # 中央島台（中間開放區）
    EXPERIENCE_DEEP = "experience_deep"  # 體驗深水區（最深處）
    CHECKOUT_AREA = "checkout_area"      # 結帳區（動線後段）
    STORAGE = "storage"                  # 後勤儲藏（牆角 140cm 深）


# 兩種策略的道具→子區對應
_STRATEGY_SUBZONE_MAP: dict[PlacementStrategy, dict[PropCategory, list[SubZoneType]]] = {
    PlacementStrategy.DEPARTMENT_STORE: {
        # 百貨模式：FRP入口破冰 → 扭蛋中段驚喜 → 拍貼最深處引流
        # 所有類型都包含 CENTER_ISLAND 作為 fallback，確保中央不空
        PropCategory.LANDMARK:   [SubZoneType.ENTRANCE_SCENIC, SubZoneType.CENTER_ISLAND],
        PropCategory.PHOTO_SPOT: [SubZoneType.ENTRANCE_SCENIC, SubZoneType.CENTER_ISLAND],
        PropCategory.DISPLAY:    [SubZoneType.ENTRANCE_SCENIC, SubZoneType.CENTER_ISLAND, SubZoneType.SHELF_CORRIDOR],
        PropCategory.SALES_SHELF:[SubZoneType.SHELF_CORRIDOR, SubZoneType.CENTER_ISLAND, SubZoneType.ENTRANCE_SCENIC],
        PropCategory.GACHA:      [SubZoneType.CENTER_ISLAND, SubZoneType.ENTRANCE_SCENIC],
        PropCategory.CHECKOUT:   [SubZoneType.CHECKOUT_AREA, SubZoneType.CENTER_ISLAND],
        PropCategory.EXPERIENCE: [SubZoneType.EXPERIENCE_DEEP, SubZoneType.CENTER_ISLAND],
        PropCategory.UTILITY:    [SubZoneType.STORAGE, SubZoneType.CENTER_ISLAND, SubZoneType.SHELF_CORRIDOR],
    },
    PlacementStrategy.STANDALONE_VENUE: {
        # 獨立展場模式：FRP深處引流 → 扭蛋/拍貼門口快消
        PropCategory.LANDMARK:   [SubZoneType.CENTER_ISLAND, SubZoneType.EXPERIENCE_DEEP],
        PropCategory.PHOTO_SPOT: [SubZoneType.CENTER_ISLAND, SubZoneType.EXPERIENCE_DEEP],
        PropCategory.DISPLAY:    [SubZoneType.ENTRANCE_SCENIC, SubZoneType.CENTER_ISLAND, SubZoneType.SHELF_CORRIDOR],
        PropCategory.SALES_SHELF:[SubZoneType.SHELF_CORRIDOR, SubZoneType.CENTER_ISLAND, SubZoneType.ENTRANCE_SCENIC],
        PropCategory.GACHA:      [SubZoneType.ENTRANCE_SCENIC, SubZoneType.CENTER_ISLAND],
        PropCategory.CHECKOUT:   [SubZoneType.CHECKOUT_AREA, SubZoneType.CENTER_ISLAND],
        PropCategory.EXPERIENCE: [SubZoneType.ENTRANCE_SCENIC, SubZoneType.CENTER_ISLAND, SubZoneType.EXPERIENCE_DEEP],
        PropCategory.UTILITY:    [SubZoneType.STORAGE, SubZoneType.CENTER_ISLAND, SubZoneType.SHELF_CORRIDOR],
    },
}

# 預設策略（向後相容）
_CATEGORY_TO_SUBZONE = _STRATEGY_SUBZONE_MAP[PlacementStrategy.STANDALONE_VENUE]

# 子區的視覺設定
_SUBZONE_COLORS: dict[SubZoneType, tuple[str, str]] = {
    SubZoneType.ENTRANCE_SCENIC: ("#FFF3E0", "#EF6C00"),    # 淡橘
    SubZoneType.SHELF_CORRIDOR:  ("#E3F2FD", "#1565C0"),    # 淡藍
    SubZoneType.CENTER_ISLAND:   ("#E8F5E9", "#2E7D32"),    # 淡綠
    SubZoneType.EXPERIENCE_DEEP: ("#F3E5F5", "#6A1B9A"),    # 淡紫
    SubZoneType.CHECKOUT_AREA:   ("#FFFDE7", "#F57F17"),    # 淡黃
    SubZoneType.STORAGE:         ("#ECEFF1", "#546E7A"),    # 淡灰
}

_SUBZONE_LABELS: dict[SubZoneType, str] = {
    SubZoneType.ENTRANCE_SCENIC: "入口景觀區",
    SubZoneType.SHELF_CORRIDOR:  "商品走廊",
    SubZoneType.CENTER_ISLAND:   "中央島台區",
    SubZoneType.EXPERIENCE_DEEP: "體驗深水區",
    SubZoneType.CHECKOUT_AREA:   "結帳區",
    SubZoneType.STORAGE:         "儲藏室",
}


@dataclass
class SubZone:
    """功能子區。"""
    sz_type: SubZoneType
    x_cm: float
    y_cm: float
    width_cm: float
    depth_cm: float

    def as_polygon(self) -> Polygon:
        return box(self.x_cm, self.y_cm,
                    self.x_cm + self.width_cm, self.y_cm + self.depth_cm)


def compute_subzones(zone: Zone, venue: Venue) -> list[SubZone]:
    """將一個 IP zone 切成功能子區。

    切分邏輯（參考松菸/夢時代實際平配圖）：
    - 靠近入口方向的前 20% → 入口景觀區
    - 最遠離入口的 20% → 體驗深水區
    - 沿左右牆面各 shelf_depth → 商品走廊
    - 牆角 140cm 深 → 儲藏室
    - 動線後段（深水區前方）→ 結帳區
    - 剩餘中央 → 中央島台區
    """
    zx, zy = zone.x_cm, zone.y_cm
    zw, zd = zone.width_cm, zone.depth_cm
    subzones: list[SubZone] = []

    # 判斷入口方向：找最近的入口
    ent_wall = "west"
    if venue.entrances:
        ent_wall = venue.entrances[0].get("wall", "west")

    # 依入口方向定義 "前方" 和 "深處"
    # 前方 = 靠入口那一側，深處 = 對面
    scenic_ratio = 0.12  # 入口景觀 12%（縮小，留更多給中央）
    deep_ratio = 0.12    # 體驗深水 12%
    checkout_ratio = 0.08  # 結帳區 8%
    shelf_depth = 120     # 商品走廊沿牆寬度 120cm（可放木層架+走道）
    storage_depth = 140   # 儲藏室深度 140cm

    if ent_wall in ("west", "east"):
        # 入口在左或右 → 前後方向是 X 軸
        if ent_wall == "west":
            # 入口景觀：左側前 20%
            scenic_w = zw * scenic_ratio
            subzones.append(SubZone(SubZoneType.ENTRANCE_SCENIC,
                                   zx, zy, scenic_w, zd))
            # 體驗深水區：右側後 20%
            deep_w = zw * deep_ratio
            deep_x = zx + zw - deep_w
            subzones.append(SubZone(SubZoneType.EXPERIENCE_DEEP,
                                   deep_x, zy, deep_w, zd))
            # 結帳區：體驗區前方 10%
            ck_w = zw * checkout_ratio
            ck_x = deep_x - ck_w
            subzones.append(SubZone(SubZoneType.CHECKOUT_AREA,
                                   ck_x, zy + zd * 0.3, ck_w, zd * 0.4))
            # 儲藏室：右下角
            subzones.append(SubZone(SubZoneType.STORAGE,
                                   deep_x, zy + zd - storage_depth,
                                   deep_w, storage_depth))
            # 商品走廊：上下牆面
            mid_x = zx + scenic_w
            mid_w = zw - scenic_w - deep_w
            subzones.append(SubZone(SubZoneType.SHELF_CORRIDOR,
                                   mid_x, zy, mid_w, shelf_depth))
            subzones.append(SubZone(SubZoneType.SHELF_CORRIDOR,
                                   mid_x, zy + zd - shelf_depth,
                                   mid_w, shelf_depth))
            # 中央島台：中間剩餘
            subzones.append(SubZone(SubZoneType.CENTER_ISLAND,
                                   mid_x, zy + shelf_depth,
                                   mid_w, zd - shelf_depth * 2))
        else:
            # east 入口 — 鏡像
            scenic_w = zw * scenic_ratio
            scenic_x = zx + zw - scenic_w
            subzones.append(SubZone(SubZoneType.ENTRANCE_SCENIC,
                                   scenic_x, zy, scenic_w, zd))
            deep_w = zw * deep_ratio
            subzones.append(SubZone(SubZoneType.EXPERIENCE_DEEP,
                                   zx, zy, deep_w, zd))
            ck_w = zw * checkout_ratio
            subzones.append(SubZone(SubZoneType.CHECKOUT_AREA,
                                   zx + deep_w, zy + zd * 0.3,
                                   ck_w, zd * 0.4))
            subzones.append(SubZone(SubZoneType.STORAGE,
                                   zx, zy + zd - storage_depth,
                                   deep_w, storage_depth))
            mid_x = zx + deep_w
            mid_w = zw - scenic_w - deep_w
            subzones.append(SubZone(SubZoneType.SHELF_CORRIDOR,
                                   mid_x, zy, mid_w, shelf_depth))
            subzones.append(SubZone(SubZoneType.SHELF_CORRIDOR,
                                   mid_x, zy + zd - shelf_depth,
                                   mid_w, shelf_depth))
            subzones.append(SubZone(SubZoneType.CENTER_ISLAND,
                                   mid_x, zy + shelf_depth,
                                   mid_w, zd - shelf_depth * 2))

    else:
        # 入口在上或下 → 前後方向是 Y 軸
        if ent_wall == "north":
            scenic_d = zd * scenic_ratio
            subzones.append(SubZone(SubZoneType.ENTRANCE_SCENIC,
                                   zx, zy, zw, scenic_d))
            deep_d = zd * deep_ratio
            deep_y = zy + zd - deep_d
            subzones.append(SubZone(SubZoneType.EXPERIENCE_DEEP,
                                   zx, deep_y, zw, deep_d))
            ck_d = zd * checkout_ratio
            subzones.append(SubZone(SubZoneType.CHECKOUT_AREA,
                                   zx + zw * 0.3, deep_y - ck_d,
                                   zw * 0.4, ck_d))
            subzones.append(SubZone(SubZoneType.STORAGE,
                                   zx, deep_y, storage_depth, deep_d))
            mid_y = zy + scenic_d
            mid_d = zd - scenic_d - deep_d
            subzones.append(SubZone(SubZoneType.SHELF_CORRIDOR,
                                   zx, mid_y, shelf_depth, mid_d))
            subzones.append(SubZone(SubZoneType.SHELF_CORRIDOR,
                                   zx + zw - shelf_depth, mid_y,
                                   shelf_depth, mid_d))
            subzones.append(SubZone(SubZoneType.CENTER_ISLAND,
                                   zx + shelf_depth, mid_y,
                                   zw - shelf_depth * 2, mid_d))
        else:  # south
            scenic_d = zd * scenic_ratio
            scenic_y = zy + zd - scenic_d
            subzones.append(SubZone(SubZoneType.ENTRANCE_SCENIC,
                                   zx, scenic_y, zw, scenic_d))
            deep_d = zd * deep_ratio
            subzones.append(SubZone(SubZoneType.EXPERIENCE_DEEP,
                                   zx, zy, zw, deep_d))
            ck_d = zd * checkout_ratio
            subzones.append(SubZone(SubZoneType.CHECKOUT_AREA,
                                   zx + zw * 0.3, zy + deep_d,
                                   zw * 0.4, ck_d))
            subzones.append(SubZone(SubZoneType.STORAGE,
                                   zx + zw - storage_depth, zy,
                                   storage_depth, deep_d))
            mid_y = zy + deep_d
            mid_d = zd - scenic_d - deep_d
            subzones.append(SubZone(SubZoneType.SHELF_CORRIDOR,
                                   zx, mid_y, shelf_depth, mid_d))
            subzones.append(SubZone(SubZoneType.SHELF_CORRIDOR,
                                   zx + zw - shelf_depth, mid_y,
                                   shelf_depth, mid_d))
            subzones.append(SubZone(SubZoneType.CENTER_ISLAND,
                                   zx + shelf_depth, mid_y,
                                   zw - shelf_depth * 2, mid_d))

    return subzones


def _find_subzone_for_category(
    category: PropCategory,
    subzones: list[SubZone],
    strategy: PlacementStrategy = PlacementStrategy.STANDALONE_VENUE,
) -> list[SubZone]:
    """依道具分類和營運策略找到對應的功能子區（按優先序）。"""
    subzone_map = _STRATEGY_SUBZONE_MAP.get(strategy, _CATEGORY_TO_SUBZONE)
    target_types = subzone_map.get(category, [])
    result = []
    for sz_type in target_types:
        for sz in subzones:
            if sz.sz_type == sz_type:
                result.append(sz)
    if not result:
        result = list(subzones)
    return result


# ── 排版核心 ─────────────────────────────────────────────


def layout(venue: Venue, props: list[Prop],
           selected_ips: list[str] | None = None,
           layout_mode: str = "grid",
           aisle_width_cm: float = DEFAULT_AISLE_CM,
           strategy: PlacementStrategy = PlacementStrategy.STANDALONE_VENUE,
           combo: ComboConfig | None = None,
           use_case_seed: bool = True,
           ) -> list[PlacedProp]:
    """主排版函式。

    layout_mode:
      - "grid": 均勻網格分散（預設）
      - "loop": 迴圈型動線（沿牆→中央）
      - "serpentine": S 型動線（左右折返）

    aisle_width_cm: 陳列排間走道寬度（建議 120-150cm，消防法規下限 120cm）
                     此為彈性參考值，不做硬性限制，引擎會根據場地大小自動微調。

    use_case_seed: 是否先套用最相似歷史案例的佈局，再用引擎補充剩餘道具。
                   預設 True — 優先參考歷史案例。
    """
    ips_in_use = selected_ips or (
        [z["ip"] for z in venue.ip_zones] if venue.ip_zones else ["default"]
    )

    # ── 動線形態自動判斷 ──
    flow_config = detect_flow_config(venue, len(ips_in_use))
    print(f"   動線形態：{flow_config.flow_type.value} | "
          f"牆面：{flow_config.wall_mode.value} | "
          f"中島：{flow_config.island_mode.value}")

    # 使用動線配置的走道寬度（除非使用者指定）
    aisle_width_cm = float(aisle_width_cm)
    if aisle_width_cm == DEFAULT_AISLE_CM:
        aisle_width_cm = flow_config.aisle_width_cm

    if aisle_width_cm < AISLE_MIN_CM:
        print(f"⚠ 走道寬度 {aisle_width_cm}cm 低於消防法規下限 {AISLE_MIN_CM}cm")

    zones = compute_zones(venue)
    obstacles = build_obstacle_union(venue)
    aisle_skeleton = build_aisle_skeleton(venue, zones)

    placed: list[PlacedProp] = []
    occupied: list[Polygon] = []

    if obstacles:
        occupied.append(obstacles)
    aisle_union = aisle_skeleton.as_union()
    if aisle_union:
        occupied.append(aisle_union)

    ips_in_use = selected_ips or [z.ip for z in zones]
    venue_area = (venue.width_cm * venue.depth_cm) / 10000

    # ── Phase -1: 歷史案例佈局種子 ──
    # 先找最相似的歷史案例，套用其精確座標作為佈局基礎
    seeded_names: set[str] = set()
    if use_case_seed:
        cases_dir = Path(__file__).parent / "cases"
        if cases_dir.exists():
            n_brands = len(ips_in_use)
            result = find_best_layout(venue, cases_dir, n_brands)
            if result:
                best_path, best_score = result
                # 只在相似度 > 0.5 時套用（太低的匹配不可靠）
                if best_score > 0.5:
                    layout_data = load_layout_json(best_path)
                    print(f"   案例種子：{best_path.stem}（相似度 {best_score:.3f}）")

                    # 建立名稱索引
                    name_index: dict[str, Prop] = {}
                    for p in props:
                        name_index[p.name] = p
                        short = p.name.split("(")[0].split("（")[0].strip()
                        if short not in name_index:
                            name_index[short] = p

                    # 按比例縮放座標（案例場地 → 實際場地）
                    case_zones = layout_data.zones
                    case_max_x = max((z.get("x", 0) + z.get("w", 0)
                                      for z in case_zones.values()), default=1)
                    case_max_y = max((z.get("y", 0) + z.get("h", 0)
                                      for z in case_zones.values()), default=1)
                    scale_x = venue.width_cm / case_max_x if case_max_x > 0 else 1.0
                    scale_y = venue.depth_cm / case_max_y if case_max_y > 0 else 1.0

                    seed_count = 0
                    for lp in layout_data.placed_props:
                        lp_name = lp.get("name", "")
                        # 跳過空間概念性名稱（不是實體道具）
                        if any(kw in lp_name for kw in (
                            "主視覺", "投影區", "結帳區", "置物區", "儲藏室",
                            "易拉展", "灑水頭", "保全", "配電", "電器室",
                            "儲物", "燈具", "隔板", "吊旗", "立牌",
                        )):
                            continue

                        found = _match_layout_prop(lp_name, name_index)
                        if not found or found.availability != PropAvailability.AVAILABLE:
                            continue

                        # 品牌過濾：案例種子的道具必須匹配目前選定的 IP
                        # 通用道具可以放，但品牌專屬道具必須屬於選定的品牌
                        prop_affinity = found.ip_affinity.strip().lower()
                        if prop_affinity != "通用":
                            if not any(ip.lower() in prop_affinity
                                       for ip in ips_in_use):
                                continue

                        # 縮放座標
                        x = float(lp.get("x_cm", 0)) * scale_x
                        y = float(lp.get("y_cm", 0)) * scale_y
                        rotated = lp.get("rotated", False)
                        zone_ip = lp.get("zone", "default")

                        # 邊界檢查
                        pw = found.depth_cm if rotated else found.width_cm
                        pd = found.width_cm if rotated else found.depth_cm
                        pw = pw if pw > 0 else 60
                        pd = pd if pd > 0 else 60
                        if x + pw > venue.width_cm or y + pd > venue.depth_cm:
                            continue
                        if x < 0 or y < 0:
                            continue

                        # 碰撞檢查
                        prop_box = box(x, y, x + pw, y + pd)
                        if any(prop_box.intersects(occ) for occ in occupied):
                            continue

                        prop = Prop(
                            prop_id=found.prop_id, name=found.name,
                            category_name=found.category_name,
                            width_cm=found.width_cm, depth_cm=found.depth_cm,
                            height_cm=found.height_cm,
                            function_tag=found.function_tag,
                            needs_power=found.needs_power,
                            ip_affinity=found.ip_affinity,
                            status=found.status, quantity=1,
                            availability=found.availability,
                        )
                        # 重映射 zone_ip：案例的 zone 名稱可能跟目前場地不同
                        # 根據道具座標判斷它在哪個實際 zone 內
                        actual_zone_ip = zone_ip
                        for z in zones:
                            if (z.x_cm <= x <= z.x_cm + z.width_cm and
                                    z.y_cm <= y <= z.y_cm + z.depth_cm):
                                actual_zone_ip = z.ip
                                break
                        # 如果 zone 不在選定 IP 中，用第一個選定 IP
                        if actual_zone_ip not in ips_in_use:
                            actual_zone_ip = ips_in_use[0]

                        placed.append(PlacedProp(
                            prop=prop, x_cm=x, y_cm=y,
                            zone_ip=actual_zone_ip, rotated=rotated,
                        ))
                        buf = SIDE_GAP_CM / 2
                        occupied.append(box(x - buf, y - buf, x + pw + buf, y + pd + buf))
                        seeded_names.add(found.name)
                        seed_count += 1

                    if seed_count > 0:
                        print(f"   案例種子放置：{seed_count} 件道具（從歷史案例復刻）")

    filtered = _filter_props_for_event(props, ips_in_use, combo, venue_area)

    # 從 filtered 中移除已被案例種子放置的同名道具（按數量扣除）
    if seeded_names:
        seeded_counts: dict[str, int] = {}
        for pp in placed:
            seeded_counts[pp.prop.name] = seeded_counts.get(pp.prop.name, 0) + 1
        remaining: list[Prop] = []
        deduct_tracker: dict[str, int] = {}
        for p in filtered:
            if p.name in seeded_counts:
                already = deduct_tracker.get(p.name, 0)
                if already < seeded_counts[p.name]:
                    deduct_tracker[p.name] = already + 1
                    continue
            remaining.append(p)
        filtered = remaining

    categorized = _categorize_and_sort(filtered)

    # 預先計算各 zone 的功能子區
    zone_subzones: dict[str, list[SubZone]] = {}
    for z in zones:
        zone_subzones[z.ip] = compute_subzones(z, venue)

    # ── Phase 0: 連續牆面規劃（批次放置沿牆道具） ──
    # 牆面配額依動線牆面模式調整（案例歸納）
    wall_props_by_zone: dict[str, list[Prop]] = {z.ip: [] for z in zones}
    non_wall_categorized: list[tuple[Prop, PropCategory]] = []
    wall_placed_ids: set[int] = set()

    wall_eligible = [(p, c) for p, c in categorized
                     if _is_wall_mount(p) and c in (PropCategory.SALES_SHELF, PropCategory.UTILITY)]
    # 牆面配額依模式調整：三面圍繞放更多上牆，單面長排集中一面
    if flow_config.wall_mode == WallMode.THREE_WALL:
        wall_quota = max(int(len(wall_eligible) * 0.7), 6)  # 70% 上牆
    elif flow_config.wall_mode == WallMode.SINGLE_WALL:
        wall_quota = max(int(len(wall_eligible) * 0.8), 4)  # 80% 集中一面
    else:  # DUAL_WALL
        wall_quota = max(len(wall_eligible) // 2, 4)  # 50% 上牆
    wall_count_so_far = 0

    rr_index_wall = 0
    zone_counter_wall: dict[str, int] = {z.ip: 0 for z in zones}

    for prop, category in categorized:
        if (_is_wall_mount(prop)
                and category in (PropCategory.SALES_SHELF, PropCategory.UTILITY)
                and wall_count_so_far < wall_quota):
            zone, rr_index_wall = _pick_zone(
                prop, zones, ips_in_use, rr_index_wall, zone_counter_wall)
            if zone:
                wall_props_by_zone[zone.ip].append(prop)
                zone_counter_wall[zone.ip] = zone_counter_wall.get(zone.ip, 0) + 1
                wall_count_so_far += 1
            else:
                non_wall_categorized.append((prop, category))
        else:
            non_wall_categorized.append((prop, category))

    # 對每個 zone 批次規劃牆面
    for z in zones:
        wall_props = wall_props_by_zone.get(z.ip, [])
        if not wall_props:
            continue
        wall_placements = _plan_wall_shelves(wall_props, z, occupied, venue)
        for prop, x, y, rotated in wall_placements:
            placed.append(PlacedProp(
                prop=prop, x_cm=x, y_cm=y,
                zone_ip=z.ip, rotated=rotated,
            ))
            wall_placed_ids.add(id(prop))

    wall_placed_count = len(wall_placed_ids)
    if wall_placed_count:
        print(f"   牆面規劃：{wall_placed_count} 件道具沿牆連續排列")

    # ── Phase 0.5: 道具組合搭配放置（收銀 L 型、扭蛋組、小扭蛋排） ──
    combo_placed_ids: set[int] = set()

    # 分離出組合道具
    checkout_main: list[Prop] = []
    checkout_tables: list[Prop] = []
    checkout_cabinets: list[Prop] = []
    big_gachas: list[Prop] = []
    prize_cabinets: list[Prop] = []
    coin_machines: list[Prop] = []
    small_gachas: list[Prop] = []

    for prop, _cat in non_wall_categorized:
        name = prop.name
        if "櫃檯" in name or "IBM" in name:
            checkout_main.append(prop)
        elif "摺疊桌" in name:
            checkout_tables.append(prop)
        elif "八格櫃" in name or "四格櫃" in name:
            checkout_cabinets.append(prop)
        elif "大扭蛋" in name and "獎項" not in name:
            big_gachas.append(prop)
        elif "獎項" in name:
            prize_cabinets.append(prop)
        elif "兌幣" in name:
            coin_machines.append(prop)
        elif "小扭蛋" in name:
            small_gachas.append(prop)

    def _place_combo_group(
        combo_placements: list[tuple[Prop, float, float, bool]],
        zone_ip: str,
    ) -> int:
        count = 0
        for cp, cx, cy, cr in combo_placements:
            pw = cp.depth_cm if cr else cp.width_cm
            pd = cp.width_cm if cr else cp.depth_cm
            pw = pw if pw > 0 else 60
            pd = pd if pd > 0 else 60
            if cx < 0 or cy < 0 or cx + pw > venue.width_cm or cy + pd > venue.depth_cm:
                continue
            prop_box = box(cx, cy, cx + pw, cy + pd)
            if any(prop_box.intersects(occ) for occ in occupied):
                continue
            placed.append(PlacedProp(prop=cp, x_cm=cx, y_cm=cy,
                                     zone_ip=zone_ip, rotated=cr))
            buf = SIDE_GAP_CM / 2
            occupied.append(box(cx - buf, cy - buf, cx + pw + buf, cy + pd + buf))
            combo_placed_ids.add(id(cp))
            count += 1
        return count

    # A. 收銀台 L 型組合
    if checkout_main:
        ck_prop = checkout_main[0]
        ck_pos = _place_checkout_at_boundary(ck_prop, zones, occupied, venue)
        if not ck_pos:
            for z in zones:
                ck_subzones = [sz for sz in zone_subzones.get(z.ip, [])
                               if sz.sz_type == SubZoneType.CHECKOUT_AREA]
                if ck_subzones:
                    sz = ck_subzones[0]
                    ck_pos = (sz.x_cm + 20, sz.y_cm + 20, False)
                    break
        if ck_pos:
            cx, cy, _ = ck_pos
            combo_parts = place_checkout_L_shape(
                ck_prop, checkout_tables, checkout_cabinets, cx, cy,
            )
            n = _place_combo_group(combo_parts, "shared")
            if n > 0:
                print(f"   收銀組合：{n} 件道具 L 型排列")

    # B. 大扭蛋+獎項櫃+兌幣機 組合
    # 規則（15 案例統計）：大扭蛋和儲藏室應分離
    #   - 平均距離 940cm，中位數 814cm
    #   - 53% 的案例中儲藏更深（離入口更遠），扭蛋在前段
    #   - 最低分離距離根據場地對角線縮放（小場地可近至 200cm）
    storage_centers: list[tuple[float, float]] = []
    for z in zones:
        for sz in zone_subzones.get(z.ip, []):
            if sz.sz_type == SubZoneType.STORAGE:
                storage_centers.append((
                    sz.x_cm + sz.width_cm / 2,
                    sz.y_cm + sz.depth_cm / 2,
                ))
    venue_diagonal = math.sqrt(venue.width_cm**2 + venue.depth_cm**2)
    min_gacha_storage_dist = max(200, venue_diagonal * 0.25)

    for i, bg in enumerate(big_gachas):
        prize = prize_cabinets[i] if i < len(prize_cabinets) else None
        coin = coin_machines[0] if i == 0 and coin_machines else None
        for z in zones:
            gacha_subzones = _find_subzone_for_category(
                PropCategory.GACHA, zone_subzones.get(z.ip, []), strategy)
            if not gacha_subzones:
                continue
            rule = get_rule(PropCategory.GACHA)
            if not rule:
                continue
            # 優先排除 STORAGE 子區，扭蛋不放儲藏室附近
            gacha_subzones_filtered = [
                sz for sz in gacha_subzones
                if sz.sz_type != SubZoneType.STORAGE
            ]
            target_szs = gacha_subzones_filtered or gacha_subzones
            gacha_pos = None
            for gsz in target_szs:
                candidate = _find_position(
                    bg, Zone(ip=z.ip, x_cm=gsz.x_cm,
                             y_cm=gsz.y_cm,
                             width_cm=gsz.width_cm,
                             depth_cm=gsz.depth_cm,
                             color=z.color),
                    rule, occupied, venue, layout_mode, aisle_width_cm,
                )
                if not candidate:
                    continue
                cx, cy, cr = candidate
                # 檢查與儲藏室的距離
                too_close = False
                for scx, scy in storage_centers:
                    dist = math.sqrt((cx - scx)**2 + (cy - scy)**2)
                    if dist < min_gacha_storage_dist:
                        too_close = True
                        break
                if not too_close:
                    gacha_pos = candidate
                    break
            # 回退：如果所有位置都太近，仍然放（不卡住）
            if not gacha_pos:
                gacha_pos = _find_position(
                    bg, Zone(ip=z.ip, x_cm=target_szs[0].x_cm,
                             y_cm=target_szs[0].y_cm,
                             width_cm=target_szs[0].width_cm,
                             depth_cm=target_szs[0].depth_cm,
                             color=z.color),
                    rule, occupied, venue, layout_mode, aisle_width_cm,
                )
            if gacha_pos:
                gx, gy, _ = gacha_pos
                combo_parts = place_gacha_set(bg, prize, coin, gx, gy)
                _place_combo_group(combo_parts, z.ip)
                break

    # C. 小扭蛋機連續排列
    if small_gachas:
        for z in zones:
            sg_subzones = _find_subzone_for_category(
                PropCategory.GACHA, zone_subzones.get(z.ip, []), strategy)
            if not sg_subzones:
                continue
            rule = get_rule(PropCategory.GACHA)
            if not rule:
                continue
            sg_pos = _find_position(
                small_gachas[0],
                Zone(ip=z.ip, x_cm=sg_subzones[0].x_cm,
                     y_cm=sg_subzones[0].y_cm,
                     width_cm=sg_subzones[0].width_cm,
                     depth_cm=sg_subzones[0].depth_cm,
                     color=z.color),
                rule, occupied, venue, layout_mode, aisle_width_cm,
            )
            if sg_pos:
                sx, sy, _ = sg_pos
                combo_parts = place_small_gacha_row(small_gachas, sx, sy)
                _place_combo_group(combo_parts, z.ip)
                break

    # ── Phase 1: 其餘道具依功能子區放置 ──
    zone_counter: dict[str, int] = {z.ip: 0 for z in zones}
    rr_index = 0

    for prop, category in non_wall_categorized:
        if id(prop) in combo_placed_ids:
            continue

        rule = get_rule(category)
        if not rule:
            continue

        zone, rr_index = _pick_zone(prop, zones, ips_in_use, rr_index, zone_counter)
        if not zone:
            continue

        subzones = _find_subzone_for_category(category, zone_subzones.get(zone.ip, []), strategy)
        position = _find_position_in_subzones(
            prop, subzones, zone, rule, occupied, venue, layout_mode, aisle_width_cm,
        )
        if position:
            x, y, rotated = position
            placed.append(PlacedProp(
                prop=prop, x_cm=x, y_cm=y,
                zone_ip=zone.ip, rotated=rotated,
            ))
            w = prop.depth_cm if rotated else prop.width_cm
            d = prop.width_cm if rotated else prop.depth_cm
            if w > 0 and d > 0:
                # FRP/景觀道具需要「停留廣場」— 周圍 150cm 淨空
                # 讓觀眾可以圍繞拍照、觀賞，不被其他道具擠壓
                # 案例統計：FRP 最近道具中位距離 111cm，獨立型 150-200cm
                if category in (PropCategory.LANDMARK, PropCategory.PHOTO_SPOT):
                    buf = 150  # 停留廣場半徑
                else:
                    buf = SIDE_GAP_CM / 2
                occupied.append(box(x - buf, y - buf, x + w + buf, y + d + buf))
            zone_counter[zone.ip] = zone_counter.get(zone.ip, 0) + 1

    return placed


def _is_wall_mount(prop: Prop) -> bool:
    """判斷是否為壁掛式道具（壁櫃、洞洞板、木框等需貼牆安裝）。"""
    tag = prop.function_tag
    name = prop.name
    if "壁欄" in tag or "壁面結構" in tag:
        return True
    if any(kw in name for kw in ("壁櫃", "洞洞板", "木框", "鋁擠")):
        return True
    return False


# ── 連續牆面規劃 ────────────────────────────────────────────


@dataclass
class WallSegment:
    """一段可用的牆面（扣除柱子、入口後的連續空間）。"""
    wall_name: str       # "north" / "south" / "east" / "west"
    start_cm: float      # 沿牆方向的起點座標
    end_cm: float        # 沿牆方向的終點座標
    fixed_cm: float      # 垂直於牆面的固定座標（道具放置的 y 或 x）
    rotated: bool        # 道具是否需旋轉 90°
    depth_cm: float      # 道具背面到牆面的深度位置

    @property
    def length(self) -> float:
        return self.end_cm - self.start_cm


def _compute_wall_segments(venue: Venue, zone: Zone) -> list[WallSegment]:
    """計算場地四面牆可用的連續段落（扣除柱子、入口、牆壁限制）。

    優先使用 venue.walls 的 usable_segments（精確定義每面牆的可用範圍）。
    若 venue 沒有 walls 欄位，回退到自動偵測（柱子+入口扣除法）。

    回傳依長度降序排列的牆面段落。最長的牆面最適合做連續商品牆。
    """
    vw, vd = venue.width_cm, venue.depth_cm
    margin = PERIMETER_AISLE_CM
    gap = SIDE_GAP_CM

    # 收集柱子和入口的遮擋區域
    obstacles_on_wall: dict[str, list[tuple[float, float]]] = {
        "north": [], "south": [], "east": [], "west": [],
    }

    for obs in venue.obstacles:
        if obs.get("type") != "column":
            continue
        ox = obs.get("x_cm", 0)
        oy = obs.get("y_cm", 0)
        ow = obs.get("width_cm", 82)
        od = obs.get("depth_cm", 82)
        if oy < margin + od:
            obstacles_on_wall["north"].append((ox - gap, ox + ow + gap))
        if oy + od > vd - margin - od:
            obstacles_on_wall["south"].append((ox - gap, ox + ow + gap))
        if ox < margin + ow:
            obstacles_on_wall["west"].append((oy - gap, oy + od + gap))
        if ox + ow > vw - margin - ow:
            obstacles_on_wall["east"].append((oy - gap, oy + od + gap))

    for ent in venue.entrances:
        wall = ent.get("wall", "south")
        offset = ent.get("offset_cm", 0)
        ew = ent.get("width_cm", 200)
        if wall in obstacles_on_wall:
            obstacles_on_wall[wall].append((offset - 50, offset + ew + 50))

    # 如果 venue 有定義牆壁可用段落，用它來限制
    # 將「不在 usable_segments 範圍內的區域」加入遮擋
    if venue.walls:
        for wall_def in venue.walls:
            wall_name = wall_def.get("wall", "")
            if wall_name not in obstacles_on_wall:
                continue
            usable = wall_def.get("usable_segments", [])
            if not usable:
                continue
            # 取得這面牆的總長度
            if wall_name in ("north", "south"):
                total_len = vw
            else:
                total_len = vd
            # 把不可用的區段（usable 的空隙）加入遮擋
            cursor = 0.0
            for seg in sorted(usable, key=lambda s: s.get("start_cm", 0)):
                seg_start = seg.get("start_cm", 0)
                seg_end = seg.get("end_cm", total_len)
                if seg_start > cursor:
                    obstacles_on_wall[wall_name].append((cursor, seg_start))
                cursor = seg_end
            if cursor < total_len:
                obstacles_on_wall[wall_name].append((cursor, total_len))

    def _free_segments(total_start: float, total_end: float,
                       blocked: list[tuple[float, float]]) -> list[tuple[float, float]]:
        """從一段總長度中扣除被遮擋的區域，回傳自由段落。"""
        if not blocked:
            return [(total_start, total_end)]
        # 合併重疊的遮擋區域
        sorted_b = sorted(blocked)
        merged = [sorted_b[0]]
        for s, e in sorted_b[1:]:
            if s <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e))
            else:
                merged.append((s, e))
        # 計算自由段
        free = []
        cursor = total_start
        for bs, be in merged:
            if bs > cursor:
                free.append((cursor, bs))
            cursor = max(cursor, be)
        if cursor < total_end:
            free.append((cursor, total_end))
        return free

    segments: list[WallSegment] = []
    zx, zy = zone.x_cm, zone.y_cm
    zw, zd = zone.width_cm, zone.depth_cm

    # 偏移 1cm 避免邊界碰撞（Shapely edge-touching = intersects）
    inset = 1

    # 北牆（上）：x 方向排列，y 固定
    for s, e in _free_segments(zx, zx + zw, obstacles_on_wall["north"]):
        if e - s > 50:
            segments.append(WallSegment("north", s, e, margin + inset, False, margin + inset))

    # 南牆（下）：x 方向排列
    for s, e in _free_segments(zx, zx + zw, obstacles_on_wall["south"]):
        if e - s > 50:
            segments.append(WallSegment("south", s, e, vd - margin - inset, False, vd - margin - inset))

    # 東牆（右）：y 方向排列，x 固定，道具旋轉
    for s, e in _free_segments(zy, zy + zd, obstacles_on_wall["east"]):
        if e - s > 50:
            segments.append(WallSegment("east", s, e, vw - margin - inset, True, vw - margin - inset))

    # 西牆（左）：y 方向排列，道具旋轉
    for s, e in _free_segments(zy, zy + zd, obstacles_on_wall["west"]):
        if e - s > 50:
            segments.append(WallSegment("west", s, e, margin + inset, True, margin + inset))

    # 依長度降序排列 — 最長的牆面最適合做連續商品牆
    segments.sort(key=lambda s: s.length, reverse=True)
    return segments


def _plan_wall_shelves(
    wall_props: list[Prop],
    zone: Zone,
    occupied: list[Polygon],
    venue: Venue,
) -> list[tuple[Prop, float, float, bool]]:
    """批次規劃所有沿牆道具的位置，形成連續商品牆。

    回傳 [(prop, x, y, rotated), ...] 已規劃好的放置列表。
    策略：最長的牆面優先填滿，同一面牆的道具緊密排列。
    """
    if not wall_props:
        return []

    segments = _compute_wall_segments(venue, zone)
    if not segments:
        return []

    gap = SIDE_GAP_CM
    margin = PERIMETER_AISLE_CM
    vw, vd = venue.width_cm, venue.depth_cm
    placements: list[tuple[Prop, float, float, bool]] = []
    remaining = list(wall_props)

    for seg in segments:
        if not remaining:
            break

        cursor = seg.start_cm  # 沿牆方向的當前位置

        # 在這面牆上依序放置道具
        props_for_this_wall = list(remaining)
        for prop in props_for_this_wall:
            w = prop.width_cm if prop.width_cm > 0 else 89
            d = prop.depth_cm if prop.depth_cm > 0 else 30

            if seg.rotated:
                # 東西牆：沿 y 排列，x 固定
                prop_span = w  # 道具寬度沿牆方向
                prop_depth = d
            else:
                # 南北牆：沿 x 排列
                prop_span = w
                prop_depth = d

            if cursor + prop_span > seg.end_cm:
                break  # 這面牆放不下了

            # 計算放置座標（使用 segment 的 fixed_cm）
            if seg.wall_name == "north":
                px, py = cursor, seg.fixed_cm
            elif seg.wall_name == "south":
                px, py = cursor, seg.fixed_cm - prop_depth
            elif seg.wall_name == "east":
                px, py = seg.fixed_cm - prop_depth, cursor
            else:  # west
                px, py = seg.fixed_cm, cursor

            # 碰撞檢查
            pw = prop_depth if seg.rotated else prop_span
            pd = prop_span if seg.rotated else prop_depth
            prop_box = box(px, py, px + pw, py + pd)
            collision = any(prop_box.intersects(occ) for occ in occupied)

            if not collision:
                placements.append((prop, px, py, seg.rotated))
                occupied.append(box(px - gap/2, py - gap/2,
                                    px + pw + gap/2, py + pd + gap/2))
                remaining.remove(prop)
                cursor += prop_span + gap
            else:
                # 碰撞：跳過一個道具寬度的距離
                cursor += prop_span + gap

    return placements


def _find_wall_position(
    prop: Prop,
    zone: Zone,
    occupied: list[Polygon],
    venue: Venue,
) -> tuple[float, float, bool] | None:
    """為單一壁掛道具找牆面位置（兜底用，主要靠 _plan_wall_shelves 批次規劃）。"""
    result = _plan_wall_shelves([prop], zone, occupied, venue)
    if result:
        _, x, y, rotated = result[0]
        return (x, y, rotated)
    return None


def _prop_subzone_override(prop: Prop, subzones: list[SubZone]) -> list[SubZone] | None:
    """根據道具名稱強制指定子區（從案例歸納的核心規則）。

    規則（15 個案例統計）：
    1. 壁櫃 = 100% 沿牆 → SHELF_CORRIDOR only
    2. 流水台 = 100% 中央 → CENTER_ISLAND only
    3. 木層架-高 = 78% 沿牆 → SHELF_CORRIDOR 優先
    4. 木層架-矮 = 沿牆+中央 → SHELF_CORRIDOR + CENTER_ISLAND
    5. 網格層板台 = 80% 中央 → CENTER_ISLAND 優先
    6. 八格櫃 = 跟隨收銀台 → CHECKOUT_AREA
    7. 洞洞板 = 100% 沿牆 → SHELF_CORRIDOR only
    """
    name = prop.name
    wall_only = [sz for sz in subzones if sz.sz_type == SubZoneType.SHELF_CORRIDOR]
    center_only = [sz for sz in subzones if sz.sz_type == SubZoneType.CENTER_ISLAND]
    checkout = [sz for sz in subzones if sz.sz_type == SubZoneType.CHECKOUT_AREA]

    if "壁櫃" in name or "洞洞板" in name:
        return wall_only if wall_only else None
    if "流水台" in name:
        return center_only if center_only else None
    if "網格層板" in name:
        return (center_only + wall_only) if center_only else None
    if "木層架-高" in name:
        return (wall_only + center_only) if wall_only else None
    if "木層架-矮" in name:
        return (wall_only + center_only) if wall_only else None
    if "白鐵架" in name:
        return (wall_only + center_only) if wall_only else None
    if "八格櫃" in name or "四格櫃" in name:
        return (checkout + wall_only) if checkout else None
    return None


def _find_position_in_subzones(
    prop: Prop,
    subzones: list[SubZone],
    zone: Zone,
    rule,
    occupied: list[Polygon],
    venue: Venue,
    layout_mode: str,
    aisle_width_cm: float,
) -> tuple[float, float, bool] | None:
    """在功能子區列表中依序嘗試放置道具。

    放置優先順序：
    1. 壁掛式道具（壁櫃/洞洞板/木層架-高）→ 沿牆放置
    2. 道具名稱強制子區（流水台→中央、八格櫃→收銀台旁）
    3. 分類子區（category → subzone 映射）
    """
    # 壁掛式道具：專用牆面放置邏輯
    if _is_wall_mount(prop):
        pos = _find_wall_position(prop, zone, occupied, venue)
        if pos:
            return pos

    # 道具名稱強制子區覆蓋
    override = _prop_subzone_override(prop, subzones)
    target_subzones = override if override is not None else subzones

    for sz in target_subzones:
        sz_zone = Zone(
            ip=zone.ip,
            x_cm=sz.x_cm,
            y_cm=sz.y_cm,
            width_cm=sz.width_cm,
            depth_cm=sz.depth_cm,
            color=zone.color,
        )
        # 中央島台依動線 island_mode 決定排列方式
        if sz.sz_type == SubZoneType.CENTER_ISLAND:
            sz_mode = "staggered"  # 預設錯落
        else:
            sz_mode = layout_mode
        position = _find_position(
            prop, sz_zone, rule, occupied, venue, sz_mode, aisle_width_cm,
        )
        if position:
            return position
    # Fallback：在整個 zone 中嘗試
    return _find_position(prop, zone, rule, occupied, venue, layout_mode, aisle_width_cm)


def _filter_props_for_event(props: list[Prop],
                            ips_in_use: list[str],
                            combo: ComboConfig | None = None,
                            venue_area_m2: float = 0) -> list[Prop]:
    """篩選本次活動適用的道具，根據組合選擇和品牌數展開。

    三層過濾（參考駁二/松菸/夢時代實際案例）：
    Layer 1 — 排除不該放的（後勤/輕食/微型裝飾/純結構件）
    Layer 2 — 根據 combo_config 決定哪些設備類型要放
    Layer 3 — 展示道具按品牌數比例
    """
    if combo is None:
        combo = ComboConfig()
    n_brands = max(1, len(ips_in_use))

    # 面積係數（從 15 案例歸納：平均道具密度 0.1-0.15 件/m²）
    # 基準：100m² = 1 組標準配置
    # 修正：案例實際密度遠低於原始設定，降低倍數
    area_units = max(1, int(venue_area_m2 / 150)) if venue_area_m2 > 0 else 1
    scale = max(n_brands, min(area_units, 4))  # 最多 4 倍（原 6 倍過多）

    # Layer 1: 排除的道具（E2E 測試歸納：這些道具不應自動放置到地面）
    _SKIP_NAMES = {
        # 監控/通訊/收銀後勤設備
        "小米攝影機(2K)", "無線對講機", "小米WIFI分享器",
        "SOPLINE發票機", "iPad 2022 wifi(黑)",
        # 牆面結構件（非獨立道具）
        "木框-日字框", "木框-目字框", "鋁擠",
        # 裝飾小物（不獨立擺地上，案例從未使用）
        "彩球 藍", "彩球 粉", "彩球 膚", "彩球 藍綠", "彩球 紅", "彩球 黃",
        "木箱 A (80×35×25)", "木箱 B (60×60×60)", "木箱 C (45×45×45)",
        "泡沫假石頭 L(60cm)", "泡沫假石頭 M(50cm)", "泡沫假石頭 S(40cm)",
        "壓克力罩", "壓克力罩(大)", "壓克力罩(小)",
        "塑膠方凳",
        # 非展場道具
        "購物車(橘×1紅×2)", "購物車(粉×1紅×1)",
        "冰箱", "臥式冷凍庫", "雞蛋糕機器(嚕嚕米)", "雞蛋糕機器(便便燒)",
        "MOOMIN鬆餅機", "帳篷 150cm", "帳篷 120cm", "餐車",
        # 展示配件（放在道具上面，不獨立佔地）
        "展台", "展台(大)", "展台(小)",
    }

    # Layer 2 & 3: 根據 combo_config 計算數量限制
    # 收銀台數量：共用=1組，獨立=每品牌1組
    n_checkout = 1 if combo.checkout_mode == "shared" else n_brands
    # 品牌分界：多品牌自動啟用
    if n_brands > 1:
        combo.brand_boundary = True

    _LIMITS: dict[str, int] = {}

    # ── 收銀組合 ──
    if combo.checkout:
        _LIMITS.update({
            "150cm櫃檯(IBM桌)": n_checkout,
            "200cm櫃檯 A": 1 if n_checkout > 1 else 0,
            "200cm櫃檯 B": 0,
            "120cm櫃檯": 1 if n_checkout > 2 else 0,
            "摺疊桌 120cm": n_checkout,         # L型短邊
            "摺疊桌 180cm (D60)": n_checkout * 2,  # L型長邊
            "八格櫃": n_checkout * 2,            # 收銀台後方
            "四格櫃": n_checkout,
        })
    else:
        for name in ("150cm櫃檯(IBM桌)", "200cm櫃檯 A", "200cm櫃檯 B",
                      "120cm櫃檯", "摺疊桌 120cm", "摺疊桌 180cm (D60)"):
            _LIMITS[name] = 0

    # ── 扭蛋組合 ──
    if combo.gacha:
        _LIMITS.update({
            "大扭蛋機": n_brands,
            "新-大扭蛋機": n_brands,
            "大扭蛋獎項櫃(右)": n_brands,
            "兌幣機": max(1, n_brands // 2),
        })
    else:
        for name in ("大扭蛋機", "新-大扭蛋機", "大扭蛋獎項櫃(右)", "兌幣機"):
            _LIMITS[name] = 0

    if combo.small_gacha:
        _LIMITS.update({
            "小扭蛋機(上+下一台)": n_brands * 3,
            "新小扭蛋機": n_brands,
        })
    else:
        _LIMITS["小扭蛋機(上+下一台)"] = 0
        _LIMITS["新小扭蛋機"] = 0

    # ── 拍貼體驗區 ──
    if combo.photo_booth:
        _LIMITS.update({
            "鐵殼拍貼機": n_brands,
            "木作拍貼機": 0,            # 跟鐵殼擇一
            "操作台俯拍拍貼機": 1,
            "穿衣鏡": n_brands,
        })
    else:
        for name in ("鐵殼拍貼機", "木作拍貼機", "操作台俯拍拍貼機"):
            _LIMITS[name] = 0
        _LIMITS["穿衣鏡"] = 1  # 至少保留 1 面

    # ── 沿牆商品牆（從 15 案例歸納的實際使用量）──
    # 案例密度：壁櫃 max 6 / 駁二 1160m², 木層架-高 max 25 / 駁二
    # 修正：乘數從 scale*3 降到 scale*1，更貼近實際
    if combo.wall_shelves:
        _LIMITS.update({
            "壁櫃 H200 (3米規格)": scale * 2,       # 原 scale*3，案例 max 6
            "壁櫃 H240 (2.4米規格)": scale,          # 原 scale*2
            "壁櫃 H300 (2米規格)": max(1, scale // 2),  # 原 scale
            "華山新壁櫃 H130": scale,
            "華山新壁櫃 H200": scale,
            "木層架-高 (H180)": scale * 4,           # 原 scale*5，案例 max 25
            "木層架-矮 A (H150)": scale * 2,         # 原 scale*3
            "木層架-矮 B (H126)": 0,                 # 案例從未使用此型號
            "白鐵架(小)": scale,                      # 原 scale*2，案例 max 3
            "白鐵架(大)": max(1, scale // 2),         # 原 scale
            "洞洞板": n_checkout * 2 + scale,         # 原 +scale*2
        })
    else:
        for name in ("壁櫃 H200 (3米規格)", "壁櫃 H240 (2.4米規格)",
                      "壁櫃 H300 (2米規格)", "木層架-高 (H180)",
                      "木層架-矮 A (H150)", "木層架-矮 B (H126)"):
            _LIMITS[name] = 0

    # ── 中央島台（從案例歸納：流水台 max 15/駁二, 網格層板 max 10）──
    if combo.center_island:
        _LIMITS.update({
            "流水台": scale * 2,            # 原 scale*3，案例 max 15
            "新-流水台": 1,
            "網格層板台": scale,              # 原 scale*2，案例 max 10
        })
    else:
        for name in ("流水台", "新-流水台", "網格層板台"):
            _LIMITS[name] = 0

    # ── 入口地標 ──
    if not combo.entrance_landmark:
        # FRP 和裝飾由 IP 匹配自然帶入，但可以排除燈殼字/廣告機
        _LIMITS["廣告機"] = 0
    else:
        _LIMITS["廣告機"] = n_brands

    # ── FRP 打卡點（按面積配置，從15個案例歸納，平均佔地7.3%）──
    # <125m² 小型快閃不放 FRP（以商品銷售為主，參考我適綜合案例）
    # 50-200m²: 3-5個 | 200-500m²: 5-8個 | >500m²: 8-15個
    if not combo.frp_photo_spots or venue_area_m2 < 125:
        _SKIP_NAMES.update({
            "BB吐司氣球", "BB吐司氣球底座", "miffy夜燈",
            "姆明房子", "溜溜們划船(5隻)", "美寶", "莫蘭",
        })
        _LIMITS["木頭圍欄"] = 0
        _frp_max = 0
    else:
        # FRP 按面積限制總數（大絨毛系列 qty=3 會展開過多）
        if venue_area_m2 > 500:
            max_frp = 15
            _LIMITS["木頭圍欄"] = 4
        elif venue_area_m2 > 200:
            max_frp = 8
            _LIMITS["木頭圍欄"] = 3
        elif venue_area_m2 > 50:
            max_frp = 5
            _LIMITS["木頭圍欄"] = 2
        else:
            max_frp = 2
            _LIMITS["木頭圍欄"] = 1
        # 大絨毛系列每種只放 1 個（不需要 3 個一樣的）
        for gname in ("大絨毛-pappa", "大絨毛-mamma", "大絨毛-moomin",
                       "大絨毛-歌妮", "大絨毛-小美", "大絨毛-史力奇",
                       "大絨毛-溜溜", "大絨毛-墨蘭", "大絨毛-史丁奇",
                       "大絨毛-大耳", "大絨毛-美寶", "大絨毛-大溜溜"):
            _LIMITS[gname] = 1
        _frp_max = max_frp  # 用於後續總數限制

    # ── DIY 體驗區 ──
    if combo.diy_zone:
        _LIMITS.update({
            "DIY手機殼機": min(n_brands, 2),
            "小桌椅": 1,
        })
    else:
        _LIMITS["DIY手機殼機"] = 0

    # ── 互動投影區 ──
    if not combo.projection_zone:
        for name in ("投影機(米飛互動)", "投影布幕(米飛互動)", "互動投影設備"):
            _LIMITS[name] = 0

    # 通用限制（不受 combo 控制）
    _LIMITS.update({
        "摺疊桌 140cm": 0,
        "摺疊桌 180cm (D90)": 0,
        "IKEA吧台方桌": 0,
        "IKEA 80cm圓桌": 1,
        "IKEA白桌": 0,
        "IKEA木桌 140cm": 0,
        "IKEA木桌 200cm": 0,
        "IKEA層架 大(81cm)": n_brands,
        "IKEA層架 小(40cm)": 0,
        "中格櫃": n_checkout,
        # 景觀道具上限（案例 max 6 / 駁二 1160m²）
        "大樹木作": min(scale, 4),
    })

    count_tracker: dict[str, int] = {}
    result = []

    for p in props:
        if p.name in _SKIP_NAMES:
            continue
        if p.function_tag in ("監控設備", "通訊設備", "收銀設備"):
            continue
        if (p.width_cm > 0 and p.width_cm < 25
                and p.depth_cm > 0 and p.depth_cm < 25
                and "機" not in p.name):
            continue

        affinity = p.ip_affinity.strip()
        if affinity != "通用" and not any(ip in affinity.lower() for ip in ips_in_use):
            continue

        limit = _LIMITS.get(p.name)
        if limit is not None:
            current = count_tracker.get(p.name, 0)
            remaining = limit - current
            if remaining <= 0:
                continue
            qty = min(remaining, max(1, p.quantity))
            count_tracker[p.name] = current + qty
        else:
            qty = max(1, p.quantity)

        for _ in range(qty):
            result.append(Prop(
                prop_id=p.prop_id, name=p.name,
                category_name=p.category_name,
                width_cm=p.width_cm, depth_cm=p.depth_cm,
                height_cm=p.height_cm,
                function_tag=p.function_tag,
                needs_power=p.needs_power,
                ip_affinity=p.ip_affinity,
                status=p.status, quantity=1,
                availability=p.availability,
            ))

    # FRP 總數上限（避免大絨毛等系列展開後太多）
    if combo.frp_photo_spots and venue_area_m2 >= 125:
        frp_in_result = [p for p in result if p.category_name == "FRP"]
        if len(frp_in_result) > _frp_max:
            frp_to_remove = set(id(p) for p in frp_in_result[_frp_max:])
            result = [p for p in result if id(p) not in frp_to_remove]

    # ── Layer 4: 目標密度總量上限 ──
    # 道具不是用來填滿空間的，是用來創造走廊和停留點的。
    # 從 15 案例歸納的目標密度：
    #   大場地(300m2+): 0.15 件/m2
    #   中場地(130-300m2): 0.25 件/m2
    #   小場地(50-130m2): 0.45 件/m2
    #   微型(<50m2): 0.80 件/m2
    if venue_area_m2 > 0:
        if venue_area_m2 >= 300:
            target_density = 0.15
        elif venue_area_m2 >= 130:
            target_density = 0.25
        elif venue_area_m2 >= 50:
            target_density = 0.45
        else:
            target_density = 0.80
        max_total = max(int(venue_area_m2 * target_density), 10)
        if len(result) > max_total:
            _PRIORITY_KEYWORDS = ("互動機台", "收銀", "商品陳列", "商品展示",
                                  "壁面結構", "壁欄", "中島", "展示架")
            essential = [p for p in result
                         if any(kw in p.function_tag for kw in _PRIORITY_KEYWORDS)
                         or any(kw in p.name for kw in ("機", "櫃檯", "扭蛋", "拍貼",
                                                        "摺疊桌", "八格櫃", "四格櫃"))]
            others = [p for p in result if p not in essential]
            trimmed = essential + others[:max(0, max_total - len(essential))]
            print(f"   密度控制：{len(result)} -> {len(trimmed)} 件"
                  f"（目標 {target_density} 件/m2, 上限 {max_total}）")
            result = trimmed

    return result


def _categorize_and_sort(
    props: list[Prop],
) -> list[tuple[Prop, PropCategory]]:
    """將道具分類並依放置優先級排序。"""
    result = []
    for p in props:
        cat = categorize_prop(p.function_tag)
        if cat:
            result.append((p, cat))
    priority_map = {r.category: r.priority for r in rules_by_priority()}
    result.sort(key=lambda x: priority_map.get(x[1], 99))
    return result


def _pick_zone(
    prop: Prop,
    zones: list[Zone],
    ips_in_use: list[str],
    rr_index: int,
    zone_counter: dict[str, int],
) -> tuple[Zone | None, int]:
    """為道具選擇最適合的分區。

    Phase 3 改進：通用道具 round-robin 分配，確保各 zone 平均使用。
    """
    if not zones:
        return None, rr_index

    affinity = prop.ip_affinity.strip().lower()

    # 品牌專屬道具 → 對應 zone
    if affinity != "通用":
        for z in zones:
            if z.ip.lower() in affinity:
                return z, rr_index

    # 通用道具 → pick zone with fewest placed props for balance
    min_count = min(zone_counter.get(z.ip, 0) for z in zones)
    least_filled = [z for z in zones if zone_counter.get(z.ip, 0) == min_count]
    chosen = least_filled[rr_index % len(least_filled)]
    return chosen, rr_index + 1


def _place_checkout_at_boundary(
    prop: Prop,
    zones: list[Zone],
    occupied: list[Polygon],
    venue: Venue,
) -> tuple[float, float, bool] | None:
    """將櫃檯放在品牌交界處（共用櫃檯概念）。

    策略：在 zone 間的主通道中心位置（深度方向的中段）放置。
    如果 3+ 品牌，優先放在所有 zone 交界的中心點。
    """
    if len(zones) < 2:
        # 只有一個 zone 時放在 zone 中心偏後
        z = zones[0] if zones else None
        if not z:
            return None
        candidates = [
            (z.x_cm + z.width_cm / 2 - prop.width_cm / 2,
             z.y_cm + z.depth_cm * 0.6),
        ]
    else:
        # 找所有 zone 間的交界 x 座標
        boundaries_x: list[float] = []
        for i in range(len(zones) - 1):
            bx = zones[i].x_cm + zones[i].width_cm + MAIN_AISLE_CM / 2
            boundaries_x.append(bx)

        # 深度方向放在中段
        mid_y = zones[0].y_cm + zones[0].depth_cm * 0.5

        candidates = []
        # 如果 3+ zones，優先中間那個交界
        if len(boundaries_x) >= 2:
            center_bx = boundaries_x[len(boundaries_x) // 2]
            candidates.append((center_bx - prop.width_cm / 2, mid_y))
        # 所有交界都試
        for bx in boundaries_x:
            candidates.append((bx - prop.width_cm / 2, mid_y))
            # 也嘗試偏上/偏下
            candidates.append((bx - prop.width_cm / 2, mid_y - prop.depth_cm))
            candidates.append((bx - prop.width_cm / 2, mid_y + prop.depth_cm))

    w = prop.width_cm if prop.width_cm > 0 else 60
    d = prop.depth_cm if prop.depth_cm > 0 else 60

    for rotated in (False, True):
        pw = d if rotated else w
        pd = w if rotated else d
        if pw <= 0 or pd <= 0:
            continue
        for cx, cy in candidates:
            if cx < 0 or cy < 0:
                continue
            if cx + pw > venue.width_cm or cy + pd > venue.depth_cm:
                continue
            prop_box = box(cx, cy, cx + pw, cy + pd)
            collision = False
            for occ in occupied:
                if prop_box.intersects(occ):
                    collision = True
                    break
            if not collision:
                return (cx, cy, rotated)
    return None


def _find_position(
    prop: Prop,
    zone: Zone,
    rule,
    occupied: list[Polygon],
    venue: Venue,
    layout_mode: str = "grid",
    aisle_width_cm: float = DEFAULT_AISLE_CM,
) -> tuple[float, float, bool] | None:
    """在分區內找到合適的放置位置。"""
    w = prop.width_cm if prop.width_cm > 0 else 60
    d = prop.depth_cm if prop.depth_cm > 0 else 60

    for rotated in (False, True):
        pw = d if rotated else w
        pd = w if rotated else d
        if pw <= 0 or pd <= 0:
            continue
        candidates = _generate_candidates(
            zone, rule, pw, pd, venue, layout_mode, aisle_width_cm,
        )
        for cx, cy in candidates:
            if cx < 0 or cy < 0:
                continue
            if cx + pw > venue.width_cm or cy + pd > venue.depth_cm:
                continue
            # Allow slight overflow into zone margin for tight fits
            if cx < zone.x_cm - 10 or cx + pw > zone.x_cm + zone.width_cm + 10:
                continue
            prop_box = box(cx, cy, cx + pw, cy + pd)
            collision = False
            for occ in occupied:
                if prop_box.intersects(occ):
                    collision = True
                    break
            if not collision:
                return (cx, cy, rotated)
    return None


def _compute_row_positions(
    zone_start: float,
    zone_span: float,
    prop_depth: float,
    aisle_width: float,
) -> list[float]:
    """計算陳列排的 Y 座標列表。

    排列結構：
      zone_start → [row0] → aisle → [row1] → aisle → [row2] → ...
    每排佔 prop_depth，排間留 aisle_width 走道。
    """
    rows: list[float] = []
    y = zone_start
    while y + prop_depth <= zone_start + zone_span + 0.1:
        rows.append(y)
        y += prop_depth + aisle_width
    if not rows:
        rows.append(zone_start)
    return rows


def _generate_candidates(
    zone: Zone,
    rule,
    prop_w: float,
    prop_d: float,
    venue: Venue,
    layout_mode: str = "grid",
    aisle_width_cm: float = DEFAULT_AISLE_CM,
) -> list[tuple[float, float]]:
    """依佈局模式生成候選位置列表（排+走道結構）。

    核心改進：
    - 同排道具以 SIDE_GAP_CM (15cm) 緊密排列
    - 排與排之間保留 aisle_width_cm 走道
    - 三種模式共用排結構，差異在排內掃描方向
    """
    candidates: list[tuple[float, float]] = []
    zx, zy = zone.x_cm, zone.y_cm
    zw, zd = zone.width_cm, zone.depth_cm
    side_step = prop_w + SIDE_GAP_CM  # 同排水平步進

    if layout_mode == "loop":
        # 迴圈型：沿邊緣 → 中心螺旋，每圈間留走道
        ring_step = max(prop_w, prop_d) + aisle_width_cm
        layer = 0
        while True:
            inset = layer * ring_step
            lx = zx + inset
            ly = zy + inset
            lw = zw - 2 * inset
            ld = zd - 2 * inset
            if lw < prop_w or ld < prop_d:
                break
            # Top edge（左→右）
            for x in _frange(lx, lx + lw - prop_w, side_step):
                candidates.append((x, ly))
            # Right edge（上→下）
            for y in _frange(ly + prop_d + SIDE_GAP_CM, ly + ld - prop_d, prop_d + SIDE_GAP_CM):
                candidates.append((lx + lw - prop_w, y))
            # Bottom edge（右→左）
            for x in _frange(lx + lw - prop_w, lx, -side_step):
                candidates.append((x, ly + ld - prop_d))
            # Left edge（下→上）
            for y in _frange(ly + ld - prop_d, ly + prop_d + SIDE_GAP_CM, -(prop_d + SIDE_GAP_CM)):
                candidates.append((lx, y))
            layer += 1

    elif layout_mode == "staggered":
        # 錯落型中島佈局：
        #   - 每個島台四周都留品牌內走道（130cm），可繞行觀看
        #   - 排與排交錯偏移 40%，形成錯落感
        #   - 從場地中央向外擴展
        island_gap = max(aisle_width_cm, 130)  # 品牌內走道 130cm+
        island_step = prop_w + island_gap       # 水平步進

        rows_y = _compute_row_positions(zy, zd, prop_d, island_gap)
        if rows_y:
            mid_idx = len(rows_y) // 2
            ordered_rows: list[tuple[int, float]] = [(mid_idx, rows_y[mid_idx])]
            for offset in range(1, len(rows_y)):
                if mid_idx + offset < len(rows_y):
                    ordered_rows.append((mid_idx + offset, rows_y[mid_idx + offset]))
                if mid_idx - offset >= 0:
                    ordered_rows.append((mid_idx - offset, rows_y[mid_idx - offset]))

            stagger_offset = island_step * 0.4
            for i, (row_idx, ry) in enumerate(ordered_rows):
                x_start = zx + (stagger_offset if row_idx % 2 == 1 else 0)
                for x in _frange(x_start, zx + zw - prop_w, island_step):
                    candidates.append((x, ry))

    elif layout_mode == "serpentine":
        # S 型：明確的陳列排 + 走道，奇數排左→右，偶數排右→左
        rows_y = _compute_row_positions(zy, zd, prop_d, aisle_width_cm)
        for i, ry in enumerate(rows_y):
            if i % 2 == 0:
                for x in _frange(zx, zx + zw - prop_w, side_step):
                    candidates.append((x, ry))
            else:
                for x in _frange(zx + zw - prop_w, zx, -side_step):
                    candidates.append((x, ry))

    else:
        # grid 模式：優先位置 + 排結構網格填充
        preferred = rule.preferred_positions

        # 入口附近（高優先）
        if Position.NEAR_ENTRANCE in preferred:
            for ent in venue.entrances:
                wall = ent.get("wall", "south")
                offset = ent.get("offset_cm", 0)
                ew = ent.get("width_cm", 200)
                if wall in ("south", "north"):
                    base_y = zy if wall == "north" else zy + zd - prop_d
                    for dx in _frange(-100, ew + 200, side_step):
                        cx = offset + dx
                        if zx <= cx <= zx + zw - prop_w:
                            candidates.append((cx, base_y))

        # 入口對面（吸引人流）
        if Position.OPPOSITE_ENTRANCE in preferred:
            for ent in venue.entrances:
                wall = ent.get("wall", "south")
                offset = ent.get("offset_cm", 0)
                ew = ent.get("width_cm", 200)
                ent_center = offset + ew / 2
                if wall == "south":
                    cx = max(zx, min(ent_center - prop_w / 2, zx + zw - prop_w))
                    candidates.append((cx, zy))
                elif wall == "north":
                    cx = max(zx, min(ent_center - prop_w / 2, zx + zw - prop_w))
                    candidates.append((cx, zy + zd - prop_d))

        # 沿牆面放置（靠牆層架緊密排列）
        if rule.along_wall or Position.ALONG_WALL in preferred:
            for x in _frange(zx, zx + zw - prop_w, side_step):
                candidates.append((x, zy))                    # top wall
                candidates.append((x, zy + zd - prop_d))      # bottom wall
            for y in _frange(zy, zy + zd - prop_d, prop_d + SIDE_GAP_CM):
                candidates.append((zx, y))                    # left wall
                candidates.append((zx + zw - prop_w, y))      # right wall

        # 排結構網格填充（走道間距由排位置保證）
        rows_y = _compute_row_positions(zy, zd, prop_d, aisle_width_cm)
        for ry in rows_y:
            for x in _frange(zx, zx + zw - prop_w, side_step):
                candidates.append((x, ry))

    return candidates


def _frange(start: float, stop: float, step: float) -> list[float]:
    """浮點數 range（支援正負 step）。"""
    result = []
    val = start
    if step > 0:
        while val <= stop:
            result.append(val)
            val += step
    elif step < 0:
        while val >= stop:
            result.append(val)
            val += step
    return result


# ── SVG 輸出 ─────────────────────────────────────────────


def render_svg(
    venue: Venue,
    zones: list[Zone],
    placed: list[PlacedProp],
    output_path: Path,
    scale: float = 0.1,
    flow_path: FlowPath | None = None,
) -> Path:
    """輸出 SVG 平面圖。flow_path 為動線路徑（可選）。"""
    svg_w = venue.width_cm * scale + 60
    svg_h = venue.depth_cm * scale + 80
    dwg = svgwrite.Drawing(
        str(output_path),
        size=(f"{svg_w}px", f"{svg_h}px"),
        viewBox=f"0 0 {svg_w} {svg_h}",
    )
    ox, oy = 30, 50

    # 標題
    dwg.add(dwg.text(
        f"{venue.name} — 自動排版",
        insert=(ox, 25), font_size="14px",
        font_family="sans-serif", font_weight="bold",
    ))
    dwg.add(dwg.text(
        f"{venue.width_cm/100:.1f}m × {venue.depth_cm/100:.1f}m"
        f"（{venue.width_cm * venue.depth_cm / 10000:.0f} m²）",
        insert=(ox, 42), font_size="10px",
        font_family="sans-serif", fill="#666",
    ))

    # 場地外框
    dwg.add(dwg.rect(
        insert=(ox, oy),
        size=(venue.width_cm * scale, venue.depth_cm * scale),
        fill="white", stroke="black", stroke_width=2,
    ))

    # IP 分區底色
    for zone in zones:
        dwg.add(dwg.rect(
            insert=(ox + zone.x_cm * scale, oy + zone.y_cm * scale),
            size=(zone.width_cm * scale, zone.depth_cm * scale),
            fill=zone.color, fill_opacity=0.3,
            stroke="#999", stroke_width=0.5, stroke_dasharray="4,2",
        ))
        dwg.add(dwg.text(
            zone.ip,
            insert=(ox + zone.x_cm * scale + 5, oy + zone.y_cm * scale + 14),
            font_size="11px", font_family="sans-serif",
            fill="#333", font_weight="bold",
        ))

    # 功能子區底色
    for zone in zones:
        for sz in compute_subzones(zone, venue):
            fill_c, stroke_c = _SUBZONE_COLORS.get(
                sz.sz_type, ("#F5F5F5", "#999"))
            label = _SUBZONE_LABELS.get(sz.sz_type, "")
            dwg.add(dwg.rect(
                insert=(ox + sz.x_cm * scale, oy + sz.y_cm * scale),
                size=(sz.width_cm * scale, sz.depth_cm * scale),
                fill=fill_c, fill_opacity=0.25,
                stroke=stroke_c, stroke_width=0.5,
                stroke_dasharray="2,2",
            ))
            # 子區標籤
            lx = ox + sz.x_cm * scale + 3
            ly = oy + sz.y_cm * scale + 10
            if sz.width_cm * scale > 15 and sz.depth_cm * scale > 8:
                dwg.add(dwg.text(
                    label,
                    insert=(lx, ly),
                    font_size="7px", font_family="sans-serif",
                    fill=stroke_c, fill_opacity=0.6,
                ))

    # 障礙物
    for obs in venue.obstacles:
        if obs.get("type") == "column":
            dwg.add(dwg.rect(
                insert=(ox + obs["x_cm"] * scale, oy + obs["y_cm"] * scale),
                size=(obs["width_cm"] * scale, obs["depth_cm"] * scale),
                fill="#333", stroke="black", stroke_width=1,
            ))

    # 入口
    for ent in venue.entrances:
        wall = ent.get("wall", "south")
        ew = ent.get("width_cm", 200) * scale
        eo = ent.get("offset_cm", 0) * scale
        if wall == "south":
            ex, ey = ox + eo, oy + venue.depth_cm * scale - 2
        elif wall == "west":
            ex, ey = ox - 2, oy + eo
        elif wall == "north":
            ex, ey = ox + eo, oy - 2
        else:
            ex, ey = ox + venue.width_cm * scale - 2, oy + eo
        dwg.add(dwg.rect(
            insert=(ex, ey),
            size=(ew if wall in ("north", "south") else 4,
                  4 if wall in ("north", "south") else ew),
            fill="#4CAF50",
        ))
        dwg.add(dwg.text(
            ent.get("label", "入口"),
            insert=(ex + 2, ey - 3),
            font_size="8px", font_family="sans-serif", fill="#4CAF50",
        ))

    # 動線路徑（箭頭+走道帶+寬度標註）
    if flow_path is None:
        flow_path = compute_flow_path(venue, zones)

    # SVG arrow marker definition
    marker = dwg.marker(
        insert=(6, 3), size=(8, 6), orient="auto",
        markerUnits="strokeWidth",
    )
    marker.add(dwg.path(d="M0,0 L0,6 L8,3 z", fill="#66BB6A"))
    dwg.defs.add(marker)

    _GRADE_COLORS: dict[str, str] = {
        "entrance": "#E8F5E9",    # 淡綠
        "focal": "#FFF3E0",       # 淡橘
        "main": "#E3F2FD",        # 淡藍
        "secondary": "#F3E5F5",   # 淡紫
        "perimeter": "#FAFAFA",   # 淡灰
    }
    _GRADE_STROKE: dict[str, str] = {
        "entrance": "#43A047",
        "focal": "#EF6C00",
        "main": "#1976D2",
        "secondary": "#7B1FA2",
        "perimeter": "#9E9E9E",
    }

    for seg in flow_path.segments:
        sx1 = ox + seg.x1 * scale
        sy1 = oy + seg.y1 * scale
        sx2 = ox + seg.x2 * scale
        sy2 = oy + seg.y2 * scale

        grade_key = seg.grade.value
        fill_c = _GRADE_COLORS.get(grade_key, "#F5F5F5")
        stroke_c = _GRADE_STROKE.get(grade_key, "#999")
        half_w = (seg.width_cm * scale) / 2

        # 走道帶狀區域（半透明矩形）
        dx = sx2 - sx1
        dy = sy2 - sy1
        length = math.sqrt(dx * dx + dy * dy)
        if length < 1:
            continue

        is_horizontal = abs(dx) > abs(dy)
        if is_horizontal:
            rx = min(sx1, sx2)
            ry = min(sy1, sy2) - half_w
            rw = abs(dx)
            rh = half_w * 2
        else:
            rx = min(sx1, sx2) - half_w
            ry = min(sy1, sy2)
            rw = half_w * 2
            rh = abs(dy)

        dwg.add(dwg.rect(
            insert=(rx, ry), size=(rw, rh),
            fill=fill_c, fill_opacity=0.4,
            stroke=stroke_c, stroke_width=0.5,
            stroke_dasharray="3,2",
        ))

        # 箭頭線（中心線）
        line = dwg.line(
            start=(sx1, sy1), end=(sx2, sy2),
            stroke=stroke_c, stroke_width=1.2,
            stroke_opacity=0.6,
        )
        line["marker-end"] = marker.get_funciri()
        dwg.add(line)

        # 走道寬度標註
        if seg.label:
            label_x = (sx1 + sx2) / 2
            label_y = (sy1 + sy2) / 2
            # 偏移標註避免蓋住箭頭
            if is_horizontal:
                label_y -= half_w + 4
            else:
                label_x += half_w + 2
            dwg.add(dwg.text(
                f"{seg.label}cm",
                insert=(label_x, label_y),
                font_size="6px", font_family="sans-serif",
                fill=stroke_c, font_weight="bold",
                text_anchor="middle",
            ))

    # 道具
    for pp in placed:
        pw = pp.prop.depth_cm if pp.rotated else pp.prop.width_cm
        pd = pp.prop.width_cm if pp.rotated else pp.prop.depth_cm
        pw = pw if pw > 0 else 60
        pd = pd if pd > 0 else 60

        # 根據可用性設定顏色
        if pp.prop.availability == PropAvailability.NOT_FOUND:
            # ❌ 不存在 → 紅色警示
            fill_c = "#FFCDD2"
            stroke_c = "#D32F2F"
            stroke_w = 2.5
            dash = "6,3"
        elif pp.prop.availability == PropAvailability.UNAVAILABLE:
            # ⚠️ 不可用 → 黃色警示
            fill_c = "#FFF9C4"
            stroke_c = "#F9A825"
            stroke_w = 2.5
            dash = "6,3"
        elif pp.prop.needs_power:
            fill_c = "#FFCDD2"
            stroke_c = "#E53935"
            stroke_w = 1
            dash = None
        else:
            fill_c = "#BBDEFB"
            stroke_c = "#1565C0"
            stroke_w = 1
            dash = None

        rect_attrs: dict = dict(
            insert=(ox + pp.x_cm * scale, oy + pp.y_cm * scale),
            size=(pw * scale, pd * scale),
            fill=fill_c, fill_opacity=0.7,
            stroke=stroke_c, stroke_width=stroke_w,
        )
        if dash:
            rect_attrs["stroke_dasharray"] = dash
        dwg.add(dwg.rect(**rect_attrs))

        fs = max(4, min(8, pw * scale * 0.3))
        # 不可用/不存在的道具名稱用警示色
        text_color = "#333"
        if pp.prop.availability == PropAvailability.NOT_FOUND:
            text_color = "#D32F2F"
        elif pp.prop.availability == PropAvailability.UNAVAILABLE:
            text_color = "#E65100"
        dwg.add(dwg.text(
            pp.prop.name[:6],
            insert=(ox + pp.x_cm * scale + 2, oy + pp.y_cm * scale + fs + 1),
            font_size=f"{fs}px", font_family="sans-serif", fill=text_color,
        ))

    # 圖例
    ly = oy + venue.depth_cm * scale + 15
    for i, (color, stroke, label) in enumerate([
        ("#BBDEFB", "#1565C0", "一般道具"),
        ("#FFCDD2", "#E53935", "需電道具"),
        ("#FFF9C4", "#F9A825", "⚠ 不可用"),
        ("#FFCDD2", "#D32F2F", "❌ 不存在"),
        ("#333", "#000", "柱/障礙物"),
        ("#4CAF50", "#4CAF50", "入口"),
        ("#E8F5E9", "#43A047", "入口走道"),
        ("#E3F2FD", "#1976D2", "主走道"),
        ("#F3E5F5", "#7B1FA2", "次走道"),
    ]):
        lx = ox + i * 80
        dwg.add(dwg.rect(insert=(lx, ly), size=(10, 10),
                          fill=color, stroke=stroke, stroke_width=1))
        dwg.add(dwg.text(label, insert=(lx + 14, ly + 9),
                          font_size="8px", font_family="sans-serif"))

    dwg.save()
    return output_path


# ── CLI 入口 ─────────────────────────────────────────────


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="IAM 快閃店 2D 佈局引擎")
    parser.add_argument("--venue", type=Path, default=None, help="場地 JSON")
    parser.add_argument(
        "--case", type=Path, default=None,
        help="參考歷史案例 JSON（套用該案例的佈局模式和走道寬度）",
    )
    parser.add_argument(
        "--layout", type=Path, default=None,
        help="精準佈局 JSON（直接使用精確座標放置道具）",
    )
    parser.add_argument(
        "--no-fill", action="store_true",
        help="精準佈局模式下不自動填補空白區域",
    )
    parser.add_argument(
        "--auto", action="store_true",
        help="自動找最相似的歷史案例進行復刻（需搭配 --venue）",
    )
    parser.add_argument(
        "--props", type=Path,
        default=Path(__file__).parent.parent / "道具清單-5大維度.csv",
        help="道具 CSV",
    )
    parser.add_argument("--output", type=Path, default=None, help="輸出 SVG 路徑")
    parser.add_argument("--ips", nargs="*", default=None, help="IP 列表")
    parser.add_argument(
        "--aisle", type=float, default=None,
        help="走道寬度 cm（建議 120-150，不硬性限制）",
    )
    parser.add_argument(
        "--list-cases", action="store_true",
        help="列出所有可用的歷史案例",
    )
    parser.add_argument(
        "--strategy", type=str, default="standalone_venue",
        choices=["department_store", "standalone_venue"],
        help="營運策略：department_store（百貨模式）或 standalone_venue（獨立展場模式）",
    )
    args = parser.parse_args()

    cases_dir = Path(__file__).parent / "cases"

    # 列出可用案例
    if args.list_cases:
        print("═══ 可用歷史案例 ═══")
        for c in list_cases(cases_dir):
            area = (c.venue_width_cm * c.venue_depth_cm) / 10000
            brands = " × ".join(c.brands) if c.brands else "—"
            print(f"  {c.case_id}")
            print(f"    {c.event_name}")
            print(f"    品牌：{brands} | 模式：{c.layout_mode} | 走道：{c.aisle_width_cm}cm | 面積：{area:.0f}m²")
            print(f"    道具：{len(c.props_used)} 項")
            print()
        return

    # 自動匹配模式
    if args.auto:
        if not args.venue:
            parser.error("--auto 需搭配 --venue")
            return

        venue = load_venue(args.venue)
        print(f"載入場地：{venue.name}（{venue.width_cm/100:.0f}m x {venue.depth_cm/100:.0f}m）")

        n_brands = len(args.ips) if args.ips else len(venue.ip_zones)
        print(f"\n🔍 搜尋最相似的歷史案例（品牌數={n_brands}）...")
        result = find_best_layout(venue, cases_dir, n_brands, verbose=True)

        if not result:
            print("❌ 找不到合適的歷史案例")
            return

        best_path, best_score = result
        print(f"\n✅ 最佳匹配：{best_path.name}（相似度 {best_score:.3f}）")

        layout_data = load_layout_json(best_path)
        props = load_props(args.props, include_all=True)
        print(f"載入道具：{len(props)} 筆（含不可用）")

        zones = compute_zones(venue)
        placed = layout_from_layout_json(
            layout_data, venue, props,
            fill_gaps=not args.no_fill,
        )

    # 精準佈局模式
    elif args.layout:
        layout_data = load_layout_json(args.layout)

        if args.venue:
            venue = load_venue(args.venue)
        else:
            venue_dir = Path(__file__).parent / "venues"
            # 嘗試從 layout case_id 找場地
            class _FakeCase:
                case_id = layout_data.case_id
            venue_path = _find_venue_for_case(_FakeCase(), venue_dir)
            if venue_path:
                venue = load_venue(venue_path)
            else:
                print(f"❌ 找不到 {layout_data.case_id} 對應的場地 JSON")
                print("   請使用 --venue 指定場地檔案")
                return

        print(f"載入場地：{venue.name}（{venue.width_cm/100:.0f}m x {venue.depth_cm/100:.0f}m）")

        props = load_props(args.props, include_all=True)
        print(f"載入道具：{len(props)} 筆（含不可用）")

        print("計算分區...")
        zones = compute_zones(venue)
        for z in zones:
            print(f"   [{z.ip}] {z.width_cm/100:.1f}m x {z.depth_cm/100:.1f}m = {z.area_m2:.0f} m²")

        print("排版中（精準佈局復刻模式）...")
        placed = layout_from_layout_json(
            layout_data, venue, props,
            fill_gaps=not args.no_fill,
        )

    # 參考案例模式
    elif args.case:
        case = load_case(args.case)

        # 如果沒指定場地，嘗試從案例關聯的場地載入
        if args.venue:
            venue = load_venue(args.venue)
        else:
            # 嘗試尋找對應場地 JSON
            venue_dir = Path(__file__).parent / "venues"
            venue_path = _find_venue_for_case(case, venue_dir)
            if venue_path:
                venue = load_venue(venue_path)
            else:
                print(f"❌ 找不到案例 {case.case_id} 對應的場地 JSON")
                print("   請使用 --venue 指定場地檔案")
                return

        print(f"載入場地：{venue.name}（{venue.width_cm/100:.0f}m x {venue.depth_cm/100:.0f}m）")

        # 載入所有道具（含不可用的），以便標示
        props = load_props(args.props, include_all=True)
        print(f"載入道具：{len(props)} 筆（含不可用）")

        print("計算分區...")
        zones = compute_zones(venue)
        for z in zones:
            print(f"   [{z.ip}] {z.width_cm/100:.1f}m x {z.depth_cm/100:.1f}m = {z.area_m2:.0f} m²")

        strategy = PlacementStrategy(args.strategy)
        print(f"排版中（參考案例模式 | {'百貨模式' if strategy == PlacementStrategy.DEPARTMENT_STORE else '獨立展場模式'}）...")
        placed = layout_from_case(case, venue, props, strategy=strategy)

    else:
        # 一般模式
        if not args.venue:
            parser.error("請指定 --venue 或 --case")
            return

        venue = load_venue(args.venue)
        print(f"載入場地：{venue.name}（{venue.width_cm/100:.0f}m x {venue.depth_cm/100:.0f}m）")

        props = load_props(args.props)
        print(f"載入道具：{len(props)} 筆（可用）")

        print("計算分區...")
        zones = compute_zones(venue)
        for z in zones:
            print(f"   [{z.ip}] {z.width_cm/100:.1f}m x {z.depth_cm/100:.1f}m = {z.area_m2:.0f} m²")

        aisle = args.aisle or _estimate_aisle_for_venue(venue, 0)
        print(f"排版中（走道寬度：{aisle}cm）...")
        placed = layout(venue, props, selected_ips=args.ips, aisle_width_cm=aisle)

    print(f"   成功放置：{len(placed)} 件道具")

    power_count = sum(1 for p in placed if p.prop.needs_power)
    print(f"   需電道具：{power_count} 件")

    # 統計可用性
    avail_count = sum(1 for p in placed if p.prop.availability == PropAvailability.AVAILABLE)
    unavail_count = sum(1 for p in placed if p.prop.availability == PropAvailability.UNAVAILABLE)
    notfound_count = sum(1 for p in placed if p.prop.availability == PropAvailability.NOT_FOUND)
    if unavail_count or notfound_count:
        print(f"\n── 道具可用性 ──")
        print(f"   ✅ 可用：{avail_count} 件")
        if unavail_count:
            print(f"   ⚠️  不可用（黃色）：{unavail_count} 件")
            for pp in placed:
                if pp.prop.availability == PropAvailability.UNAVAILABLE:
                    print(f"      - {pp.prop.name}（{pp.prop.status}）")
        if notfound_count:
            print(f"   ❌ 不存在（紅色）：{notfound_count} 件")
            seen: set[str] = set()
            for pp in placed:
                if pp.prop.availability == PropAvailability.NOT_FOUND and pp.prop.name not in seen:
                    print(f"      - {pp.prop.name}")
                    seen.add(pp.prop.name)

    output_dir = Path(__file__).parent.parent / "output"
    output_dir.mkdir(exist_ok=True)
    output_path = args.output or output_dir / f"{venue.venue_id}_layout.svg"

    print(f"\n輸出 SVG：{output_path}")
    zones = compute_zones(venue)
    render_svg(venue, zones, placed, output_path)
    print("完成！")

    print("\n── 放置統計 ──")
    by_zone: dict[str, int] = {}
    for pp in placed:
        by_zone[pp.zone_ip] = by_zone.get(pp.zone_ip, 0) + 1
    for ip, count in by_zone.items():
        print(f"   {ip}: {count} 件")


def _find_venue_for_case(case: CaseConfig, venue_dir: Path) -> Path | None:
    """嘗試根據案例 ID 找到對應場地 JSON。"""
    # 常見的案例-場地名稱對應
    mapping: dict[str, str] = {
        "dream_mall": "dream_mall.json",
        "pier2": "pier2_p3.json",
        "songyan": "songshan_art_space.json",
        "songshan": "songshan_art_space.json",
        "hanshin": "hanshin_arena.json",
        "nanxi_3brand": "nanxi_shinkong.json",
        "604_nanxi": "nanxi_shinkong.json",
        "501_nanxi": "nanxi_shinkong_2brand.json",
        "nanxi_miffy_moomin": "nanxi_shinkong_2brand.json",
        "bigcity_b1": "bigcity_b1.json",
        "509_bigcity": "bigcity_b1.json",
        "bigcity_composite": "bigcity_hsinchu.json",
        "507_bigcity": "bigcity_hsinchu.json",
    }
    for key, filename in mapping.items():
        if key in case.case_id:
            p = venue_dir / filename
            if p.exists():
                return p
    # 嘗試直接匹配
    for p in venue_dir.glob("*.json"):
        if p.stem in case.case_id or case.case_id in p.stem:
            return p
    return None


if __name__ == "__main__":
    main()
