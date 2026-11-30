"""Cuentas, permisos, sesiones y auditoría inicial."""

from alembic import op
import sqlalchemy as sa


revision = "20261129_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    roles = op.create_table("roles", sa.Column("key", sa.String(24), primary_key=True))
    permissions = op.create_table("permissions", sa.Column("key", sa.String(48), primary_key=True))
    role_permissions = op.create_table(
        "role_permissions",
        sa.Column("role_key", sa.String(24), sa.ForeignKey("roles.key"), primary_key=True),
        sa.Column("permission_key", sa.String(48), sa.ForeignKey("permissions.key"), primary_key=True),
    )
    workspaces = ("student", "teacher", "researcher", "admin")
    grants = [{"role_key": key, "permission_key": f"workspace:{key}"} for key in workspaces]
    grants.append({"role_key": "admin", "permission_key": "services:read"})
    op.bulk_insert(roles, [{"key": key} for key in workspaces])
    op.bulk_insert(permissions, [{"key": grant["permission_key"]} for grant in grants])
    op.bulk_insert(role_permissions, grants)

    op.create_table(
        "user_accounts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("code", sa.String(32), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role_key", sa.String(24), sa.ForeignKey("roles.key"), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.CheckConstraint("code = upper(code)", name="ck_account_code_uppercase"),
    )
    op.create_index("ix_user_accounts_role_key", "user_accounts", ["role_key"])

    op.create_table(
        "auth_sessions",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("user_accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_auth_sessions_user_id", "auth_sessions", ["user_id"])
    op.create_index("ix_auth_sessions_expires_at", "auth_sessions", ["expires_at"])

    op.create_table(
        "login_throttles",
        sa.Column("bucket", sa.String(12), primary_key=True),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.CheckConstraint("attempts >= 0", name="ck_login_attempts_nonnegative"),
    )
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("user_accounts.id", ondelete="SET NULL")),
        sa.Column("event", sa.String(48), nullable=False),
    )
    op.create_index("ix_audit_events_occurred_at", "audit_events", ["occurred_at"])
    op.create_index("ix_audit_events_actor_id", "audit_events", ["actor_id"])


def downgrade() -> None:
    for table in ("audit_events", "login_throttles", "auth_sessions", "user_accounts", "role_permissions", "permissions", "roles"):
        op.drop_table(table)
