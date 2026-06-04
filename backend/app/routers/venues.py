from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.venue import Venue

router = APIRouter(prefix="/venues", tags=["venues"])


class VenueCreate(BaseModel):
    name: str
    dimensions_json: Optional[Dict[str, Any]] = None
    entrances_json: Optional[List[Any]] = None
    obstacles_json: Optional[List[Any]] = None
    electrical_json: Optional[Dict[str, Any]] = None
    ip_zones_json: Optional[List[Any]] = None
    wall_segments_json: Optional[List[Any]] = None
    floor_plan_url: Optional[str] = None


class VenueUpdate(BaseModel):
    name: Optional[str] = None
    dimensions_json: Optional[Dict[str, Any]] = None
    entrances_json: Optional[List[Any]] = None
    obstacles_json: Optional[List[Any]] = None
    electrical_json: Optional[Dict[str, Any]] = None
    ip_zones_json: Optional[List[Any]] = None
    wall_segments_json: Optional[List[Any]] = None
    floor_plan_url: Optional[str] = None


class VenueOut(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    name: str
    dimensions_json: Optional[Dict[str, Any]] = None
    entrances_json: Optional[List[Any]] = None
    obstacles_json: Optional[List[Any]] = None
    electrical_json: Optional[Dict[str, Any]] = None
    ip_zones_json: Optional[List[Any]] = None
    wall_segments_json: Optional[List[Any]] = None
    floor_plan_url: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


@router.post("", response_model=VenueOut, status_code=201)
def create_venue(body: VenueCreate, db: Session = Depends(get_db)):
    venue = Venue(**body.model_dump())
    db.add(venue)
    db.commit()
    db.refresh(venue)
    return venue


@router.get("", response_model=List[VenueOut])
def list_venues(db: Session = Depends(get_db)):
    return db.query(Venue).all()


@router.get("/{venue_id}", response_model=VenueOut)
def get_venue(venue_id: str, db: Session = Depends(get_db)):
    venue = db.query(Venue).filter(Venue.id == venue_id).first()
    if not venue:
        raise HTTPException(status_code=404, detail="Venue not found")
    return venue


@router.patch("/{venue_id}", response_model=VenueOut)
def update_venue(venue_id: str, body: VenueUpdate, db: Session = Depends(get_db)):
    venue = db.query(Venue).filter(Venue.id == venue_id).first()
    if not venue:
        raise HTTPException(status_code=404, detail="Venue not found")
    update_data = body.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(venue, key, value)
    db.commit()
    db.refresh(venue)
    return venue


@router.delete("/{venue_id}", status_code=204)
def delete_venue(venue_id: str, db: Session = Depends(get_db)):
    venue = db.query(Venue).filter(Venue.id == venue_id).first()
    if not venue:
        raise HTTPException(status_code=404, detail="Venue not found")
    db.delete(venue)
    db.commit()
