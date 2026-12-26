"""Tenant-scoped PostgreSQL tables. All persisted instants use timestamptz."""

import sqlalchemy as sa

from .database import metadata


def tenant_reference(target, name):
    return sa.ForeignKeyConstraint(
        ["tenant_id", name],
        [f"{target}.tenant_id", f"{target}.{name}"],
        ondelete="CASCADE",
    )


def tenant_pk():
    return sa.Column(
        "tenant_id",
        sa.Uuid,
        sa.ForeignKey("tenants.tenant_id", ondelete="CASCADE"),
        primary_key=True,
    )


def pk(name):
    return sa.Column(name, sa.Uuid, primary_key=True)


def instant(name="created_at"):
    return sa.Column(
        name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )


tenants = sa.Table(
    "tenants",
    metadata,
    pk("tenant_id"),
    sa.Column("credential", sa.LargeBinary, nullable=False),
    instant(),
)
episodes = sa.Table(
    "ndr_episodes",
    metadata,
    tenant_pk(),
    sa.Column("ndr_id", sa.Text, primary_key=True),
    sa.Column("awb", sa.Text, nullable=False),
    sa.Column("phone_ref", sa.String(64), nullable=False),
    instant(),
)
conversations = sa.Table(
    "conversations",
    metadata,
    tenant_pk(),
    pk("conversation_id"),
    sa.Column("ndr_id", sa.Text, nullable=False),
    tenant_reference("ndr_episodes", "ndr_id"),
    sa.UniqueConstraint("tenant_id", "ndr_id"),
    sa.Column("state", sa.Text, nullable=False, server_default="waiting"),
    sa.Column("owner", sa.Text),
    sa.Column("version", sa.Integer, nullable=False, server_default="0"),
    sa.Column("slots", sa.LargeBinary),
    sa.Column("reminder_count", sa.Integer, nullable=False, server_default="0"),
    sa.Column("reminded_at", sa.DateTime(timezone=True)),
    sa.CheckConstraint("reminder_count IN (0,1)"),
    sa.CheckConstraint("(owner IS NOT NULL) = (state = 'claimed')"),
    instant(),
)
messages = sa.Table(
    "messages",
    metadata,
    tenant_pk(),
    pk("message_id"),
    sa.Column("conversation_id", sa.Uuid, nullable=False),
    tenant_reference("conversations", "conversation_id"),
    sa.Column("role", sa.Text, nullable=False),
    sa.Column("body", sa.LargeBinary, nullable=False),
    instant(),
)
actions = sa.Table(
    "tms_actions",
    metadata,
    tenant_pk(),
    pk("action_key"),
    sa.Column("ndr_id", sa.Text, nullable=False),
    tenant_reference("ndr_episodes", "ndr_id"),
    sa.Column("kind", sa.Text, nullable=False),
    sa.Column("revision", sa.Integer, nullable=False),
    sa.Column("payload", sa.LargeBinary, nullable=False),
    sa.Column("status", sa.Text, nullable=False, server_default="proposed"),
    sa.Column("claim_token", sa.Uuid),
    instant(),
    instant("updated_at"),
    sa.UniqueConstraint("tenant_id", "ndr_id", "kind", "revision"),
    sa.CheckConstraint(
        "status IN ('proposed','authorized','dispatching','uncertain','confirmed','failed')"
    ),
)
sa.Index(
    "one_reattempt_per_episode",
    actions.c.tenant_id,
    actions.c.ndr_id,
    unique=True,
    postgresql_where=sa.text(
        "kind='reattempt' AND status IN ('authorized','dispatching','uncertain','confirmed')"
    ),
)
suppressions = sa.Table(
    "contact_suppression",
    metadata,
    tenant_pk(),
    sa.Column("phone_ref", sa.String(64), primary_key=True),
    instant(),
)
audit = sa.Table(
    "ownership_audit",
    metadata,
    tenant_pk(),
    pk("event_id"),
    sa.Column("conversation_id", sa.Uuid, nullable=False),
    tenant_reference("conversations", "conversation_id"),
    sa.Column("operator_id", sa.Text, nullable=False),
    sa.Column("operation", sa.Text, nullable=False),
    instant(),
)
