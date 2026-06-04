"""Export endpoints: SVG layout, PDF report, Excel checklist."""

import csv
import sys
import tempfile
from datetime import date
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.project import Project
from app.models.venue import Venue

router = APIRouter(prefix="/projects", tags=["exports"])

# Add the repo root to sys.path so the engine package is importable.
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

_CSV_PATH = _REPO_ROOT / "道具清單-5大維度.csv"


# ── Helpers ──────────────────────────────────────────────────


def _load_csv_rows() -> Dict[str, Dict[str, str]]:
    """Load CSV rows keyed by prop_id for fast lookup."""
    rows: Dict[str, Dict[str, str]] = {}
    with open(_CSV_PATH, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rows[row["prop_id"]] = row
    return rows


def _fetch_project_and_venue(
    project_id: str, db: Session
) -> tuple:
    """Fetch project and venue or raise 404."""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    venue = db.query(Venue).filter(Venue.id == project.venue_id).first()
    if not venue:
        raise HTTPException(status_code=404, detail="Venue not found")
    return project, venue


def _reconstruct_engine_objects(
    project: Project, venue_row: Venue
) -> tuple:
    """Rebuild engine Venue, Zones, and PlacedProp lists from DB data."""
    from engine.layout_engine import (
        Venue as EngineVenue,
        Zone,
        Prop,
        PlacedProp,
        PropAvailability,
        compute_zones,
        compute_flow_path,
        load_props,
    )

    dims = venue_row.dimensions_json or {}
    venue_raw = {
        "venue_id": venue_row.id,
        "name": venue_row.name,
        "dimensions": dims,
        "entrances": venue_row.entrances_json or [],
        "obstacles": venue_row.obstacles_json or [],
        "ip_zones": venue_row.ip_zones_json or [],
        "electrical": venue_row.electrical_json or {},
    }
    engine_venue = EngineVenue(
        venue_id=venue_row.id,
        name=venue_row.name,
        width_cm=dims.get("width_cm", 0),
        depth_cm=dims.get("depth_cm", 0),
        entrances=venue_row.entrances_json or [],
        obstacles=venue_row.obstacles_json or [],
        ip_zones=venue_row.ip_zones_json or [],
        electrical=venue_row.electrical_json or {},
        raw=venue_raw,
    )

    zones = compute_zones(engine_venue)

    # Reconstruct PlacedProp objects from layout_data_json
    layout_data = project.layout_data_json or {}
    placed_raw: List[Dict[str, Any]] = layout_data.get("placed_props", [])

    # Build a prop lookup from CSV
    all_props = load_props(_CSV_PATH)
    prop_by_id: Dict[str, Prop] = {p.prop_id: p for p in all_props}

    placed: List[PlacedProp] = []
    for pp in placed_raw:
        prop_id = pp.get("prop_id", "")
        prop_obj = prop_by_id.get(prop_id)
        if prop_obj is None:
            # Build a minimal Prop from the placed data
            prop_obj = Prop(
                prop_id=prop_id,
                name=pp.get("name", ""),
                category_name="",
                width_cm=pp.get("width_cm", 0),
                depth_cm=pp.get("depth_cm", 0),
                height_cm=0,
                function_tag="",
                needs_power=False,
                ip_affinity="",
                status="可用",
                quantity=1,
            )
        placed.append(
            PlacedProp(
                prop=prop_obj,
                x_cm=pp.get("x_cm", 0),
                y_cm=pp.get("y_cm", 0),
                zone_ip=pp.get("zone_ip", ""),
                rotated=pp.get("rotated", False),
            )
        )

    csv_rows = _load_csv_rows()
    return engine_venue, zones, placed, csv_rows


def _safe_filename(name: str) -> str:
    """Sanitise a project name for use in a filename."""
    return name.replace("/", "_").replace("\\", "_").replace(" ", "_")


def _today_str() -> str:
    return date.today().strftime("%Y%m%d")


def _content_disposition(filename: str) -> str:
    """Build a Content-Disposition header value safe for non-ASCII filenames."""
    from urllib.parse import quote
    ascii_name = filename.encode("ascii", "ignore").decode("ascii") or "export"
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"


# ── SVG Export ───────────────────────────────────────────────


@router.get("/{project_id}/export/svg")
def export_svg(project_id: str, db: Session = Depends(get_db)):
    project, venue_row = _fetch_project_and_venue(project_id, db)
    engine_venue, zones, placed, _ = _reconstruct_engine_objects(project, venue_row)

    from engine.layout_engine import render_svg

    tmp = tempfile.NamedTemporaryFile(suffix=".svg", delete=False)
    tmp_path = Path(tmp.name)
    tmp.close()

    try:
        render_svg(engine_venue, zones, placed, tmp_path, scale=0.1)
        svg_bytes = tmp_path.read_bytes()
    finally:
        tmp_path.unlink(missing_ok=True)

    filename = f"{_safe_filename(project.name)}_{_today_str()}.svg"
    return StreamingResponse(
        BytesIO(svg_bytes),
        media_type="image/svg+xml",
        headers={"Content-Disposition": _content_disposition(filename)},
    )


# ── PDF Export ───────────────────────────────────────────────


@router.get("/{project_id}/export/pdf")
def export_pdf(project_id: str, db: Session = Depends(get_db)):
    project, venue_row = _fetch_project_and_venue(project_id, db)
    engine_venue, zones, placed, csv_rows = _reconstruct_engine_objects(
        project, venue_row
    )

    from reportlab.lib import colors as rl_colors
    from reportlab.lib.pagesizes import A3, landscape
    from reportlab.lib.units import cm
    from reportlab.pdfgen import canvas

    buf = BytesIO()
    page_w, page_h = landscape(A3)
    c = canvas.Canvas(buf, pagesize=landscape(A3))

    # ── Title ──
    c.setFont("Helvetica-Bold", 16)
    dims = venue_row.dimensions_json or {}
    title = (
        f"{project.name}  —  "
        f"{dims.get('width_cm', 0):.0f} x {dims.get('depth_cm', 0):.0f} cm"
    )
    c.drawString(1 * cm, page_h - 1.5 * cm, title)

    # ── Layout drawing area ──
    margin = 2 * cm
    draw_x = margin
    draw_y = margin + 8 * cm  # leave room for tables below
    draw_max_w = page_w - 2 * margin
    draw_max_h = page_h - 4 * cm - draw_y + margin

    venue_w = engine_venue.width_cm or 1
    venue_d = engine_venue.depth_cm or 1
    scale = min(draw_max_w / venue_w, draw_max_h / venue_d)

    # Venue outline
    c.setStrokeColor(rl_colors.black)
    c.setLineWidth(1.5)
    c.rect(draw_x, draw_y, venue_w * scale, venue_d * scale)

    # Zone overlays
    for z in zones:
        c.setFillColor(rl_colors.HexColor(z.color + "66"))
        c.setStrokeColor(rl_colors.HexColor(z.color))
        c.setLineWidth(0.5)
        c.rect(
            draw_x + z.x_cm * scale,
            draw_y + z.y_cm * scale,
            z.width_cm * scale,
            z.depth_cm * scale,
            fill=1,
        )
        c.setFillColor(rl_colors.black)
        c.setFont("Helvetica", 7)
        c.drawString(
            draw_x + z.x_cm * scale + 2,
            draw_y + (z.y_cm + z.depth_cm) * scale - 10,
            z.ip,
        )

    # Entrances (green rectangles)
    for ent in engine_venue.entrances:
        ex = ent.get("x_cm", 0) * scale
        ey = ent.get("y_cm", 0) * scale
        ew = ent.get("width_cm", 100) * scale
        eh = ent.get("depth_cm", 30) * scale
        c.setFillColor(rl_colors.Color(0, 0.7, 0, alpha=0.5))
        c.rect(draw_x + ex, draw_y + ey, ew, eh, fill=1)

    # Obstacles (gray)
    for obs in engine_venue.obstacles:
        ox = obs.get("x_cm", 0) * scale
        oy = obs.get("y_cm", 0) * scale
        ow = obs.get("width_cm", 0) * scale
        oh = obs.get("depth_cm", 0) * scale
        c.setFillColor(rl_colors.Color(0.6, 0.6, 0.6, alpha=0.7))
        c.rect(draw_x + ox, draw_y + oy, ow, oh, fill=1)

    # Placed props
    for pp in placed:
        rotated = pp.rotated
        pw = (pp.prop.depth_cm if rotated else pp.prop.width_cm) * scale
        pd = (pp.prop.width_cm if rotated else pp.prop.depth_cm) * scale
        px = draw_x + pp.x_cm * scale
        py = draw_y + pp.y_cm * scale

        if pp.prop.needs_power:
            c.setFillColor(rl_colors.Color(0.9, 0.2, 0.2, alpha=0.6))
        else:
            c.setFillColor(rl_colors.Color(0.2, 0.4, 0.9, alpha=0.6))
        c.rect(px, py, pw, pd, fill=1)
        c.setFillColor(rl_colors.black)
        c.setFont("Helvetica", 5)
        c.drawString(px + 1, py + 2, pp.prop.name[:8])

    # ── Legend ──
    legend_x = page_w - 6 * cm
    legend_y = page_h - 2 * cm
    legend_items = [
        ("一般道具", rl_colors.Color(0.2, 0.4, 0.9, alpha=0.6)),
        ("需電道具", rl_colors.Color(0.9, 0.2, 0.2, alpha=0.6)),
        ("柱子", rl_colors.Color(0.6, 0.6, 0.6, alpha=0.7)),
        ("入口", rl_colors.Color(0, 0.7, 0, alpha=0.5)),
    ]
    c.setFont("Helvetica", 8)
    for i, (label, color) in enumerate(legend_items):
        ly = legend_y - i * 14
        c.setFillColor(color)
        c.rect(legend_x, ly - 3, 10, 10, fill=1)
        c.setFillColor(rl_colors.black)
        c.drawString(legend_x + 14, ly, label)

    # ── Fire warnings ──
    warn_y = draw_y - 1 * cm
    fire_warnings: List[Dict[str, Any]] = project.fire_warnings_json or []
    if fire_warnings:
        c.setFont("Helvetica-Bold", 10)
        c.drawString(margin, warn_y, "Fire Warnings:")
        warn_y -= 14
        c.setFont("Helvetica", 8)
        for fw in fire_warnings:
            severity = fw.get("severity", "")
            msg = fw.get("title", "")
            line = f"[{severity}] {msg}: {fw.get('message', '')}"
            c.drawString(margin, warn_y, line[:120])
            warn_y -= 12
            if warn_y < margin + 4 * cm:
                break

    # ── Power summary table ──
    power_props = [pp for pp in placed if pp.prop.needs_power]
    if power_props:
        tbl_y = warn_y - 0.5 * cm
        c.setFont("Helvetica-Bold", 10)
        c.drawString(margin, tbl_y, "Power Summary:")
        tbl_y -= 14
        c.setFont("Helvetica-Bold", 7)
        headers = ["Name", "Voltage(V)", "Power(W)"]
        col_x = [margin, margin + 6 * cm, margin + 9 * cm]
        for idx, h in enumerate(headers):
            c.drawString(col_x[idx], tbl_y, h)
        tbl_y -= 10
        c.setFont("Helvetica", 7)
        for pp in power_props:
            row_data = csv_rows.get(pp.prop.prop_id, {})
            c.drawString(col_x[0], tbl_y, pp.prop.name[:30])
            c.drawString(col_x[1], tbl_y, row_data.get("電壓_V", ""))
            c.drawString(col_x[2], tbl_y, row_data.get("功率_W", ""))
            tbl_y -= 10
            if tbl_y < margin:
                break

    c.showPage()
    c.save()
    buf.seek(0)

    filename = f"{_safe_filename(project.name)}_{_today_str()}.pdf"
    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": _content_disposition(filename)},
    )


