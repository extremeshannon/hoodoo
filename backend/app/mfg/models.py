"""Manufacturing foundation tables. Prefix mfg_. Bytes are not stored here."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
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
    barcode: Mapped[str | None] = mapped_column(String(80))
    photo_file_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_files.id", ondelete="SET NULL"))
    notes: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    inventoried_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    inventoried_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class MfgSupplier(Base):
    __tablename__ = "mfg_suppliers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str | None] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    contact_name: Mapped[str | None] = mapped_column(String(255))
    email: Mapped[str | None] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(40))
    address: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    payment_terms: Mapped[str] = mapped_column(String(30), nullable=False, default="due_on_receipt", server_default="due_on_receipt")
    account_number: Mapped[str | None] = mapped_column(String(80))
    website: Mapped[str | None] = mapped_column(String(255))
    category: Mapped[str | None] = mapped_column(String(30))
    division: Mapped[str] = mapped_column(String(20), nullable=False, default="forge", server_default="forge")  # fills in new orders and invoices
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
    kind: Mapped[str] = mapped_column(String(40), nullable=False, default="derived_from")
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


class MfgSyncState(Base):
    """Singleton row (id=1): Dropbox cursors and in-run resume checkpoint."""

    __tablename__ = "mfg_sync_state"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    dropbox_cursors: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    checkpoint: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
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
    web_access: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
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


class MfgProductCategory(Base):
    __tablename__ = "mfg_product_categories"
    __table_args__ = (
        UniqueConstraint("code", name="uq_mfg_product_category_code"),
        CheckConstraint("status IN ('active', 'archived')", name="ck_mfg_product_category_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_product_categories.id", ondelete="RESTRICT"))
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    template_code: Mapped[str] = mapped_column(String(40), nullable=False, default="product")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    children: Mapped[list["MfgProductCategory"]] = relationship(back_populates="parent")
    parent: Mapped["MfgProductCategory | None"] = relationship(back_populates="children", remote_side="MfgProductCategory.id")


class MfgProduct(Base):
    """Manufacturing product. It is not a storefront listing and is never published from here."""

    __tablename__ = "mfg_products"
    __table_args__ = (
        UniqueConstraint("code", name="uq_mfg_product_code"),
        CheckConstraint(
            "product_type IN ('manufactured', 'purchased', 'blank', 'subassembly', 'custom', 'prototype')",
            name="ck_mfg_product_type",
        ),
        CheckConstraint(
            "fulfillment_type IN ('stocked', 'made_to_order', 'configured', 'quote_required')",
            name="ck_mfg_product_fulfillment",
        ),
        CheckConstraint("status IN ('active', 'inactive', 'archived')", name="ck_mfg_product_status"),
        CheckConstraint(
            "manufacturing_status IN ('development', 'ready', 'on_hold', 'discontinued')",
            name="ck_mfg_product_mfg_status",
        ),
        CheckConstraint(
            "lifecycle_stage IN ('concept', 'in_work', 'sample', 'production', 'on_hold', 'archived')",
            name="ck_mfg_product_lifecycle",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_product_categories.id", ondelete="RESTRICT"), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    specifications: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    product_type: Mapped[str] = mapped_column(String(20), nullable=False)
    fulfillment_type: Mapped[str] = mapped_column(String(20), nullable=False)
    unit_id: Mapped[int | None] = mapped_column(ForeignKey("mfg_units.id", ondelete="RESTRICT"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    manufacturing_status: Mapped[str] = mapped_column(String(20), nullable=False, default="development")
    lifecycle_stage: Mapped[str] = mapped_column(String(32), nullable=False, default="concept")
    stage_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stage_changed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    audience_for: Mapped[str | None] = mapped_column(String(20))
    apparel_fit: Mapped[str | None] = mapped_column(String(40))
    sleeve_construction: Mapped[str | None] = mapped_column(String(40))
    sleeve_length: Mapped[str | None] = mapped_column(String(20))
    apparel_hem: Mapped[str | None] = mapped_column(String(40))
    pocket: Mapped[str | None] = mapped_column(String(40))
    collar_options: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb"))
    default_collar: Mapped[str | None] = mapped_column(String(20))
    id_category_mismatch: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    organization_stage: Mapped[str | None] = mapped_column(String(20))
    enabled_subjects: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb"))
    notes: Mapped[str | None] = mapped_column(Text)
    dropbox_id: Mapped[str | None] = mapped_column(String(120))
    dropbox_path: Mapped[str | None] = mapped_column(Text)
    template_version: Mapped[int | None] = mapped_column(Integer)
    sync_status: Mapped[str] = mapped_column(String(20), nullable=False, default="none")
    sync_error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    category: Mapped[MfgProductCategory] = relationship()
    options: Mapped[list["MfgProductOption"]] = relationship(back_populates="product", cascade="all, delete-orphan")
    variants: Mapped[list["MfgProductVariant"]] = relationship(back_populates="product")


class MfgProductChangeLog(Base):
    __tablename__ = "mfg_product_change_log"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_products.id", ondelete="CASCADE"), nullable=False, index=True)
    field: Mapped[str] = mapped_column(String(80), nullable=False)
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    changed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgProductAudit(Base):
    __tablename__ = "mfg_product_audit"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_products.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgProductOption(Base):
    __tablename__ = "mfg_product_options"
    __table_args__ = (UniqueConstraint("product_id", "code", name="uq_mfg_product_option_code"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_products.id", ondelete="CASCADE"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    product: Mapped[MfgProduct] = relationship(back_populates="options")
    values: Mapped[list["MfgProductOptionValue"]] = relationship(back_populates="option", cascade="all, delete-orphan")


class MfgProductOptionValue(Base):
    __tablename__ = "mfg_product_option_values"
    __table_args__ = (UniqueConstraint("option_id", "code", name="uq_mfg_product_option_value_code"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    option_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_product_options.id", ondelete="CASCADE"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    option: Mapped[MfgProductOption] = relationship(back_populates="values")


class MfgProductVariant(Base):
    __tablename__ = "mfg_product_variants"
    __table_args__ = (
        UniqueConstraint("sku", name="uq_mfg_product_variant_sku"),
        UniqueConstraint("product_id", "combination_key", name="uq_mfg_product_variant_combination"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False, index=True)
    sku: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    combination_key: Mapped[str | None] = mapped_column(String(400))
    dropbox_id: Mapped[str | None] = mapped_column(String(120))
    dropbox_path: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    product: Mapped[MfgProduct] = relationship(back_populates="variants")
    selections: Mapped[list["MfgVariantOptionValue"]] = relationship(back_populates="variant", cascade="all, delete-orphan")


class MfgVariantOptionValue(Base):
    __tablename__ = "mfg_variant_option_values"
    __table_args__ = (UniqueConstraint("variant_id", "option_id", name="uq_mfg_variant_one_value_per_option"),)

    variant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_product_variants.id", ondelete="CASCADE"), primary_key=True)
    option_value_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_product_option_values.id", ondelete="RESTRICT"), primary_key=True)
    option_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_product_options.id", ondelete="RESTRICT"), nullable=False)

    variant: Mapped[MfgProductVariant] = relationship(back_populates="selections")
    value: Mapped[MfgProductOptionValue] = relationship()


class MfgProductRevision(Base):
    __tablename__ = "mfg_product_revisions"
    __table_args__ = (
        UniqueConstraint("product_id", "revision_number", name="uq_mfg_product_revision_number"),
        CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'superseded', 'archived')",
            name="ck_mfg_product_revision_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False, index=True)
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    change_notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    effective_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MfgProductFile(Base):
    """Shared product file. The same manufacturing file can also be linked elsewhere."""

    __tablename__ = "mfg_product_files"
    __table_args__ = (UniqueConstraint("product_id", "file_id", "role", name="uq_mfg_product_file_role"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False, index=True)
    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_files.id", ondelete="RESTRICT"), nullable=False)
    role: Mapped[str] = mapped_column(String(40), nullable=False)
    organization_stage: Mapped[str | None] = mapped_column(String(20))


class MfgVariantFile(Base):
    """Variant override. Absence of a role means the variant uses the product files for that role."""

    __tablename__ = "mfg_variant_files"
    __table_args__ = (UniqueConstraint("variant_id", "file_id", "role", name="uq_mfg_variant_file_role"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    variant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_product_variants.id", ondelete="CASCADE"), nullable=False, index=True)
    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_files.id", ondelete="RESTRICT"), nullable=False)
    role: Mapped[str] = mapped_column(String(40), nullable=False)
    organization_stage: Mapped[str | None] = mapped_column(String(20))


class MfgRevisionFile(Base):
    """Exact file version pinned by an approved revision. Later uploads do not move this pin."""

    __tablename__ = "mfg_revision_files"
    __table_args__ = (UniqueConstraint("revision_id", "file_version_id", "role", name="uq_mfg_revision_file_pin"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    revision_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_product_revisions.id", ondelete="RESTRICT"), nullable=False, index=True)
    file_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_file_versions.id", ondelete="RESTRICT"), nullable=False)
    role: Mapped[str] = mapped_column(String(40), nullable=False)


class MfgProductRetailLink(Base):
    __tablename__ = "mfg_product_retail_links"
    __table_args__ = (
        UniqueConstraint("product_id", "retail_product_id", name="uq_mfg_product_retail"),
        UniqueConstraint("retail_product_id", name="uq_mfg_retail_product_once"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False, index=True)
    retail_product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgVariantRetailLink(Base):
    __tablename__ = "mfg_variant_retail_links"
    __table_args__ = (
        UniqueConstraint("variant_id", "retail_variant_id", name="uq_mfg_variant_retail"),
        UniqueConstraint("retail_variant_id", name="uq_mfg_retail_variant_once"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    variant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_product_variants.id", ondelete="CASCADE"), nullable=False, index=True)
    retail_variant_id: Mapped[int] = mapped_column(ForeignKey("product_variants.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgProductCustomer(Base):
    """A manufactured product may be decorated for more than one branding customer."""

    __tablename__ = "mfg_product_customers"
    __table_args__ = (UniqueConstraint("product_id", "customer_id", name="uq_mfg_product_customer"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False, index=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_branding_customers.id", ondelete="RESTRICT"), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgProductComponentSlot(Base):
    """Reserved for a later bill of materials. Quantity and cost are not calculated here."""

    __tablename__ = "mfg_product_component_slots"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_products.id", ondelete="CASCADE"), nullable=False, index=True)
    variant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_product_variants.id", ondelete="CASCADE"))
    component_product_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_products.id", ondelete="RESTRICT"))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgProductLifecycleEvent(Base):
    __tablename__ = "mfg_product_lifecycle_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False, index=True)
    from_stage: Mapped[str | None] = mapped_column(String(32))
    to_stage: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgChecklistTemplate(Base):
    __tablename__ = "mfg_checklist_templates"
    __table_args__ = (
        UniqueConstraint("code", "version", name="uq_mfg_checklist_template_version"),
        CheckConstraint("scope IN ('global', 'category')", name="ck_mfg_checklist_template_scope"),
        CheckConstraint("status IN ('draft', 'published', 'archived')", name="ck_mfg_checklist_template_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    scope: Mapped[str] = mapped_column(String(20), nullable=False, default="global")
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_product_categories.id", ondelete="RESTRICT"))
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MfgChecklistSection(Base):
    __tablename__ = "mfg_checklist_sections"
    __table_args__ = (UniqueConstraint("template_id", "code", name="uq_mfg_checklist_section_code"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    template_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_checklist_templates.id", ondelete="CASCADE"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    milestone: Mapped[str | None] = mapped_column(String(32))


class MfgChecklistItem(Base):
    __tablename__ = "mfg_checklist_items"
    __table_args__ = (UniqueConstraint("section_id", "code", name="uq_mfg_checklist_item_code"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    section_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_checklist_sections.id", ondelete="CASCADE"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    needs_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    auto_key: Mapped[str | None] = mapped_column(String(40))
    dependency_code: Mapped[str | None] = mapped_column(String(80))


class MfgProductRequirement(Base):
    __tablename__ = "mfg_product_requirements"
    __table_args__ = (
        UniqueConstraint("product_id", "scope_key", "item_code", name="uq_mfg_product_requirement"),
        CheckConstraint(
            "status IN ('not_started', 'in_progress', 'awaiting_review', 'complete', 'approved', 'blocked', 'not_applicable')",
            name="ck_mfg_requirement_status",
        ),
        CheckConstraint("source IN ('template', 'product', 'variant')", name="ck_mfg_requirement_source"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False, index=True)
    variant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_product_variants.id", ondelete="CASCADE"))
    scope_key: Mapped[str] = mapped_column(String(36), nullable=False, default="product")
    template_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_checklist_templates.id", ondelete="SET NULL"))
    template_item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_checklist_items.id", ondelete="SET NULL"))
    section_code: Mapped[str] = mapped_column(String(40), nullable=False)
    section_name: Mapped[str] = mapped_column(String(200), nullable=False)
    item_code: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    needs_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    auto_key: Mapped[str | None] = mapped_column(String(40))
    dependency_code: Mapped[str | None] = mapped_column(String(80))
    milestone: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="not_started")
    notes: Mapped[str | None] = mapped_column(Text)
    blocker: Mapped[str | None] = mapped_column(Text)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    responsible_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="template")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgRequirementFile(Base):
    __tablename__ = "mfg_requirement_files"
    __table_args__ = (UniqueConstraint("requirement_id", "file_id", name="uq_mfg_requirement_file"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    requirement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_product_requirements.id", ondelete="CASCADE"), nullable=False, index=True)
    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_files.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgRequirementAudit(Base):
    __tablename__ = "mfg_requirement_audit"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    requirement_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_product_requirements.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgRevisionRequirement(Base):
    """Checklist result pinned when a revision is approved. Later work does not change it."""

    __tablename__ = "mfg_revision_requirements"
    __table_args__ = (UniqueConstraint("revision_id", "scope_key", "item_code", name="uq_mfg_revision_requirement"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    revision_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_product_revisions.id", ondelete="RESTRICT"), nullable=False, index=True)
    scope_key: Mapped[str] = mapped_column(String(36), nullable=False)
    section_code: Mapped[str] = mapped_column(String(40), nullable=False)
    item_code: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    milestone: Mapped[str | None] = mapped_column(String(32))
    required: Mapped[bool] = mapped_column(Boolean, nullable=False)
    needs_approval: Mapped[bool] = mapped_column(Boolean, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    blocker: Mapped[str | None] = mapped_column(Text)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MfgProductRelease(Base):
    __tablename__ = "mfg_product_releases"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False, index=True)
    revision_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_product_revisions.id", ondelete="RESTRICT"), nullable=False)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)


class MfgProductTask(Base):
    __tablename__ = "mfg_product_tasks"
    __table_args__ = (
        CheckConstraint("priority IN ('low', 'normal', 'high')", name="ck_mfg_task_priority"),
        CheckConstraint("status IN ('open', 'in_progress', 'blocked', 'done')", name="ck_mfg_task_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False, index=True)
    requirement_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_product_requirements.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="normal")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    assigned_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    depends_on_task_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_product_tasks.id", ondelete="SET NULL"))
    blocker: Mapped[str | None] = mapped_column(Text)
    completion_notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MfgTaskFile(Base):
    __tablename__ = "mfg_task_files"
    __table_args__ = (UniqueConstraint("task_id", "file_id", name="uq_mfg_task_file"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_product_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_files.id", ondelete="RESTRICT"), nullable=False)


PATTERN_TYPES = ("master", "graded", "variant", "reusable", "template", "fixture")
PATTERN_STATUSES = ("draft", "in_review", "approved", "superseded", "archived")


class MfgPatternCategory(Base):
    __tablename__ = "mfg_pattern_categories"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")


class MfgPattern(Base):
    __tablename__ = "mfg_patterns"
    __table_args__ = (
        CheckConstraint(
            "pattern_type IN ('master', 'graded', 'variant', 'reusable', 'template', 'fixture')",
            name="ck_mfg_pattern_type",
        ),
        CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'superseded', 'archived')",
            name="ck_mfg_pattern_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_pattern_categories.id", ondelete="SET NULL"))
    pattern_type: Mapped[str] = mapped_column(String(20), nullable=False, default="master")
    master_pattern_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_patterns.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    notes: Mapped[str | None] = mapped_column(Text)
    photograph_version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_file_versions.id", ondelete="SET NULL"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgPatternProduct(Base):
    __tablename__ = "mfg_pattern_products"
    __table_args__ = (UniqueConstraint("pattern_id", "product_id", name="uq_mfg_pattern_product"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pattern_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_patterns.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_products.id", ondelete="RESTRICT"), nullable=False, index=True)


class MfgPatternVariant(Base):
    __tablename__ = "mfg_pattern_variants"
    __table_args__ = (UniqueConstraint("pattern_id", "variant_id", name="uq_mfg_pattern_variant"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pattern_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_patterns.id", ondelete="CASCADE"), nullable=False, index=True)
    variant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_product_variants.id", ondelete="RESTRICT"), nullable=False)


class MfgPatternSize(Base):
    __tablename__ = "mfg_pattern_sizes"
    __table_args__ = (UniqueConstraint("pattern_id", "name", name="uq_mfg_pattern_size_name"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pattern_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_patterns.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(40), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_base: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str | None] = mapped_column(Text)


class MfgPatternRevision(Base):
    __tablename__ = "mfg_pattern_revisions"
    __table_args__ = (
        UniqueConstraint("pattern_id", "revision_number", name="uq_mfg_pattern_revision_number"),
        CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'superseded', 'archived')",
            name="ck_mfg_pattern_revision_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pattern_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_patterns.id", ondelete="CASCADE"), nullable=False, index=True)
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    change_note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    effective_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MfgPatternRevisionFile(Base):
    __tablename__ = "mfg_pattern_revision_files"
    __table_args__ = (UniqueConstraint("revision_id", "file_version_id", "role", name="uq_mfg_pattern_revision_file"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    revision_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_pattern_revisions.id", ondelete="CASCADE"), nullable=False, index=True)
    file_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_file_versions.id", ondelete="RESTRICT"), nullable=False)
    role: Mapped[str] = mapped_column(String(40), nullable=False, default="reference")


class MfgPatternPiece(Base):
    __tablename__ = "mfg_pattern_pieces"
    __table_args__ = (
        UniqueConstraint("revision_id", "piece_code", name="uq_mfg_pattern_piece_code"),
        CheckConstraint(
            "approval_status IN ('draft', 'in_review', 'approved', 'superseded', 'archived')",
            name="ck_mfg_pattern_piece_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pattern_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_patterns.id", ondelete="CASCADE"), nullable=False, index=True)
    revision_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_pattern_revisions.id", ondelete="CASCADE"), nullable=False, index=True)
    piece_code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    size_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_pattern_sizes.id", ondelete="SET NULL"))
    cut_quantity: Mapped[int | None] = mapped_column(Integer)
    material_ref: Mapped[str | None] = mapped_column(String(120))
    material_variant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_material_variants.id", ondelete="SET NULL"))
    material_layer: Mapped[str | None] = mapped_column(String(80))
    seam_allowance: Mapped[float | None] = mapped_column(Numeric(10, 3))
    units: Mapped[str | None] = mapped_column(String(20))
    grain_direction: Mapped[str | None] = mapped_column(String(40))
    stretch_direction: Mapped[str | None] = mapped_column(String(40))
    nap_direction: Mapped[str | None] = mapped_column(String(40))
    cut_on_fold: Mapped[bool | None] = mapped_column(Boolean)
    mirrored: Mapped[bool | None] = mapped_column(Boolean)
    orientation: Mapped[str | None] = mapped_column(String(20))
    notches: Mapped[str | None] = mapped_column(Text)
    alignment_marks: Mapped[str | None] = mapped_column(Text)
    finished_dimensions: Mapped[str | None] = mapped_column(Text)
    cutting_method: Mapped[str | None] = mapped_column(String(80))
    preview_version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_file_versions.id", ondelete="SET NULL"))
    notes: Mapped[str | None] = mapped_column(Text)
    approval_status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgPatternPieceVariant(Base):
    __tablename__ = "mfg_pattern_piece_variants"
    __table_args__ = (UniqueConstraint("piece_id", "variant_id", name="uq_mfg_pattern_piece_variant"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    piece_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_pattern_pieces.id", ondelete="CASCADE"), nullable=False, index=True)
    variant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_product_variants.id", ondelete="RESTRICT"), nullable=False)


class MfgPatternGrading(Base):
    __tablename__ = "mfg_pattern_gradings"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'superseded', 'archived')",
            name="ck_mfg_pattern_grading_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pattern_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_patterns.id", ondelete="CASCADE"), nullable=False, index=True)
    base_size_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_pattern_sizes.id", ondelete="SET NULL"))
    size_range: Mapped[str | None] = mapped_column(String(120))
    size_chart_note: Mapped[str | None] = mapped_column(Text)
    revision_label: Mapped[str | None] = mapped_column(String(40))
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgPatternGradingFile(Base):
    __tablename__ = "mfg_pattern_grading_files"
    __table_args__ = (UniqueConstraint("grading_id", "file_version_id", name="uq_mfg_pattern_grading_file"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    grading_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_pattern_gradings.id", ondelete="CASCADE"), nullable=False, index=True)
    file_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_file_versions.id", ondelete="RESTRICT"), nullable=False)
    size_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_pattern_sizes.id", ondelete="SET NULL"))


class MfgCuttingLayout(Base):
    __tablename__ = "mfg_cutting_layouts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'in_review', 'approved', 'superseded', 'archived')",
            name="ck_mfg_cutting_layout_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_products.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    material_ref: Mapped[str | None] = mapped_column(String(120))
    material_width: Mapped[float | None] = mapped_column(Numeric(10, 3))
    layout_width: Mapped[float | None] = mapped_column(Numeric(10, 3))
    layout_height: Mapped[float | None] = mapped_column(Numeric(10, 3))
    units: Mapped[str | None] = mapped_column(String(20))
    cut_quantity: Mapped[int | None] = mapped_column(Integer)
    cutting_method: Mapped[str | None] = mapped_column(String(80))
    machine_ref: Mapped[str | None] = mapped_column(String(120))
    estimated_usage: Mapped[str | None] = mapped_column(Text)
    preview_version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_file_versions.id", ondelete="SET NULL"))
    lightburn_version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_file_versions.id", ondelete="SET NULL"))
    nesting_version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_file_versions.id", ondelete="SET NULL"))
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgCuttingLayoutPattern(Base):
    __tablename__ = "mfg_cutting_layout_patterns"
    __table_args__ = (UniqueConstraint("layout_id", "revision_id", name="uq_mfg_cutting_layout_pattern"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    layout_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_cutting_layouts.id", ondelete="CASCADE"), nullable=False, index=True)
    revision_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_pattern_revisions.id", ondelete="RESTRICT"), nullable=False)


class MfgCuttingLayoutVariant(Base):
    __tablename__ = "mfg_cutting_layout_variants"
    __table_args__ = (UniqueConstraint("layout_id", "variant_id", name="uq_mfg_cutting_layout_variant"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    layout_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_cutting_layouts.id", ondelete="CASCADE"), nullable=False, index=True)
    variant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_product_variants.id", ondelete="RESTRICT"), nullable=False)


class MfgFileReviewFlag(Base):
    __tablename__ = "mfg_file_review_flags"

    relation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_file_relations.id", ondelete="CASCADE"), primary_key=True)
    needs_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    flagged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgPatternAudit(Base):
    __tablename__ = "mfg_pattern_audit"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pattern_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_patterns.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgMaterialCategory(Base):
    __tablename__ = "mfg_material_categories"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class MfgMaterial(Base):
    __tablename__ = "mfg_materials"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    category_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_material_categories.id", ondelete="RESTRICT"), nullable=False)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    default_unit_id: Mapped[int | None] = mapped_column(ForeignKey("mfg_units.id", ondelete="RESTRICT"))
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgMaterialVariant(Base):
    __tablename__ = "mfg_material_variants"
    __table_args__ = (UniqueConstraint("material_id", "code", name="uq_mfg_material_variant_code"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    material_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_materials.id", ondelete="CASCADE"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    color: Mapped[str | None] = mapped_column(String(80))
    width: Mapped[float | None] = mapped_column(Numeric(10, 3))
    width_unit: Mapped[str | None] = mapped_column(String(20))
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_suppliers.id", ondelete="SET NULL"))
    supplier_part_number: Mapped[str | None] = mapped_column(String(80))
    notes: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class MfgFabricSpec(Base):
    __tablename__ = "mfg_fabric_specs"

    variant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_material_variants.id", ondelete="CASCADE"), primary_key=True)
    construction: Mapped[str | None] = mapped_column(String(120))
    weight: Mapped[float | None] = mapped_column(Numeric(10, 3))
    weight_unit: Mapped[str | None] = mapped_column(String(20))
    content: Mapped[str | None] = mapped_column(String(200))
    denier: Mapped[int | None] = mapped_column(Integer)
    purchase_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    buyer_part_number: Mapped[str | None] = mapped_column(String(80))
    notes: Mapped[str | None] = mapped_column(Text)


class MfgThreadManufacturer(Base):
    __tablename__ = "mfg_thread_manufacturers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)


class MfgThreadLine(Base):
    __tablename__ = "mfg_thread_lines"
    __table_args__ = (
        UniqueConstraint("manufacturer_id", "name", name="uq_mfg_thread_line_name"),
        CheckConstraint("thread_use IN ('sewing', 'embroidery', 'both')", name="ck_mfg_thread_use"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    manufacturer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_thread_manufacturers.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    thread_use: Mapped[str] = mapped_column(String(20), nullable=False, default="both")


class MfgThreadColor(Base):
    __tablename__ = "mfg_thread_colors"
    __table_args__ = (UniqueConstraint("line_id", "manufacturer_color_number", name="uq_mfg_thread_color_number"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    line_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_thread_lines.id", ondelete="CASCADE"), nullable=False, index=True)
    manufacturer_color_number: Mapped[str] = mapped_column(String(40), nullable=False)
    color_name: Mapped[str] = mapped_column(String(120), nullable=False)
    swatch_hex: Mapped[str | None] = mapped_column(String(7))


class MfgThreadVariant(Base):
    __tablename__ = "mfg_thread_variants"
    __table_args__ = (
        UniqueConstraint("color_id", "construction", "size_system", "size_label", name="uq_mfg_thread_variant_size"),
        CheckConstraint("size_system IN ('tex', 'wt', 'denier', 'commercial', 'ticket', 'other')", name="ck_mfg_thread_size_system"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    color_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_thread_colors.id", ondelete="CASCADE"), nullable=False, index=True)
    composition: Mapped[str | None] = mapped_column(String(120))
    construction: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    size_label: Mapped[str] = mapped_column(String(40), nullable=False)
    size_system: Mapped[str] = mapped_column(String(20), nullable=False)
    spool_quantity: Mapped[float | None] = mapped_column(Numeric(14, 4))
    spool_unit_id: Mapped[int | None] = mapped_column(ForeignKey("mfg_units.id", ondelete="RESTRICT"))
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_suppliers.id", ondelete="SET NULL"))
    supplier_part_number: Mapped[str | None] = mapped_column(String(80))
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(Text)


class MfgThreadSubstitution(Base):
    __tablename__ = "mfg_thread_substitutions"
    __table_args__ = (
        UniqueConstraint("variant_id", "substitute_variant_id", name="uq_mfg_thread_substitution"),
        CheckConstraint("variant_id <> substitute_variant_id", name="ck_mfg_thread_substitution_distinct"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    variant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_thread_variants.id", ondelete="CASCADE"), nullable=False, index=True)
    substitute_variant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_thread_variants.id", ondelete="CASCADE"), nullable=False)
    approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str | None] = mapped_column(Text)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MfgDesignThreadStep(Base):
    __tablename__ = "mfg_design_thread_steps"
    __table_args__ = (UniqueConstraint("design_id", "sequence", name="uq_mfg_design_thread_sequence"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    design_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_branding_designs.id", ondelete="CASCADE"), nullable=False, index=True)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    thread_variant_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("mfg_thread_variants.id", ondelete="SET NULL"))
    color_name: Mapped[str | None] = mapped_column(String(120))
    notes: Mapped[str | None] = mapped_column(Text)


class MfgSizingAsset(Base):
    __tablename__ = "mfg_sizing_assets"
    __table_args__ = (CheckConstraint("visibility IN ('public', 'internal')", name="ck_mfg_sizing_asset_visibility"),)

    asset_key: Mapped[str] = mapped_column(String(120), primary_key=True)
    standard_id: Mapped[str | None] = mapped_column(String(80))
    dropbox_path: Mapped[str] = mapped_column(Text, nullable=False)
    expected_sha256: Mapped[str | None] = mapped_column(String(64))
    verified_sha256: Mapped[str | None] = mapped_column(String(64))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verify_state: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    visibility: Mapped[str] = mapped_column(String(12), nullable=False)
    mime_hint: Mapped[str | None] = mapped_column(String(80))
    title: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MfgProductSizing(Base):
    __tablename__ = "mfg_product_sizing"

    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("mfg_products.id", ondelete="CASCADE"), primary_key=True)
    permanent_id: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    body_standard_id: Mapped[str] = mapped_column(String(40), nullable=False)
    body_standard_revision: Mapped[str] = mapped_column(String(20), nullable=False)
    fit_code: Mapped[str] = mapped_column(String(10), nullable=False)
    gender_label: Mapped[str] = mapped_column(Text, nullable=False)
    chart_revision: Mapped[str] = mapped_column(String(40), nullable=False)
    chart_asset_key: Mapped[str] = mapped_column(ForeignKey("mfg_sizing_assets.asset_key"), nullable=False)
    sizes: Mapped[list] = mapped_column(JSONB, nullable=False)
    fabric_line: Mapped[str | None] = mapped_column(Text)
    preview_status: Mapped[str] = mapped_column(String(20), nullable=False, default="preview")
    publish_blocked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    size_manufacturing_assets: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    internal_asset_keys: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    handoff_sha256: Mapped[str | None] = mapped_column(String(64))
    preview_images: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    sizing_meta: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


# Keep a server default available for raw SQL tests.
MFG_UUID_DEFAULT = text("gen_random_uuid()")

from app.mfg import business_models as business_models  # noqa: E402,F401
