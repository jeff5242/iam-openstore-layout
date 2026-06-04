import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.project import Project
from app.models.venue import Venue

router = APIRouter(prefix="/projects", tags=["projects"])

# Add the repo root to sys.path so the engine package is importable.
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))


class ProjectCreate(BaseModel):
    name: str
    venue_id: str
    ip_config_json: Optional[Dict[str, Any]] = None
    layout_data_json: Optional[Dict[str, Any]] = None
    special_requirements: Optional[str] = None
    fire_warnings_json: Optional[List[Any]] = None


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    venue_id: Optional[str] = None
    ip_config_json: Optional[Dict[str, Any]] = None
    layout_data_json: Optional[Dict[str, Any]] = None
    special_requirements: Optional[str] = None
    fire_warnings_json: Optional[List[Any]] = None


class ProjectOut(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    name: str
    venue_id: str
    ip_config_json: Optional[Dict[str, Any]] = None
    layout_data_json: Optional[Dict[str, Any]] = None
    special_requirements: Optional[str] = None
    fire_warnings_json: Optional[List[Any]] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ComboConfig(BaseModel):
    """道具組合選擇。每個 combo 可開關，部分有模式選項。"""
    # A. 必備組合
    checkout: bool = True                       # 收銀組合
    checkout_mode: str = "shared"               # shared(共用) | independent(獨立)
    gacha: bool = True                          # 扭蛋組合（大扭蛋+獎項櫃+兌幣機）
    small_gacha: bool = True                    # 小扭蛋排（3-5台排一排）
    wall_shelves: bool = True                   # 沿牆商品牆（木層架連續排列）
    # B. 常見組合
    photo_booth: bool = True                    # 拍貼體驗區（拍貼機+鏡子+FRP背景）
    center_island: bool = True                  # 中央島台（流水台+網格層板台）
    entrance_landmark: bool = True              # 入口地標（FRP/充氣偶+主視覺）
    brand_boundary: bool = False                # 品牌分界標示（多品牌時自動啟用）
    # C. 選配組合
    frp_photo_spots: bool = True                # FRP打卡點（分散在動線上讓人停留拍照）
    diy_zone: bool = False                      # DIY體驗區（手機殼機+桌椅）
    projection_zone: bool = False               # 互動投影區


class GenerateRequest(BaseModel):
    selected_ips: Optional[List[str]] = None
    layout_mode: Optional[str] = "grid"  # grid | loop | serpentine
    aisle_width_cm: Optional[int] = 140  # 走道寬度（彈性範圍 120-150cm）
    strategy: Optional[str] = "department_store"  # department_store | standalone_venue
    reference_case_id: Optional[str] = None  # 參考歷史案例 ID
    combo_config: Optional[ComboConfig] = None  # 道具組合選擇


class PlacedPropOut(BaseModel):
    prop_id: str
    name: str
    x_cm: float
    y_cm: float
    zone_ip: str
    rotated: bool
    width_cm: float
    depth_cm: float
    function_tag: str = ""
    availability: str = "available"  # available | unavailable | not_found


class CaseOut(BaseModel):
    case_id: str
    event_name: str
    layout_mode: str
    aisle_width_cm: float
    brands: List[str]
    venue_area_m2: float
    props_count: int


class GenerateResponse(BaseModel):
    placed_props: List[PlacedPropOut]
    fire_warnings: List[Dict[str, Any]]
    strategy: str = "department_store"
    wall_placed_count: int = 0


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectCreate, db: Session = Depends(get_db)):
    venue = db.query(Venue).filter(Venue.id == body.venue_id).first()
    if not venue:
        raise HTTPException(status_code=404, detail="Venue not found")
    project = Project(**body.model_dump())
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@router.get("", response_model=List[ProjectOut])
def list_projects(db: Session = Depends(get_db)):
    return db.query(Project).all()


@router.get("/cases", response_model=List[CaseOut])
def get_cases():
    """列出所有可用的歷史案例。"""
    from engine.layout_engine import list_cases as engine_list_cases
    cases_dir = _REPO_ROOT / "engine" / "cases"
    cases = engine_list_cases(cases_dir)
    return [
        CaseOut(
            case_id=c.case_id,
            event_name=c.event_name,
            layout_mode=c.layout_mode,
            aisle_width_cm=c.aisle_width_cm,
            brands=c.brands,
            venue_area_m2=(c.venue_width_cm * c.venue_depth_cm) / 10000,
            props_count=len(c.props_used),
        )
        for c in cases
    ]


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: str, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: str, body: ProjectUpdate, db: Session = Depends(get_db)
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    update_data = body.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(project, key, value)
    db.commit()
    db.refresh(project)
    return project


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: str, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    db.delete(project)
    db.commit()


