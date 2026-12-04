"""Forge Monitor intake tables. Shop, product, and order tables are not altered.

Revision ID: f4c2a8e91b06
Revises: ae215337cda0
"""

from alembic import op

revision = "f4c2a8e91b06"
down_revision = "ae215337cda0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE forge_agents (
            id UUID PRIMARY KEY,
            agent_id VARCHAR(80) NOT NULL UNIQUE,
            name VARCHAR(120) NOT NULL,
            token_hash VARCHAR(64) NOT NULL UNIQUE,
            token_prefix VARCHAR(16) NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            revoked_at TIMESTAMPTZ,
            last_seen_at TIMESTAMPTZ,
            created_by UUID REFERENCES users(id)
        );
        CREATE TABLE forge_documents (
            id UUID PRIMARY KEY,
            agent_pk UUID NOT NULL REFERENCES forge_agents(id) ON DELETE CASCADE,
            kind VARCHAR(32) NOT NULL,
            revision VARCHAR(80) NOT NULL,
            instance VARCHAR(64) NOT NULL,
            counter INTEGER NOT NULL,
            body JSONB NOT NULL,
            body_sha256 VARCHAR(64) NOT NULL,
            generated_at TIMESTAMPTZ,
            publisher VARCHAR(40),
            demonstration BOOLEAN NOT NULL DEFAULT false,
            received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_forge_document_revision UNIQUE (agent_pk, kind, revision)
        );
        CREATE INDEX ix_forge_documents_latest ON forge_documents (agent_pk, kind, generated_at DESC);
        CREATE TABLE forge_events (
            id UUID PRIMARY KEY,
            agent_pk UUID NOT NULL REFERENCES forge_agents(id) ON DELETE CASCADE,
            client_id VARCHAR(80) NOT NULL,
            session_id VARCHAR(80),
            ts_utc TIMESTAMPTZ,
            event_type VARCHAR(40) NOT NULL,
            source VARCHAR(80) NOT NULL DEFAULT 'claude',
            message TEXT NOT NULL DEFAULT '',
            body JSONB NOT NULL,
            body_sha256 VARCHAR(64) NOT NULL,
            received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_forge_event_client UNIQUE (agent_pk, client_id)
        );
        CREATE INDEX ix_forge_events_time ON forge_events (agent_pk, ts_utc DESC);
        CREATE TABLE forge_screenshots (
            id UUID PRIMARY KEY,
            agent_pk UUID NOT NULL REFERENCES forge_agents(id) ON DELETE CASCADE,
            kind VARCHAR(20) NOT NULL,
            app_name VARCHAR(80) NOT NULL DEFAULT '',
            captured_at TIMESTAMPTZ,
            source VARCHAR(120) NOT NULL DEFAULT '',
            sha256 VARCHAR(64) NOT NULL,
            storage_key VARCHAR(80) NOT NULL,
            content_type VARCHAR(40) NOT NULL,
            byte_size INTEGER NOT NULL,
            received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_forge_screenshot_sha UNIQUE (agent_pk, sha256)
        );
        CREATE TABLE forge_action_resolutions (
            id UUID PRIMARY KEY,
            agent_pk UUID NOT NULL REFERENCES forge_agents(id) ON DELETE CASCADE,
            client_id VARCHAR(80) NOT NULL,
            state VARCHAR(20) NOT NULL,
            resolved_by UUID REFERENCES users(id),
            resolved_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            origin VARCHAR(20) NOT NULL,
            CONSTRAINT uq_forge_action_resolution UNIQUE (agent_pk, client_id)
        );
        CREATE TABLE forge_notification_prefs (
            user_id UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            in_app BOOLEAN NOT NULL DEFAULT true,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS forge_notification_prefs;
        DROP TABLE IF EXISTS forge_action_resolutions;
        DROP TABLE IF EXISTS forge_screenshots;
        DROP TABLE IF EXISTS forge_events;
        DROP TABLE IF EXISTS forge_documents;
        DROP TABLE IF EXISTS forge_agents;
        """
    )
