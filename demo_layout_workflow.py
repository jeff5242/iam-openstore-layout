"""
IAM 快閃店佈局選擇流程 — 自動化展示腳本

展示流程：
  Step 1: 輸入場地尺寸 → 列出適用的歷史案例
  Step 2: 選擇參考案例 → 顯示案例詳情
  Step 3: 套用案例佈局 → 生成 SVG 平面圖 + 道具可用性報告
  Step 4: 開啟瀏覽器預覽生成結果

用法：
  python3 demo_layout_workflow.py
  python3 demo_layout_workflow.py --venue engine/venues/dream_mall.json
  python3 demo_layout_workflow.py --all   # 全部場地 × 全部案例
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from engine.layout_engine import (
    CaseConfig,
    PropAvailability,
    Venue,
    compute_zones,
    layout_from_case,
    list_cases,
    load_props,
    load_venue,
    render_svg,
    _estimate_aisle_for_venue,
)

# ── 顏色輸出 ───────────────────────────────────────────────

RESET = "\033[0m"
BOLD = "\033[1m"
RED = "\033[91m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
CYAN = "\033[96m"
DIM = "\033[2m"


def colored(text: str, color: str) -> str:
    return f"{color}{text}{RESET}"


def header(text: str) -> None:
    width = 60
    print()
    print(colored("=" * width, CYAN))
    print(colored(f"  {text}", BOLD + CYAN))
    print(colored("=" * width, CYAN))


def subheader(text: str) -> None:
    print(colored(f"\n-- {text} --", BLUE))


def step(n: int, text: str) -> None:
    print(colored(f"\n> Step {n}: {text}", BOLD + GREEN))


def warn(text: str) -> None:
    print(colored(f"  ! {text}", YELLOW))


def error(text: str) -> None:
    print(colored(f"  X {text}", RED))


def ok(text: str) -> None:
    print(colored(f"  V {text}", GREEN))


def info(text: str) -> None:
    print(colored(f"  i {text}", DIM))


# ── 場地-案例適配性分析 ─────────────────────────────────────


def analyze_venue_case_fit(venue: Venue, case: CaseConfig) -> dict:
    """分析場地與案例的適配程度。"""
    venue_area = (venue.width_cm * venue.depth_cm) / 10000
    case_area = (case.venue_width_cm * case.venue_depth_cm) / 10000

    if case_area > 0:
        area_ratio = venue_area / case_area
    else:
        area_ratio = 1.0

    venue_brands = len(venue.ip_zones) if venue.ip_zones else 1
    case_brands = len(case.brands) if case.brands else 1

    score = 100
    reasons: list[str] = []

    if area_ratio < 0.5:
        score -= 40
        reasons.append(f"場地面積({venue_area:.0f}m2)遠小於案例({case_area:.0f}m2)")
    elif area_ratio < 0.7:
        score -= 20
        reasons.append(f"場地面積偏小({area_ratio:.0%})")
    elif area_ratio > 2.0:
        score -= 30
        reasons.append(f"場地面積({venue_area:.0f}m2)遠大於案例({case_area:.0f}m2)")
    elif area_ratio > 1.5:
        score -= 10
        reasons.append(f"場地面積偏大({area_ratio:.0%})")
    else:
        reasons.append(f"面積匹配良好({area_ratio:.0%})")

    if venue_brands != case_brands:
        score -= 15
        reasons.append(f"品牌數不同(場地{venue_brands} vs 案例{case_brands})")
    else:
        reasons.append(f"品牌數量匹配({venue_brands}個)")

    venue_ratio = venue.width_cm / venue.depth_cm if venue.depth_cm > 0 else 1
    if case.venue_width_cm > 0 and case.venue_depth_cm > 0:
        case_ratio = case.venue_width_cm / case.venue_depth_cm
        shape_diff = abs(venue_ratio - case_ratio)
        if shape_diff > 1.0:
            score -= 10
            reasons.append("形狀差異較大")

    return {
        "score": max(0, score),
        "area_ratio": area_ratio,
        "reasons": reasons,
        "venue_area": venue_area,
        "case_area": case_area,
    }


def recommend_cases(
    venue: Venue, cases: list[CaseConfig]
) -> list[tuple[CaseConfig, dict]]:
    """為場地推薦排序後的案例。"""
    scored = []
    for case in cases:
        fit = analyze_venue_case_fit(venue, case)
        scored.append((case, fit))
    scored.sort(key=lambda x: x[1]["score"], reverse=True)
    return scored


# ── 佈局生成 + 報告 ────────────────────────────────────────


def generate_layout_report(
    venue: Venue,
    case: CaseConfig,
    all_props: list,
    output_dir: Path,
) -> dict:
    """生成佈局並輸出報告。"""
    placed = layout_from_case(case, venue, all_props)
    zones = compute_zones(venue)

    svg_name = f"{venue.venue_id}_ref_{case.case_id}.svg"
    svg_path = output_dir / svg_name
    render_svg(venue, zones, placed, svg_path)

    available = [p for p in placed if p.prop.availability == PropAvailability.AVAILABLE]
    unavailable = [p for p in placed if p.prop.availability == PropAvailability.UNAVAILABLE]
    not_found = [p for p in placed if p.prop.availability == PropAvailability.NOT_FOUND]

    by_zone: dict[str, int] = {}
    for pp in placed:
        by_zone[pp.zone_ip] = by_zone.get(pp.zone_ip, 0) + 1

    return {
        "svg_path": svg_path,
        "total_placed": len(placed),
        "available": len(available),
        "unavailable": len(unavailable),
        "unavailable_names": list({p.prop.name for p in unavailable}),
        "not_found": len(not_found),
        "not_found_names": list({p.prop.name for p in not_found}),
        "power_count": sum(1 for p in placed if p.prop.needs_power),
        "by_zone": by_zone,
        "aisle_width": _estimate_aisle_for_venue(venue, case.aisle_width_cm),
    }


# ── 主流程展示 ─────────────────────────────────────────────


def demo_single_venue(venue_path: Path, cases_dir: Path, props_path: Path) -> None:
    """為單一場地展示完整選擇流程。"""
    venue = load_venue(venue_path)
    venue_area = (venue.width_cm * venue.depth_cm) / 10000
    cases = list_cases(cases_dir)
    all_props = load_props(props_path, include_all=True)

    header(f"場地：{venue.name}")
    print(f"  尺寸：{venue.width_cm/100:.1f}m x {venue.depth_cm/100:.1f}m = {venue_area:.0f}m2")
    print(f"  入口：{len(venue.entrances)} 個")
    print(f"  障礙物：{len(venue.obstacles)} 個")
    brands = [z['ip'] for z in venue.ip_zones] if venue.ip_zones else ['default']
    print(f"  品牌區：{' x '.join(brands)}")

    # Step 1: 推薦案例
    step(1, "根據場地條件推薦歷史案例")
    time.sleep(0.3)

    ranked = recommend_cases(venue, cases)

    print(f"\n  {'排名':<4} {'適配':<6} {'案例名稱':<35} {'模式':<12} {'走道':<8} {'面積':<10} {'道具'}")
    print(f"  {'---':<4} {'---':<6} {'---':<35} {'---':<12} {'---':<8} {'---':<10} {'---'}")

    for i, (case, fit) in enumerate(ranked):
        score = fit["score"]
        if score >= 70:
            score_color = GREEN
        elif score >= 50:
            score_color = YELLOW
        else:
            score_color = RED

        area_str = f"{fit['case_area']:.0f}m2"
        print(
            f"  {i+1:<4} "
            f"{colored(f'{score:>3}分', score_color)} "
            f"{case.event_name[:33]:<35} "
            f"{case.layout_mode:<12} "
            f"{case.aisle_width_cm:<6.0f}cm "
            f"{area_str:<10} "
            f"{len(case.props_used)}項"
        )

    # Step 2: 選擇前 3 名案例生成
    top_cases = [c for c, f in ranked[:3] if f["score"] >= 40]
    if not top_cases:
        top_cases = [ranked[0][0]]

    step(2, f"自動選擇前 {len(top_cases)} 名適配案例生成佈局")
    time.sleep(0.3)

    output_dir = Path(__file__).parent / "output"
    output_dir.mkdir(exist_ok=True)

    results = []
    for i, case in enumerate(top_cases):
        subheader(f"案例 {i+1}: {case.event_name}")
        print(f"  佈局模式：{case.layout_mode}")
        print(f"  品牌：{' x '.join(case.brands)}")
        print(f"  原始走道寬度：{case.aisle_width_cm}cm")

        report = generate_layout_report(venue, case, all_props, output_dir)
        results.append((case, report))

        ok(f"成功放置 {report['total_placed']} 件道具")
        print(f"    走道寬度：{report['aisle_width']}cm")
        print(f"    需電道具：{report['power_count']} 件")
        for zone, count in report["by_zone"].items():
            print(f"    {zone}: {count} 件")

        if report["unavailable"] > 0:
            warn(f"不可用道具 {report['unavailable']} 件 (SVG 黃色虛線)：")
            for name in report["unavailable_names"]:
                print(f"      - {name}")

        if report["not_found"] > 0:
            error(f"不存在道具 {report['not_found']} 件 (SVG 紅色虛線)：")
            for name in report["not_found_names"][:8]:
                print(f"      - {name}")
            remaining = len(report["not_found_names"]) - 8
            if remaining > 0:
                print(f"      ... 及其他 {remaining} 項")

        ok(f"SVG 輸出：{report['svg_path']}")

    # Step 3: 比較摘要
    step(3, "佈局方案比較")
    time.sleep(0.3)

    print(f"\n  {'方案':<4} {'案例':<30} {'放置':<8} {'可用':<8} {'不可用':<8} {'不存在':<8} {'走道'}")
    print(f"  {'---':<4} {'---':<30} {'---':<8} {'---':<8} {'---':<8} {'---':<8} {'---'}")

    for i, (case, report) in enumerate(results):
        avail_str = colored(str(report["available"]), GREEN)
        unavail_str = colored(str(report["unavailable"]), YELLOW) if report["unavailable"] else "0"
        nf_str = colored(str(report["not_found"]), RED) if report["not_found"] else "0"

        print(
            f"  {chr(65+i):<4} "
            f"{case.event_name[:28]:<30} "
            f"{report['total_placed']:<8} "
            f"{avail_str:<17} "
            f"{unavail_str:<17} "
            f"{nf_str:<17} "
            f"{report['aisle_width']:.0f}cm"
        )

    best = max(results, key=lambda x: x[1]["available"])
    best_idx = results.index(best)
    print(f"\n  {colored(f'-> 推薦方案 {chr(65+best_idx)}', BOLD + GREEN)}：{best[0].event_name}")
    print(f"    可用道具最多({best[1]['available']} 件)，不需要額外採購或替換")

    # Step 4: 列出輸出檔案
    step(4, "輸出檔案")
    for _, report in results:
        print(f"  > {report['svg_path']}")


def demo_all_venues(venues_dir: Path, cases_dir: Path, props_path: Path) -> None:
    """為所有場地執行展示。"""
    for venue_path in sorted(venues_dir.glob("*.json")):
        demo_single_venue(venue_path, cases_dir, props_path)
        print("\n")


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="IAM 佈局選擇流程展示")
    parser.add_argument("--venue", type=Path, default=None, help="場地 JSON")
    parser.add_argument("--all", action="store_true", help="展示所有場地")
    args = parser.parse_args()

    base = Path(__file__).parent
    cases_dir = base / "engine" / "cases"
    props_path = base / "道具清單-5大維度.csv"
    venues_dir = base / "engine" / "venues"

    header("IAM 快閃店 — 自動佈局選擇流程展示")
    print(f"  歷史案例：{len(list_cases(cases_dir))} 筆")
    print(f"  場地數量：{len(list(venues_dir.glob('*.json')))} 個")

    if args.all:
        demo_all_venues(venues_dir, cases_dir, props_path)
    elif args.venue:
        demo_single_venue(args.venue, cases_dir, props_path)
    else:
        demo_all_venues(venues_dir, cases_dir, props_path)

    header("展示完成")
    print("  所有 SVG 平面圖已輸出至 output/ 目錄")
    print("  紅色虛線 = 不存在的道具（需替換）")
    print("  黃色虛線 = 不可用的道具（需確認）")
    print("  藍色實線 = 可用道具")
    print("  粉色實線 = 需電道具")


if __name__ == "__main__":
    main()
