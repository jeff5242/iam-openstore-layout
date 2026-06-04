from typing import Optional

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Prop(Base):
    __tablename__ = "props"

    prop_id: Mapped[str] = mapped_column(String, primary_key=True)
    category: Mapped[Optional[str]] = mapped_column("類別", String, nullable=True)
    name: Mapped[Optional[str]] = mapped_column("名稱", String, nullable=True)
    available_qty: Mapped[Optional[str]] = mapped_column("可用數量", String, nullable=True)
    length_cm: Mapped[Optional[str]] = mapped_column("長_cm", String, nullable=True)
    width_cm: Mapped[Optional[str]] = mapped_column("寬_cm", String, nullable=True)
    height_cm: Mapped[Optional[str]] = mapped_column("高_cm", String, nullable=True)
    function_tag: Mapped[Optional[str]] = mapped_column("功能標籤", String, nullable=True)
    voltage_v: Mapped[Optional[str]] = mapped_column("電壓_V", String, nullable=True)
    power_w: Mapped[Optional[str]] = mapped_column("功率_W", String, nullable=True)
    current_a: Mapped[Optional[str]] = mapped_column("電流_A", String, nullable=True)
    ip_affinity: Mapped[Optional[str]] = mapped_column("IP適配度", String, nullable=True)
    stock_status: Mapped[Optional[str]] = mapped_column("庫存狀態", String, nullable=True)
    purchase_date: Mapped[Optional[str]] = mapped_column("購入年月", String, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column("注意事項", Text, nullable=True)
    fire_retardant: Mapped[Optional[str]] = mapped_column("防火材質", String, nullable=True)
    usage_type: Mapped[Optional[str]] = mapped_column("使用類型", String, nullable=True)
    recommended_usage: Mapped[Optional[str]] = mapped_column(
        "建議使用次數_或_保固年限", String, nullable=True
    )
    mobility: Mapped[Optional[str]] = mapped_column("可移動性", String, nullable=True)
    image_url: Mapped[Optional[str]] = mapped_column("圖片網址", String, nullable=True)
