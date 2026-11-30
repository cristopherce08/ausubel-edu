"""Registra las instrucciones de orientación de la fase 4."""
from alembic import op
import sqlalchemy as sa


revision = "20261130_0006"
down_revision = "20261130_0005"
branch_labels = None
depends_on = None

versions = sa.table("tutor_prompt_versions", sa.column("version", sa.String), sa.column("sha256", sa.String))


def upgrade() -> None:
    op.bulk_insert(versions, [{"version": "ausubel-3", "sha256": "b3af18077599a3e6d97d0d0547fad96473e445b19b8dc06f5fe301c1d3c2124e"}])


def downgrade() -> None:
    op.execute(versions.delete().where(versions.c.version == "ausubel-3"))
