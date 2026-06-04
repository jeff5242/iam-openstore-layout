"""
消防法規軟性警示模組

依據台灣消防法、各類場所消防安全設備設置標準、建築技術規則，
提供佈局時的消防合規提醒。

設計原則：提醒但不限制設計（soft warnings only）。
使用者在拖曳或調整時，若違反規則僅在旁邊標註提醒，不阻擋操作。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Severity(Enum):
    """警示嚴重程度。"""
    CRITICAL = "critical"   # 紅色 — 明確違規，送審可能被退件
    WARNING = "warning"     # 橙色 — 建議改善
    INFO = "info"           # 藍色 — 參考資訊


@dataclass(frozen=True)
class FireSafetyWarning:
    """單一消防警示。"""
    code: str               # e.g. "FE-001"
    severity: Severity
    title: str
    message: str
    regulation: str         # 法規依據
    suggestion: str = ""    # 改善建議


# ── 檢查函式 ────────────────────────────────────────────────


def _check_extinguisher_count(
    venue_area_m2: float,
    extinguisher_count: int | None,
) -> list[FireSafetyWarning]:
    """FE-001: 滅火器數量（每 100m² 至少 2 具）。"""
    if extinguisher_count is None:
        return [FireSafetyWarning(
            code="FE-001",
            severity=Severity.INFO,
            title="滅火器數量未定義",
            message="場地未提供滅火器資訊，請確認現場滅火器配置。",
            regulation="各類場所消防安全設備設置標準 §31",
            suggestion=f"建議至少配置 {max(2, math.ceil(venue_area_m2 / 100) * 2)} 具滅火器",
        )]
    required = max(2, math.ceil(venue_area_m2 / 100) * 2)
    if extinguisher_count < required:
        return [FireSafetyWarning(
            code="FE-001",
            severity=Severity.CRITICAL,
            title="滅火器不足",
            message=f"場地 {venue_area_m2:.0f}m² 需至少 {required} 具滅火器，目前僅 {extinguisher_count} 具。",
            regulation="各類場所消防安全設備設置標準 §31",
            suggestion=f"增設至 {required} 具，並確保步行距離 ≤20m 可取得",
        )]
    return []


def _check_max_occupancy(
    venue_area_m2: float,
    planned_occupancy: int | None,
) -> list[FireSafetyWarning]:
    """FE-002: 收容人數（每人至少 3m²）。"""
    max_persons = int(venue_area_m2 / 3)
    if planned_occupancy is not None and planned_occupancy > max_persons:
        return [FireSafetyWarning(
            code="FE-002",
            severity=Severity.WARNING,
            title="預估收容人數偏高",
            message=f"場地 {venue_area_m2:.0f}m² 建議收容上限 {max_persons} 人，目前規劃 {planned_occupancy} 人。",
            regulation="建築技術規則建築設計施工編 §73",
            suggestion=f"建議控管同時段入場人數 ≤{max_persons} 人",
        )]
    return [FireSafetyWarning(
        code="FE-002",
        severity=Severity.INFO,
        title="收容人數參考",
        message=f"場地 {venue_area_m2:.0f}m² 建議收容上限約 {max_persons} 人（以 3m²/人計算）。",
        regulation="建築技術規則建築設計施工編 §73",
    )]


def _check_exit_count(
    venue_area_m2: float,
    exit_count: int,
) -> list[FireSafetyWarning]:
    """FE-003: 出口數量（>200m² 至少 2 個出口）。"""
    if venue_area_m2 > 200 and exit_count < 2:
        return [FireSafetyWarning(
            code="FE-003",
            severity=Severity.CRITICAL,
            title="出口數量不足",
            message=f"場地 {venue_area_m2:.0f}m² 超過 200m²，至少需要 2 個出口，目前僅 {exit_count} 個。",
            regulation="建築技術規則建築設計施工編 §90",
            suggestion="確認場地是否有第二出口或緊急逃生門",
        )]
    return []


def _check_exit_distance(
    venue_width_cm: float,
    venue_depth_cm: float,
) -> list[FireSafetyWarning]:
    """FE-004: 最遠點到出口距離（≤30m）。"""
    max_diagonal_m = math.sqrt(venue_width_cm**2 + venue_depth_cm**2) / 100
    if max_diagonal_m > 30:
        return [FireSafetyWarning(
            code="FE-004",
            severity=Severity.WARNING,
            title="場地對角線超過 30m",
            message=f"場地對角線約 {max_diagonal_m:.1f}m，超過步行距離 30m 上限。",
            regulation="各類場所消防安全設備設置標準 §76",
            suggestion="確認出口配置可讓任一點步行距離 ≤30m 到達最近出口",
        )]
    return []


def _check_fire_retardant_materials(
    props: list[dict[str, Any]],
) -> list[FireSafetyWarning]:
    """FE-005: 防焰材質檢查。"""
    warnings: list[FireSafetyWarning] = []
    unchecked = [p for p in props if p.get("防火材質") == "待確認"]
    not_fire_retardant = [p for p in props if p.get("防火材質") == "否"]

    if unchecked:
        names = ", ".join(p.get("名稱", "?") for p in unchecked[:5])
        extra = f"…等共 {len(unchecked)} 件" if len(unchecked) > 5 else ""
        warnings.append(FireSafetyWarning(
            code="FE-005a",
            severity=Severity.WARNING,
            title="防焰材質待確認",
            message=f"{len(unchecked)} 件道具尚未確認防火材質：{names}{extra}",
            regulation="消防法 §11、各類場所消防安全設備設置標準 §12",
            suggestion="送審前需逐一確認並提供防焰標示證明",
        ))

    if not_fire_retardant:
        names = ", ".join(p.get("名稱", "?") for p in not_fire_retardant[:5])
        extra = f"…等共 {len(not_fire_retardant)} 件" if len(not_fire_retardant) > 5 else ""
        warnings.append(FireSafetyWarning(
            code="FE-005b",
            severity=Severity.CRITICAL,
            title="非防焰材質道具",
            message=f"{len(not_fire_retardant)} 件道具為非防焰材質：{names}{extra}",
            regulation="消防法 §11",
            suggestion="展場內使用之窗簾、布幕、地毯及展示廣告板均須具防焰性能",
        ))

    return warnings


def _check_electrical_load(
    venue: dict[str, Any],
    props: list[dict[str, Any]],
) -> list[FireSafetyWarning]:
    """FE-006: 電力負載檢查。"""
    warnings: list[FireSafetyWarning] = []
    circuits = venue.get("electrical", {}).get("circuits", [])
    if not circuits:
        power_props = [p for p in props if p.get("功率_W") and float(p["功率_W"]) > 0]
        if power_props:
            total_w = sum(float(p["功率_W"]) for p in power_props)
            warnings.append(FireSafetyWarning(
                code="FE-006",
                severity=Severity.INFO,
                title="電力迴路未定義",
                message=f"場地未提供電力迴路資訊，目前道具總耗電約 {total_w:.0f}W。",
                regulation="用戶用電設備裝置規則",
                suggestion="請確認場地供電容量是否足夠",
            ))
        return warnings

    total_capacity_w = 0
    for circuit in circuits:
        voltage = circuit.get("voltage", 110)
        ampere = circuit.get("ampere", 15)
        count = circuit.get("count", 1)
        total_capacity_w += voltage * ampere * count

    power_props = [p for p in props if p.get("功率_W") and float(p["功率_W"]) > 0]
    total_demand_w = sum(float(p["功率_W"]) for p in power_props)

    if total_demand_w > total_capacity_w * 0.8:
        warnings.append(FireSafetyWarning(
            code="FE-006",
            severity=Severity.CRITICAL if total_demand_w > total_capacity_w else Severity.WARNING,
            title="電力負載偏高",
            message=f"道具總耗電 {total_demand_w:.0f}W，場地供電容量 {total_capacity_w:.0f}W（使用率 {total_demand_w/total_capacity_w*100:.0f}%）。",
            regulation="用戶用電設備裝置規則",
            suggestion="建議用電量不超過供電容量的 80%，避免跳電風險",
        ))

    return warnings


def _check_power_props_summary(
    props: list[dict[str, Any]],
) -> list[FireSafetyWarning]:
    """FE-007: 需用電道具彙整。"""
    power_props = [p for p in props if p.get("功率_W") and float(p["功率_W"]) > 0]
    if not power_props:
        return []
    total_w = sum(float(p["功率_W"]) for p in power_props)
    return [FireSafetyWarning(
        code="FE-007",
        severity=Severity.INFO,
        title="用電道具彙整",
        message=f"共 {len(power_props)} 件道具需用電，合計 {total_w:.0f}W。",
        regulation="",
        suggestion="規劃弱電配電線圖時請參考此彙整",
    )]


def _check_smoke_ventilation(
    venue_area_m2: float,
) -> list[FireSafetyWarning]:
    """FE-008: 排煙設備（≥500m² 需設置）。"""
    if venue_area_m2 >= 500:
        return [FireSafetyWarning(
            code="FE-008",
            severity=Severity.WARNING,
            title="場地可能需排煙設備",
            message=f"場地 {venue_area_m2:.0f}m² ≥ 500m²，依規定應設置排煙設備。",
            regulation="各類場所消防安全設備設置標準 §28",
            suggestion="確認場地既有排煙設備是否符合規定",
        )]
    return []


def _check_prop_height(
    props: list[dict[str, Any]],
    ceiling_cm: float | None,
) -> list[FireSafetyWarning]:
    """FE-009: 道具高度（>4m 警告，接近天花板警告）。"""
    warnings: list[FireSafetyWarning] = []
    tall_props = [p for p in props if p.get("高_cm") and float(p["高_cm"]) > 400]
    if tall_props:
        names = ", ".join(p.get("名稱", "?") for p in tall_props[:5])
        warnings.append(FireSafetyWarning(
            code="FE-009a",
            severity=Severity.WARNING,
            title="道具高度超過 4m",
            message=f"{len(tall_props)} 件道具高度超過 400cm：{names}",
            regulation="展覽場所消防安全注意事項",
            suggestion="超高道具需確認結構安全及不影響灑水頭、偵煙器運作",
        ))

    if ceiling_cm:
        near_ceiling = [
            p for p in props
            if p.get("高_cm") and float(p["高_cm"]) > ceiling_cm * 0.8
        ]
        if near_ceiling:
            names = ", ".join(p.get("名稱", "?") for p in near_ceiling[:5])
            warnings.append(FireSafetyWarning(
                code="FE-009b",
                severity=Severity.WARNING,
                title="道具接近天花板",
                message=f"{len(near_ceiling)} 件道具高度超過天花板 80%（{ceiling_cm*0.8:.0f}cm）：{names}",
                regulation="各類場所消防安全設備設置標準",
                suggestion="確保不遮擋灑水頭、偵煙探測器及排煙口",
            ))

    return warnings


# ── 主要入口 ────────────────────────────────────────────────


def check_all(
    venue: dict[str, Any],
    props: list[dict[str, Any]],
    planned_occupancy: int | None = None,
    extinguisher_count: int | None = None,
) -> list[FireSafetyWarning]:
    """執行所有消防法規檢查，回傳警示列表。

    Args:
        venue: 場地 JSON dict（含 dimensions, entrances, electrical 等）
        props: 道具 list[dict]（CSV 欄位）
        planned_occupancy: 預估同時段最大收容人數
        extinguisher_count: 場地滅火器數量

    Returns:
        所有警示，按嚴重程度排序（CRITICAL → WARNING → INFO）
    """
    dims = venue.get("dimensions", {})
    width_cm = dims.get("width_cm", 0)
    depth_cm = dims.get("depth_cm", 0)
    area_m2 = (width_cm * depth_cm) / 10000
    ceiling_cm = dims.get("ceiling_cm")

    entrances = venue.get("entrances", [])
    exit_count = len(entrances)

    warnings: list[FireSafetyWarning] = []
    warnings.extend(_check_extinguisher_count(area_m2, extinguisher_count))
    warnings.extend(_check_max_occupancy(area_m2, planned_occupancy))
    warnings.extend(_check_exit_count(area_m2, exit_count))
    warnings.extend(_check_exit_distance(width_cm, depth_cm))
    warnings.extend(_check_fire_retardant_materials(props))
    warnings.extend(_check_electrical_load(venue, props))
    warnings.extend(_check_power_props_summary(props))
    warnings.extend(_check_smoke_ventilation(area_m2))
    warnings.extend(_check_prop_height(props, ceiling_cm))

    severity_order = {Severity.CRITICAL: 0, Severity.WARNING: 1, Severity.INFO: 2}
    warnings.sort(key=lambda w: severity_order[w.severity])

    return warnings


def format_warnings_text(warnings: list[FireSafetyWarning]) -> str:
    """將警示列表格式化為可讀文字。"""
    if not warnings:
        return "✅ 未發現消防法規相關問題。"

    icons = {
        Severity.CRITICAL: "🔴",
        Severity.WARNING: "🟠",
        Severity.INFO: "🔵",
    }
    lines: list[str] = ["── 消防法規檢核結果 ──", ""]
    for w in warnings:
        icon = icons[w.severity]
        lines.append(f"{icon} [{w.code}] {w.title}")
        lines.append(f"   {w.message}")
        if w.regulation:
            lines.append(f"   📖 法規依據：{w.regulation}")
        if w.suggestion:
            lines.append(f"   💡 建議：{w.suggestion}")
        lines.append("")

    critical = sum(1 for w in warnings if w.severity == Severity.CRITICAL)
    warning = sum(1 for w in warnings if w.severity == Severity.WARNING)
    info = sum(1 for w in warnings if w.severity == Severity.INFO)
    lines.append(f"共 {len(warnings)} 項提醒（🔴 {critical} / 🟠 {warning} / 🔵 {info}）")

    return "\n".join(lines)
