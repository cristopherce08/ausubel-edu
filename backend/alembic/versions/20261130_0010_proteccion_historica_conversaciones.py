"""Proteccion historica de conversaciones del tutor

Revision ID: 20261130_0010
Revises: 20261130_0009
"""
from alembic import op
import sqlalchemy as sa


revision = '20261130_0010'
down_revision = '20261130_0009'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('tutor_turns', sa.Column('payload', sa.LargeBinary(), nullable=True))
    op.add_column('tutor_turns', sa.Column('has_check', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.execute("UPDATE tutor_turns SET has_check = (guiding_question IS NOT NULL)")
    op.add_column('tutor_turn_sources', sa.Column('payload', sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    op.drop_column('tutor_turn_sources', 'payload')
    op.drop_column('tutor_turns', 'has_check')
    op.drop_column('tutor_turns', 'payload')
