"""Registra la segunda versión validable de las instrucciones pedagógicas."""
from alembic import op
import sqlalchemy as sa


revision = "20261130_0004"
down_revision = "20261129_0003"
branch_labels = None
depends_on = None

versions = sa.table("tutor_prompt_versions", sa.column("version", sa.String), sa.column("sha256", sa.String))


def upgrade() -> None:
    op.bulk_insert(versions, [{"version": "ausubel-2", "sha256": "21db12e2ecbc8d4a56cf3eb1adc1e43cf956e703c1853f366f50bcebaa32d7b1"}])


def downgrade() -> None:
    op.execute(versions.delete().where(versions.c.version == "ausubel-2"))