@router.post("/{project_id}/generate", response_model=GenerateResponse)
def generate_layout(
    project_id: str,
    body: GenerateRequest,
    db: Session = Depends(get_db),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    venue_row = db.query(Venue).filter(Venue.id == project.venue_id).first()
    if not venue_row:
        raise HTTPException(status_code=404, detail="Venue not found")

    from engine.layout_engine import Venue as EngineVenue
    from engine.layout_engine import (
        layout, load_props, PlacementStrategy,
        layout_from_case, load_case, list_cases as engine_list_cases,
    )
    from engine.fire_safety_rules import check_all as fire_check_all

    dims = venue_row.dimensions_json or {}

    # --- Build dynamic IP zones and selected IPs from ip_config_json ---
    ip_config = project.ip_config_json or {}
    brands = ip_config.get("brands", [])
    selected_prop_ids: Optional[List[str]] = ip_config.get("selected_prop_ids")

    if brands:
        # Build ip_zones dynamically from brand ratios
        _BRAND_COLORS = {
            "miffy": "#FFF3E0",
            "moomin": "#E8F5E9",
            "snoopy": "#E3F2FD",
            "sanrio": "#FCE4EC",
            "brunch_brother": "#F3E5F5",
        }
        ip_zones = [
            {
                "ip": b["key"],
                "area_ratio": b.get("ratio", 1),
                "color": _BRAND_COLORS.get(b["key"], "#FFFFFF"),
            }
            for b in brands
        ]
        selected_ips = [b["key"] for b in brands]
    else:
        # Fall back to venue defaults / request body
        ip_zones = venue_row.ip_zones_json or []
        selected_ips = body.selected_ips

    venue_raw = {
        "venue_id": venue_row.id,
        "name": venue_row.name,
        "dimensions": dims,
        "entrances": venue_row.entrances_json or [],
        "obstacles": venue_row.obstacles_json or [],
        "ip_zones": ip_zones,
        "electrical": venue_row.electrical_json or {},
    }
    venue = EngineVenue(
        venue_id=venue_row.id,
        name=venue_row.name,
        width_cm=dims.get("width_cm", 0),
        depth_cm=dims.get("depth_cm", 0),
        entrances=venue_row.entrances_json or [],
        obstacles=venue_row.obstacles_json or [],
        ip_zones=ip_zones,
        electrical=venue_row.electrical_json or {},
        raw=venue_raw,
    )

    # 營運策略
    strategy = PlacementStrategy(body.strategy or "department_store")

    # 道具組合配置
    from engine.layout_engine import ComboConfig as EngineComboConfig
    engine_combo = None
    if body.combo_config:
        cc = body.combo_config
        engine_combo = EngineComboConfig(
            checkout=cc.checkout, checkout_mode=cc.checkout_mode,
            gacha=cc.gacha, small_gacha=cc.small_gacha,
            wall_shelves=cc.wall_shelves, photo_booth=cc.photo_booth,
            center_island=cc.center_island, entrance_landmark=cc.entrance_landmark,
            brand_boundary=cc.brand_boundary,
            frp_photo_spots=cc.frp_photo_spots,
            diy_zone=cc.diy_zone, projection_zone=cc.projection_zone,
        )

    csv_path = _REPO_ROOT / "道具清單-5大維度.csv"

    # 參考歷史案例模式
    if body.reference_case_id:
        cases_dir = _REPO_ROOT / "engine" / "cases"
        case_path = cases_dir / f"{body.reference_case_id}.json"
        if not case_path.exists():
            raise HTTPException(status_code=404, detail=f"Case not found: {body.reference_case_id}")
        case = load_case(case_path)
        props = load_props(csv_path, include_all=True)
        placed = layout_from_case(case, venue, props, strategy=strategy)
    else:
        props = load_props(csv_path)
        if selected_prop_ids:
            prop_id_set = set(selected_prop_ids)
            props = [
                p for p in props
                if p.prop_id in prop_id_set or p.ip_affinity.strip() == "通用"
            ]
        placed = layout(
            venue, props,
            selected_ips=selected_ips,
            layout_mode=body.layout_mode or "grid",
            aisle_width_cm=body.aisle_width_cm or 140,
            strategy=strategy,
            combo=engine_combo,
        )

    placed_out = [
        PlacedPropOut(
            prop_id=pp.prop.prop_id,
            name=pp.prop.name,
            x_cm=pp.x_cm,
            y_cm=pp.y_cm,
            zone_ip=pp.zone_ip,
            rotated=pp.rotated,
            width_cm=pp.prop.depth_cm if pp.rotated else pp.prop.width_cm,
            depth_cm=pp.prop.width_cm if pp.rotated else pp.prop.depth_cm,
            function_tag=pp.prop.function_tag,
            availability=pp.prop.availability.value,
        )
        for pp in placed
    ]

    wall_count = sum(1 for pp in placed
                     if hasattr(pp.prop, 'function_tag')
                     and ("壁欄" in pp.prop.function_tag or "壁面結構" in pp.prop.function_tag))

    fire_warnings = fire_check_all(venue_raw, [])
    fire_warnings_dicts = [
        {
            "code": w.code,
            "severity": w.severity.value,
            "title": w.title,
            "message": w.message,
            "regulation": w.regulation,
            "suggestion": w.suggestion,
        }
        for w in fire_warnings
    ]

    layout_data = {
        "placed_props": [p.model_dump() for p in placed_out],
        "strategy": strategy.value,
    }
    project.layout_data_json = layout_data
    project.fire_warnings_json = fire_warnings_dicts
    db.commit()
    db.refresh(project)

    return GenerateResponse(
        placed_props=placed_out,
        fire_warnings=fire_warnings_dicts,
        strategy=strategy.value,
        wall_placed_count=wall_count,
    )