# ── Excel Checklist Export ───────────────────────────────────


@router.get("/{project_id}/export/checklist")
def export_checklist(project_id: str, db: Session = Depends(get_db)):
    project, venue_row = _fetch_project_and_venue(project_id, db)
    _, _, placed, csv_rows = _reconstruct_engine_objects(project, venue_row)

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(
        start_color="4472C4", end_color="4472C4", fill_type="solid"
    )

    def _style_header(ws: Any) -> None:
        for cell in ws[1]:
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center")

    def _auto_width(ws: Any) -> None:
        for col in ws.columns:
            max_len = 0
            col_letter = col[0].column_letter
            for cell in col:
                val = str(cell.value) if cell.value is not None else ""
                max_len = max(max_len, len(val))
            ws.column_dimensions[col_letter].width = min(max_len + 4, 40)

    # ── Sheet 1: 道具清單 ──
    ws1 = wb.active
    ws1.title = "道具清單"
    ws1.append([
        "prop_id", "名稱", "類別", "長x寬x高(cm)", "功能標籤",
        "數量", "IP區域", "位置(x,y cm)", "防火材質", "使用類型", "可移動性",
    ])
    _style_header(ws1)

    for pp in placed:
        row_csv = csv_rows.get(pp.prop.prop_id, {})
        rotated = pp.rotated
        w = pp.prop.depth_cm if rotated else pp.prop.width_cm
        d = pp.prop.width_cm if rotated else pp.prop.depth_cm
        dims_str = f"{w:.0f}x{d:.0f}x{pp.prop.height_cm:.0f}"
        ws1.append([
            pp.prop.prop_id,
            pp.prop.name,
            pp.prop.category_name or row_csv.get("類別", ""),
            dims_str,
            pp.prop.function_tag or row_csv.get("功能標籤", ""),
            pp.prop.quantity,
            pp.zone_ip,
            f"({pp.x_cm:.0f}, {pp.y_cm:.0f})",
            row_csv.get("防火材質", ""),
            row_csv.get("使用類型", ""),
            row_csv.get("可移動性", ""),
        ])
    _auto_width(ws1)

    # ── Sheet 2: 電力需求 ──
    ws2 = wb.create_sheet("電力需求")
    ws2.append([
        "prop_id", "名稱", "位置(x,y)", "電壓(V)", "功率(W)", "電流(A)", "IP區域",
    ])
    _style_header(ws2)

    for pp in placed:
        if not pp.prop.needs_power:
            continue
        row_csv = csv_rows.get(pp.prop.prop_id, {})
        ws2.append([
            pp.prop.prop_id,
            pp.prop.name,
            f"({pp.x_cm:.0f}, {pp.y_cm:.0f})",
            row_csv.get("電壓_V", ""),
            row_csv.get("功率_W", ""),
            row_csv.get("電流_A", ""),
            pp.zone_ip,
        ])
    _auto_width(ws2)

    # ── Sheet 3: 消防檢核 ──
    ws3 = wb.create_sheet("消防檢核")
    ws3.append([
        "code", "severity", "title", "message", "regulation", "suggestion",
    ])
    _style_header(ws3)

    fire_warnings: List[Dict[str, Any]] = project.fire_warnings_json or []
    for fw in fire_warnings:
        ws3.append([
            fw.get("code", ""),
            fw.get("severity", ""),
            fw.get("title", ""),
            fw.get("message", ""),
            fw.get("regulation", ""),
            fw.get("suggestion", ""),
        ])
    _auto_width(ws3)

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)

    filename = (
        f"{_safe_filename(project.name)}_檢貨清單_{_today_str()}.xlsx"
    )
    return StreamingResponse(
        buf,
        media_type=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
        headers={"Content-Disposition": _content_disposition(filename)},
    )
