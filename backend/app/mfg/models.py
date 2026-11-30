"""Manufacturing foundation tables. Prefix mfg_. Bytes are not stored here."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, CHAR, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

REVISION_STATUSES = ("draft", "in_review", "approved", "superseded", "archived")


class MfgPermission(Base):
    __tablename__ = "mfg_permissions"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)


class MfgRole(Base):
    __tablename__ = "mfg_roles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)

    permissions: Mapped[list[MfgPermission]] = relationship(secondary="mfg_role_permissions")


class MfgRolePermission(Base):
    __tablename__ = "mfg_role_permissions"

    role_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mfg_roles.id", ondelete="CASCADE"), primary_key=True
    )
    permission_id: Mapped[int] = mapped_column(
        ForeignKey("mfg_permissions.id", ondelete="CASCADE"), primary_key=True
    )


class MfgUserRole(Base):
    __tablename__ = "mfg_user_roles"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mfg_roles.id", ondelete="CASCADE"), primary_key=True
    )
    granted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgUnit(Base):
    __tablename__ = "mfg_units"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    system: Mapped[str] = mapped_column(String(20), nullable=False)
    dimension: Mapped[str] = mapped_column(String(20), nullable=False)
    to_base_factor: Mapped[float] = mapped_column(Numeric(18, 8), nullable=False)


class MfgStorageLocation(Base):
    __tablename__ = "mfg_storage_locations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("mfg_storage_locations.id", ondelete="RESTRICT")
    )
    code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="bin")
    notes: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class MfgSupplier(Base):
    __tablename__ = "mfg_suppliers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str | None] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    contact_name: Mapped[str | None] = mapped_column(String(255))
    email: Mapped[str | None] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(40))
    notes: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgFileCategory(Base):
    __tablename__ = "mfg_file_categories"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    extensions: Mapped[list[str]] = mapped_column(ARRAY(String(16)), nullable=False)
    max_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sniff: Mapped[str] = mapped_column(String(20), nullable=False, default="proprietary")


class MfgFile(Base):
    __tablename__ = "mfg_files"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    category_id: Mapped[int] = mapped_column(ForeignKey("mfg_file_categories.id", ondelete="RESTRICT"), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    category: Mapped[MfgFileCategory] = relationship()
    versions: Mapped[list[MfgFileVersion]] = relationship(back_populates="file", order_by="MfgFileVersion.version_number")
    tags: Mapped[list[MfgTag]] = relationship(secondary="mfg_file_tag_links")


class MfgFileVersion(Base):
    __tablename__ = "mfg_file_versions"
    __table_args__ = (
        UniqueConstraint("file_id", "version_number", name="uq_mfg_file_version_number"),
        UniqueConstraint("file_id", "revision_label", name="uq_mfg_file_revision_label"),
        CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'superseded', 'archived')",
            name="ck_mfg_file_version_status",
        ),
        CheckConstraint(
            "file_role IN ('master_source', 'derived_production', 'preview', 'reference')",
            name="ck_mfg_file_version_role",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_files.id", ondelete="RESTRICT"), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    revision_label: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    file_role: Mapped[str] = mapped_column(String(32), nullable=False, default="master_source")
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(CHAR(64), nullable=False, index=True)
    preview_meta: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)

    file: Mapped[MfgFile] = relationship(back_populates="versions")


class MfgTag(Base):
    __tablename__ = "mfg_tags"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)


class MfgFileTagLink(Base):
    __tablename__ = "mfg_file_tag_links"

    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_files.id", ondelete="CASCADE"), primary_key=True)
    tag_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_tags.id", ondelete="CASCADE"), primary_key=True)


class MfgFileRelation(Base):
    __tablename__ = "mfg_file_relations"
    __table_args__ = (
        UniqueConstraint("source_version_id", "derived_version_id", name="uq_mfg_file_relation_pair"),
        CheckConstraint("source_version_id <> derived_version_id", name="ck_mfg_file_relation_distinct"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mfg_file_versions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    derived_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mfg_file_versions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgFileAssociation(Base):
    """Polymorphic pin from a file version to a library subject.

    subject_id is validated by trigger mfg_guard_file_association for the subject
    types that exist. Later migrations extend that trigger. Approved versions
    refuse association changes.
    """

    __tablename__ = "mfg_file_associations"
    __table_args__ = (
        UniqueConstraint(
            "file_version_id",
            "subject_type",
            "subject_id",
            "relationship",
            name="uq_mfg_file_association",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    file_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mfg_file_versions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    subject_type: Mapped[str] = mapped_column(String(40), nullable=False)
    subject_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    relationship: Mapped[str] = mapped_column(String(40), nullable=False, default="reference")
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgProviderConnection(Base):
    """Dropbox connection. The refresh token is ciphertext and is never serialized to the API."""

    __tablename__ = "mfg_provider_connections"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    purpose: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(20), nullable=False, default="dropbox")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="disconnected")
    account_id: Mapped[str | None] = mapped_column(String(80))
    account_label: Mapped[str | None] = mapped_column(String(255))
    refresh_token: Mapped[bytes | None] = mapped_column(LargeBinary)
    token_nonce: Mapped[bytes | None] = mapped_column(LargeBinary)
    connected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    quota_used: Mapped[int | None] = mapped_column(BigInteger)
    quota_allocated: Mapped[int | None] = mapped_column(BigInteger)
    quota_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MfgProviderRoot(Base):
    __tablename__ = "mfg_provider_roots"
    __table_args__ = (UniqueConstraint("connection_id", "dropbox_path", name="uq_mfg_provider_root_path"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    connection_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mfg_provider_connections.id", ondelete="CASCADE"), nullable=False
    )
    dropbox_path: Mapped[str] = mapped_column(Text, nullable=False)
    dropbox_id: Mapped[str | None] = mapped_column(String(120))


class MfgOauthState(Base):
    __tablename__ = "mfg_oauth_states"

    state: Mapped[str] = mapped_column(String(80), primary_key=True)
    purpose: Mapped[str] = mapped_column(String(20), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    redirect_uri: Mapped[str] = mapped_column(Text, nullable=False)
    code_verifier: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgStoragePolicy(Base):
    __tablename__ = "mfg_storage_policy"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    default_provider: Mapped[str] = mapped_column(String(20), nullable=False, default="local")


class MfgRemoteFile(Base):
    """Dropbox identity for one file version. Content columns on the version stay immutable."""

    __tablename__ = "mfg_remote_files"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    file_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mfg_file_versions.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    provider: Mapped[str] = mapped_column(String(20), nullable=False, default="dropbox")
    remote_id: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    path: Mapped[str] = mapped_column(Text, nullable=False)
    rev: Mapped[str] = mapped_column(String(120), nullable=False)
    content_hash: Mapped[str | None] = mapped_column(String(128))
    missing: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    deleted_remote: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    archived_locally: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgSyncRun(Base):
    __tablename__ = "mfg_sync_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="running")
    linked: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    drafts_created: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    renamed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    missing: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[str | None] = mapped_column(Text)


class MfgBackupRun(Base):
    __tablename__ = "mfg_backup_runs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    recovery_point: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="running")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    byte_size: Mapped[int | None] = mapped_column(BigInteger)
    sha256: Mapped[str | None] = mapped_column(CHAR(64))
    dropbox_content_hash: Mapped[str | None] = mapped_column(String(128))
    dropbox_path: Mapped[str | None] = mapped_column(Text)
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    error: Mapped[str | None] = mapped_column(Text)


class MfgFolderTemplate(Base):
    __tablename__ = "mfg_folder_templates"
    __table_args__ = (UniqueConstraint("code", "version", name="uq_mfg_folder_template_version"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")


class MfgFolderTemplateDir(Base):
    __tablename__ = "mfg_folder_template_dirs"
    __table_args__ = (UniqueConstraint("template_id", "parent_id", "name", name="uq_mfg_folder_template_dir_name"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    template_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("mfg_folder_templates.id", ondelete="CASCADE"), nullable=False)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("mfg_folder_template_dirs.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    cost_restricted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    protected_release: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class MfgBrandingCustomer(Base):
    __tablename__ = "mfg_branding_customers"
    __table_args__ = (
        UniqueConstraint("code", name="uq_mfg_branding_customer_code"),
        CheckConstraint(
            "customer_type IN ('individual', 'business', 'organization', 'internal')",
            name="ck_mfg_branding_customer_type",
        ),
        CheckConstraint("status IN ('active', 'inactive', 'archived')", name="ck_mfg_branding_customer_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    legal_name: Mapped[str | None] = mapped_column(String(200))
    customer_type: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    website: Mapped[str | None] = mapped_column(String(300))
    notes: Mapped[str | None] = mapped_column(Text)
    logo_file_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("mfg_files.id", ondelete="SET NULL"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), unique=True)
    dropbox_id: Mapped[str | None] = mapped_column(String(120))
    dropbox_path: Mapped[str | None] = mapped_column(Text)
    template_version: Mapped[int | None] = mapped_column(Integer)
    sync_status: Mapped[str] = mapped_column(String(20), nullable=False, default="none")
    sync_error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    contacts: Mapped[list["MfgBrandingContact"]] = relationship(back_populates="customer", cascade="all, delete-orphan")
    addresses: Mapped[list["MfgBrandingAddress"]] = relationship(back_populates="customer", cascade="all, delete-orphan")


class MfgBrandingContact(Base):
    __tablename__ = "mfg_branding_contacts"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_branding_customers.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str | None] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(40))
    role_label: Mapped[str | None] = mapped_column(String(80))
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    customer: Mapped[MfgBrandingCustomer] = relationship(back_populates="contacts")


class MfgBrandingAddress(Base):
    __tablename__ = "mfg_branding_addresses"
    __table_args__ = (UniqueConstraint("customer_id", "kind", name="uq_mfg_branding_address_kind"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_branding_customers.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    line1: Mapped[str] = mapped_column(String(200), nullable=False)
    line2: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str | None] = mapped_column(String(80))
    region: Mapped[str | None] = mapped_column(String(80))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    country: Mapped[str | None] = mapped_column(String(80))
    customer: Mapped[MfgBrandingCustomer] = relationship(back_populates="addresses")


class MfgBrandingAudit(Base):
    __tablename__ = "mfg_branding_audit"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_branding_customers.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgBrandingFile(Base):
    """One stored file may be linked to more than one customer. The bytes stay where they are."""

    __tablename__ = "mfg_branding_files"
    __table_args__ = (UniqueConstraint("customer_id", "file_id", name="uq_mfg_branding_file"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_branding_customers.id", ondelete="CASCADE"), nullable=False, index=True)
    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_files.id", ondelete="RESTRICT"), nullable=False)
    folder_label: Mapped[str | None] = mapped_column(String(200))


class MfgBrandingDesign(Base):
    __tablename__ = "mfg_branding_designs"
    __table_args__ = (UniqueConstraint("customer_id", "design_code", name="uq_mfg_branding_design_code"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_branding_customers.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    design_code: Mapped[str] = mapped_column(String(40), nullable=False)
    width_mm: Mapped[float | None] = mapped_column(Numeric(10, 2))
    height_mm: Mapped[float | None] = mapped_column(Numeric(10, 2))
    stitch_count: Mapped[int | None] = mapped_column(Integer)
    color_count: Mapped[int | None] = mapped_column(Integer)
    thread_sequence: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    placement: Mapped[str | None] = mapped_column(Text)
    approval_status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    revision_label: Mapped[str] = mapped_column(String(40), nullable=False, default="1")
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class MfgBrandingDesignFile(Base):
    __tablename__ = "mfg_branding_design_files"
    __table_args__ = (UniqueConstraint("design_id", "file_id", "role", name="uq_mfg_branding_design_file_role"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    design_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_branding_designs.id", ondelete="CASCADE"), nullable=False)
    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_files.id", ondelete="RESTRICT"), nullable=False)
    role: Mapped[str] = mapped_column(String(40), nullable=False)


class MfgBrandingAssociation(Base):
    __tablename__ = "mfg_branding_associations"
    __table_args__ = (UniqueConstraint("customer_id", "kind", "target_id", name="uq_mfg_branding_association"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_branding_customers.id", ondelete="CASCADE"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    target_id: Mapped[str] = mapped_column(String(80), nullable=False)
    label: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


# Keep a server default available for raw SQL tests.
MFG_UUID_DEFAULT = text("gen_random_uuid()")
