"""Manufacturing Dropbox connections and backup history.

Revision ID: c4e2b8a17d30
Revises: b7c1a9e04d21
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "c4e2b8a17d30"
down_revision = "b7c1a9e04d21"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO mfg_permissions (id, code, description) VALUES
            (11, 'mfg.backup', 'Operate backups and the backup Dropbox connection');
        INSERT INTO mfg_roles (code, name) VALUES
            ('mfg_backup', 'Manufacturing backup operator');
        INSERT INTO mfg_role_permissions (role_id, permission_id)
        SELECT r.id, p.id
        FROM mfg_roles r
        JOIN mfg_permissions p ON r.code = 'mfg_backup' AND p.code = 'mfg.backup';
        """
    )
    op.create_table(
        "mfg_provider_connections",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("purpose", sa.String(20), nullable=False),
        sa.Column("provider", sa.String(20), nullable=False, server_default="dropbox"),
        sa.Column("status", sa.String(20), nullable=False, server_default="disconnected"),
        sa.Column("account_id", sa.String(80)),
        sa.Column("account_label", sa.String(255)),
        sa.Column("refresh_token", postgresql.BYTEA()),
        sa.Column("token_nonce", postgresql.BYTEA()),
        sa.Column("connected_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
        sa.Column("quota_used", sa.BigInteger()),
        sa.Column("quota_allocated", sa.BigInteger()),
        sa.Column("quota_checked_at", sa.DateTime(timezone=True)),
        sa.Column("last_sync_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("purpose", name="uq_mfg_provider_purpose"),
        sa.CheckConstraint("purpose IN ('manufacturing', 'backup')", name="ck_mfg_provider_purpose"),
        sa.CheckConstraint(
            "status IN ('disconnected', 'connected', 'error')",
            name="ck_mfg_provider_status",
        ),
        sa.CheckConstraint(
            "(refresh_token IS NULL) = (token_nonce IS NULL)",
            name="ck_mfg_provider_token_pair",
        ),
    )
    op.create_table(
        "mfg_provider_roots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("connection_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("dropbox_path", sa.Text(), nullable=False),
        sa.Column("dropbox_id", sa.String(120)),
        sa.ForeignKeyConstraint(["connection_id"], ["mfg_provider_connections.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("connection_id", "dropbox_path", name="uq_mfg_provider_root_path"),
    )
    op.create_table(
        "mfg_oauth_states",
        sa.Column("state", sa.String(80), primary_key=True),
        sa.Column("purpose", sa.String(20), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("redirect_uri", sa.Text(), nullable=False),
        sa.Column("code_verifier", sa.String(128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.CheckConstraint("purpose IN ('manufacturing', 'backup')", name="ck_mfg_oauth_purpose"),
    )
    op.create_table(
        "mfg_storage_policy",
        sa.Column("id", sa.SmallInteger(), primary_key=True),
        sa.Column("default_provider", sa.String(20), nullable=False, server_default="local"),
        sa.CheckConstraint("id = 1", name="ck_mfg_storage_policy_singleton"),
        sa.CheckConstraint("default_provider IN ('local', 'dropbox')", name="ck_mfg_storage_policy_provider"),
    )
    op.execute("INSERT INTO mfg_storage_policy (id, default_provider) VALUES (1, 'local')")
    op.create_table(
        "mfg_remote_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("file_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(20), nullable=False, server_default="dropbox"),
        sa.Column("remote_id", sa.String(120), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("rev", sa.String(120), nullable=False),
        sa.Column("content_hash", sa.String(128)),
        sa.Column("missing", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("deleted_remote", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("archived_locally", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("linked_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["file_version_id"], ["mfg_file_versions.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("file_version_id", name="uq_mfg_remote_file_version"),
    )
    op.create_index("ix_mfg_remote_files_remote_id", "mfg_remote_files", ["remote_id"])
    op.create_table(
        "mfg_sync_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("status", sa.String(20), nullable=False, server_default="running"),
        sa.Column("linked", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("drafts_created", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("renamed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("missing", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error", sa.Text()),
    )
    op.create_table(
        "mfg_backup_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("recovery_point", sa.String(32), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="running"),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("byte_size", sa.BigInteger()),
        sa.Column("sha256", sa.CHAR(64)),
        sa.Column("dropbox_content_hash", sa.String(128)),
        sa.Column("dropbox_path", sa.Text()),
        sa.Column("verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("error", sa.Text()),
    )
    op.create_index("ix_mfg_backup_runs_recovery_point", "mfg_backup_runs", ["recovery_point"])


def downgrade() -> None:
    op.drop_index("ix_mfg_backup_runs_recovery_point", table_name="mfg_backup_runs")
    op.drop_table("mfg_backup_runs")
    op.drop_table("mfg_sync_runs")
    op.drop_index("ix_mfg_remote_files_remote_id", table_name="mfg_remote_files")
    op.drop_table("mfg_remote_files")
    op.drop_table("mfg_storage_policy")
    op.drop_table("mfg_oauth_states")
    op.drop_table("mfg_provider_roots")
    op.drop_table("mfg_provider_connections")
    op.execute(
        """
        DELETE FROM mfg_role_permissions
        WHERE permission_id = (SELECT id FROM mfg_permissions WHERE code = 'mfg.backup');
        DELETE FROM mfg_user_roles
        WHERE role_id = (SELECT id FROM mfg_roles WHERE code = 'mfg_backup');
        DELETE FROM mfg_roles WHERE code = 'mfg_backup';
        DELETE FROM mfg_permissions WHERE code = 'mfg.backup';
        """
    )
