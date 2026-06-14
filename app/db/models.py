"""SQLAlchemy ORM models for schema generation and migrations."""

from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    Boolean, CheckConstraint, Column, DateTime, Enum, Integer,
    JSON, String, text,
)
from sqlalchemy.dialects.postgresql import UUID

from app.db.sqlalchemy_base import Base


class SanctionsEntry(Base):
    __tablename__ = "sanctions_entries"
    __table_args__ = {
        "postgresql_partition_by": "LIST (list_id)",
    }

    entry_id = Column(String(64), primary_key=True)
    list_id = Column(String(32), nullable=False)
    list_version = Column(DateTime(timezone=True), nullable=False)
    entry_type = Column(String(16), nullable=False)
    entry_data = Column(JSON, nullable=False)
    normalized_data = Column(JSON, nullable=False)
    is_active = Column(Boolean, nullable=False, server_default=text("TRUE"))
    ingested_at = Column(DateTime(timezone=True), nullable=False, server_default=text("NOW()"))

    __table_args__ = (
        CheckConstraint(
            "entry_type IN ('INDIVIDUAL', 'ENTITY')",
            name="ck_entry_type",
        ),
    )


class ScreeningAuditLog(Base):
    __tablename__ = "screening_audit_log"
    __table_args__ = {
        "postgresql_partition_by": "RANGE (screened_at)",
    }

    audit_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    request_id = Column(UUID(as_uuid=True), nullable=False)
    client_ref = Column(String(128))
    screened_at = Column(DateTime(timezone=True), nullable=False, server_default=text("NOW()"))
    subject_snapshot = Column(JSON, nullable=False)
    engine_version = Column(String(32), nullable=False)
    algorithm_config = Column(JSON, nullable=False)
    matches = Column(JSON, nullable=False)
    final_disposition = Column(String(16), nullable=False)
    processing_ms = Column(Integer, nullable=False)
