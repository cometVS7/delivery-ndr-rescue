"""Add operations metadata, operator auth sessions, and customer chat tokens."""

from alembic import op

revision = "0003_ops_and_chat"
down_revision = "0002_ndr_store"
branch_labels = depends_on = None


def upgrade():
    op.execute("""ALTER TABLE ndr_episodes
	ADD COLUMN reason_code TEXT,
	ADD COLUMN brand TEXT,
	ADD COLUMN city TEXT,
	ADD COLUMN attempt_no INTEGER,
	ADD COLUMN cod_amount INTEGER,
	ADD COLUMN language TEXT,
	ADD COLUMN updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL""")

    op.execute("""CREATE INDEX ix_ndr_episodes_tenant_awb
	ON ndr_episodes (tenant_id, awb)""")

    op.execute("""CREATE TABLE ops_operators (
	operator_id UUID NOT NULL,
	tenant_id UUID NOT NULL,
	username TEXT NOT NULL,
	display_name TEXT NOT NULL,
	role TEXT DEFAULT 'operator' NOT NULL,
	password_hash TEXT NOT NULL,
	active BOOLEAN DEFAULT true NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (operator_id),
	UNIQUE (tenant_id, username),
	FOREIGN KEY(tenant_id) REFERENCES tenants (tenant_id) ON DELETE CASCADE
)""")

    op.execute("""CREATE TABLE ops_sessions (
	session_id UUID NOT NULL,
	token_hash VARCHAR(64) NOT NULL,
	operator_id UUID NOT NULL,
	tenant_id UUID NOT NULL,
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
	revoked_at TIMESTAMP WITH TIME ZONE,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (session_id),
	UNIQUE (token_hash),
	FOREIGN KEY(operator_id) REFERENCES ops_operators (operator_id) ON DELETE CASCADE,
	FOREIGN KEY(tenant_id) REFERENCES tenants (tenant_id) ON DELETE CASCADE
)""")

    op.execute("""CREATE TABLE chat_links (
	tenant_id UUID NOT NULL,
	conversation_id UUID NOT NULL,
	token_hash VARCHAR(64) NOT NULL,
	token_encrypted BYTEA NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (tenant_id, conversation_id),
	UNIQUE (token_hash),
	FOREIGN KEY(tenant_id, conversation_id) REFERENCES conversations (tenant_id, conversation_id) ON DELETE CASCADE,
	FOREIGN KEY(tenant_id) REFERENCES tenants (tenant_id) ON DELETE CASCADE
)""")


def downgrade():
    op.drop_table("chat_links")
    op.drop_table("ops_sessions")
    op.drop_table("ops_operators")
    op.execute("DROP INDEX IF EXISTS ix_ndr_episodes_tenant_awb")
    op.execute("""ALTER TABLE ndr_episodes
	DROP COLUMN IF EXISTS updated_at,
	DROP COLUMN IF EXISTS language,
	DROP COLUMN IF EXISTS cod_amount,
	DROP COLUMN IF EXISTS attempt_no,
	DROP COLUMN IF EXISTS city,
	DROP COLUMN IF EXISTS brand,
	DROP COLUMN IF EXISTS reason_code""")
