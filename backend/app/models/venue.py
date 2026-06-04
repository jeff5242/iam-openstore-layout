import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Venue(Base):
    __tablename__ = "venues"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=lambda: str(uuid.uuid4())
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    dimensions_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    entrances_json: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    obstacles_json: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    electrical_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    ip_zones_json: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    wall_segments_json: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    floor_plan_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
