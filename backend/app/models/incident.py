from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.db import Base
from app.models.knowledge import new_id


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class IncidentRecord(Base):
    """Incident history, drafts, and locally created ServiceNow incidents."""

    __tablename__ = "incident_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    number: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    short_description: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(80), default="Inquiry / Help")
    subcategory: Mapped[str | None] = mapped_column(String(80), nullable=True)
    severity: Mapped[str] = mapped_column(String(24), default="Moderate", index=True)
    priority: Mapped[str] = mapped_column(String(24), default="3 - Moderate", index=True)
    state: Mapped[str] = mapped_column(String(24), default="New", index=True)
    impact: Mapped[str] = mapped_column(String(24), default="Medium")
    urgency: Mapped[str] = mapped_column(String(24), default="Medium")
    assignment_group: Mapped[str] = mapped_column(String(120), default="Service Desk", index=True)
    assigned_to: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    caller: Mapped[str] = mapped_column(String(120), default="System")
    cmdb_ci: Mapped[str | None] = mapped_column(String(160), nullable=True)
    resolution_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    work_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    sla_breached: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    source: Mapped[str] = mapped_column(String(24), default="excel", index=True)
    mode: Mapped[str] = mapped_column(String(16), default="history")
    servicenow_sys_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    servicenow_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_file: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_row: Mapped[int | None] = mapped_column(Integer, nullable=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
