from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.prop import Prop

router = APIRouter(prefix="/props", tags=["props"])


class PropOut(BaseModel):
    model_config = {"from_attributes": True}

    prop_id: str
    category: Optional[str] = None
    name: Optional[str] = None
    available_qty: Optional[str] = None
    length_cm: Optional[str] = None
    width_cm: Optional[str] = None
    height_cm: Optional[str] = None
    function_tag: Optional[str] = None
    voltage_v: Optional[str] = None
    power_w: Optional[str] = None
    current_a: Optional[str] = None
    ip_affinity: Optional[str] = None
    stock_status: Optional[str] = None
    purchase_date: Optional[str] = None
    notes: Optional[str] = None
    fire_retardant: Optional[str] = None
    usage_type: Optional[str] = None
    recommended_usage: Optional[str] = None
    mobility: Optional[str] = None
    image_url: Optional[str] = None


class PropUpdate(BaseModel):
    category: Optional[str] = None
    name: Optional[str] = None
    available_qty: Optional[str] = None
    length_cm: Optional[str] = None
    width_cm: Optional[str] = None
    height_cm: Optional[str] = None
    function_tag: Optional[str] = None
    voltage_v: Optional[str] = None
    power_w: Optional[str] = None
    current_a: Optional[str] = None
    ip_affinity: Optional[str] = None
    stock_status: Optional[str] = None
    purchase_date: Optional[str] = None
    notes: Optional[str] = None
    fire_retardant: Optional[str] = None
    usage_type: Optional[str] = None
    recommended_usage: Optional[str] = None
    mobility: Optional[str] = None
    image_url: Optional[str] = None


@router.get("", response_model=List[PropOut])
def list_props(
    category: Optional[str] = Query(None, description="Filter by category (類別)"),
    db: Session = Depends(get_db),
):
    query = db.query(Prop)
    if category:
        query = query.filter(Prop.category == category)
    return query.all()


@router.get("/{prop_id}", response_model=PropOut)
def get_prop(prop_id: str, db: Session = Depends(get_db)):
    prop = db.query(Prop).filter(Prop.prop_id == prop_id).first()
    if not prop:
        raise HTTPException(status_code=404, detail="Prop not found")
    return prop


@router.patch("/{prop_id}", response_model=PropOut)
def update_prop(prop_id: str, body: PropUpdate, db: Session = Depends(get_db)):
    prop = db.query(Prop).filter(Prop.prop_id == prop_id).first()
    if not prop:
        raise HTTPException(status_code=404, detail="Prop not found")
    update_data = body.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(prop, key, value)
    db.commit()
    db.refresh(prop)
    return prop
