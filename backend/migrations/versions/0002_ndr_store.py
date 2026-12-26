"""Tenant-scoped NDR persistence."""

from alembic import op

revision = "0002_ndr_store"
down_revision = "0001_tms_rate_windows"
branch_labels = depends_on = None


def upgrade():
    op.execute("""CREATE TABLE tenants (
	tenant_id UUID NOT NULL,
	credential BYTEA NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (tenant_id)
)""")
    op.execute("""CREATE TABLE contact_suppression (
	tenant_id UUID NOT NULL,
	phone_ref VARCHAR(64) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (tenant_id, phone_ref),
	FOREIGN KEY(tenant_id) REFERENCES tenants (tenant_id) ON DELETE CASCADE
)""")
    op.execute("""CREATE TABLE ndr_episodes (
	tenant_id UUID NOT NULL,
	ndr_id TEXT NOT NULL,
	awb TEXT NOT NULL,
	phone_ref VARCHAR(64) NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (tenant_id, ndr_id),
	FOREIGN KEY(tenant_id) REFERENCES tenants (tenant_id) ON DELETE CASCADE
)""")
    op.execute("""CREATE TABLE conversations (
	tenant_id UUID NOT NULL,
	conversation_id UUID NOT NULL,
	ndr_id TEXT NOT NULL,
	state TEXT DEFAULT 'waiting' NOT NULL,
	owner TEXT,
	version INTEGER DEFAULT '0' NOT NULL,
	slots BYTEA,
	reminder_count INTEGER DEFAULT '0' NOT NULL,
	reminded_at TIMESTAMP WITH TIME ZONE,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (tenant_id, conversation_id),
	FOREIGN KEY(tenant_id, ndr_id) REFERENCES ndr_episodes (tenant_id, ndr_id) ON DELETE CASCADE,
	UNIQUE (tenant_id, ndr_id),
	CHECK (reminder_count IN (0,1)),
	CHECK ((owner IS NOT NULL) = (state = 'claimed')),
	FOREIGN KEY(tenant_id) REFERENCES tenants (tenant_id) ON DELETE CASCADE
)""")
    op.execute("""CREATE TABLE tms_actions (
	tenant_id UUID NOT NULL,
	action_key UUID NOT NULL,
	ndr_id TEXT NOT NULL,
	kind TEXT NOT NULL,
	revision INTEGER NOT NULL,
	payload BYTEA NOT NULL,
	status TEXT DEFAULT 'proposed' NOT NULL,
	claim_token UUID,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (tenant_id, action_key),
	FOREIGN KEY(tenant_id, ndr_id) REFERENCES ndr_episodes (tenant_id, ndr_id) ON DELETE CASCADE,
	UNIQUE (tenant_id, ndr_id, kind, revision),
	CHECK (status IN ('proposed','authorized','dispatching','uncertain','confirmed','failed')),
	FOREIGN KEY(tenant_id) REFERENCES tenants (tenant_id) ON DELETE CASCADE
)""")
    op.execute(
        """CREATE UNIQUE INDEX one_reattempt_per_episode ON tms_actions (tenant_id, ndr_id) WHERE kind='reattempt' AND status IN ('authorized','dispatching','uncertain','confirmed')"""
    )
    op.execute("""CREATE TABLE messages (
	tenant_id UUID NOT NULL,
	message_id UUID NOT NULL,
	conversation_id UUID NOT NULL,
	role TEXT NOT NULL,
	body BYTEA NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (tenant_id, message_id),
	FOREIGN KEY(tenant_id, conversation_id) REFERENCES conversations (tenant_id, conversation_id) ON DELETE CASCADE,
	FOREIGN KEY(tenant_id) REFERENCES tenants (tenant_id) ON DELETE CASCADE
)""")
    op.execute("""CREATE TABLE ownership_audit (
	tenant_id UUID NOT NULL,
	event_id UUID NOT NULL,
	conversation_id UUID NOT NULL,
	operator_id TEXT NOT NULL,
	operation TEXT NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (tenant_id, event_id),
	FOREIGN KEY(tenant_id, conversation_id) REFERENCES conversations (tenant_id, conversation_id) ON DELETE CASCADE,
	FOREIGN KEY(tenant_id) REFERENCES tenants (tenant_id) ON DELETE CASCADE
)""")


def downgrade():
    op.drop_table("ownership_audit")
    op.drop_table("messages")
    op.drop_table("tms_actions")
    op.drop_table("conversations")
    op.drop_table("ndr_episodes")
    op.drop_table("contact_suppression")
    op.drop_table("tenants")
