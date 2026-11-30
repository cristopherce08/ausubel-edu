"""Autorreflexion y seguimiento docente

Revision ID: 20261130_0005
Revises: 20261130_0004
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '20261130_0005'
down_revision = '20261130_0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_learning_phase", "learning_sessions", type_="check")
    op.create_check_constraint(
        "ck_learning_phase", "learning_sessions",
        "phase IN ('scheduled','planning','execution','reflection_pending','reflection','completed','cancelled')",
    )
    permissions = sa.table("permissions", sa.column("key"))
    grants = sa.table("role_permissions", sa.column("role_key"), sa.column("permission_key"))
    op.bulk_insert(permissions, [{"key": "study:program"}])
    op.bulk_insert(grants, [{"role_key": role, "permission_key": "study:program"} for role in ("admin", "researcher")])

    op.create_table('intervention_programs',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('section_id', sa.Uuid(), nullable=False),
    sa.Column('owner_id', sa.Uuid(), nullable=False),
    sa.Column('title', sa.String(length=120), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('draft','ready','archived')", name='ck_intervention_status'),
    sa.ForeignKeyConstraint(['owner_id'], ['user_accounts.id'], ),
    sa.ForeignKeyConstraint(['section_id'], ['sections.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_intervention_programs_section_id'), 'intervention_programs', ['section_id'], unique=False)
    op.create_table('intervention_slots',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('program_id', sa.Uuid(), nullable=False),
    sa.Column('number', sa.Integer(), nullable=False),
    sa.Column('offering_id', sa.Uuid(), nullable=False),
    sa.Column('unit_id', sa.Uuid(), nullable=False),
    sa.Column('topic_id', sa.Uuid(), nullable=True),
    sa.Column('teacher_id', sa.Uuid(), nullable=False),
    sa.Column('version_id', sa.Uuid(), nullable=False),
    sa.Column('scheduled_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('duration', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.CheckConstraint("status IN ('scheduled','held','cancelled')", name='ck_intervention_slot_status'),
    sa.CheckConstraint('number BETWEEN 1 AND 12 AND duration = 45', name='ck_intervention_slot_protocol'),
    sa.ForeignKeyConstraint(['offering_id'], ['course_offerings.id'], ),
    sa.ForeignKeyConstraint(['program_id'], ['intervention_programs.id'], ),
    sa.ForeignKeyConstraint(['teacher_id'], ['user_accounts.id'], ),
    sa.ForeignKeyConstraint(['topic_id'], ['topics.id'], ),
    sa.ForeignKeyConstraint(['unit_id'], ['units.id'], ),
    sa.ForeignKeyConstraint(['version_id'], ['material_versions.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('program_id', 'number', name='uq_intervention_slot_number')
    )
    op.create_index('ix_intervention_slot_course_date', 'intervention_slots', ['offering_id', 'scheduled_at'], unique=False)
    op.create_table('intervention_attendance_reviews',
    sa.Column('slot_id', sa.Uuid(), nullable=False),
    sa.Column('student_id', sa.Uuid(), nullable=False),
    sa.Column('revision', sa.Integer(), nullable=False),
    sa.Column('session_id', sa.Uuid(), nullable=True),
    sa.Column('teacher_id', sa.Uuid(), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('payload', sa.LargeBinary(), nullable=False),
    sa.Column('reviewed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('present','absent','interrupted','incomplete','technical','pending')", name='ck_attendance_status'),
    sa.CheckConstraint('revision > 0', name='ck_attendance_revision'),
    sa.ForeignKeyConstraint(['session_id'], ['learning_sessions.id'], ),
    sa.ForeignKeyConstraint(['slot_id'], ['intervention_slots.id'], ),
    sa.ForeignKeyConstraint(['student_id'], ['user_accounts.id'], ),
    sa.ForeignKeyConstraint(['teacher_id'], ['user_accounts.id'], ),
    sa.PrimaryKeyConstraint('slot_id', 'student_id', 'revision')
    )
    op.create_table('learning_material_consultations',
    sa.Column('session_id', sa.Uuid(), nullable=False),
    sa.Column('version_id', sa.Uuid(), nullable=False),
    sa.Column('viewed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['session_id'], ['learning_sessions.id'], ),
    sa.ForeignKeyConstraint(['version_id'], ['material_versions.id'], ),
    sa.PrimaryKeyConstraint('session_id', 'version_id')
    )
    op.create_table('learning_protocol_incidents',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('session_id', sa.Uuid(), nullable=False),
    sa.Column('author_id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.String(length=16), nullable=False),
    sa.Column('payload', sa.LargeBinary(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("kind IN ('technical','interruption','exception')", name='ck_protocol_incident_kind'),
    sa.ForeignKeyConstraint(['author_id'], ['user_accounts.id'], ),
    sa.ForeignKeyConstraint(['session_id'], ['learning_sessions.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_learning_protocol_incidents_session_id'), 'learning_protocol_incidents', ['session_id'], unique=False)
    op.create_table('learning_teacher_notes',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('session_id', sa.Uuid(), nullable=False),
    sa.Column('author_id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.String(length=16), nullable=False),
    sa.Column('material_id', sa.Uuid(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("kind IN ('observation','recommendation','material','practice','follow_up')", name='ck_teacher_note_kind'),
    sa.ForeignKeyConstraint(['author_id'], ['user_accounts.id'], ),
    sa.ForeignKeyConstraint(['material_id'], ['material_versions.id'], ),
    sa.ForeignKeyConstraint(['session_id'], ['learning_sessions.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_learning_teacher_notes_session_id'), 'learning_teacher_notes', ['session_id'], unique=False)
    op.create_table('study_reflections',
    sa.Column('session_id', sa.Uuid(), nullable=False),
    sa.Column('revision', sa.Integer(), nullable=False),
    sa.Column('payload', sa.LargeBinary(), nullable=True),
    sa.Column('shared', sa.Boolean(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint('revision >= 0', name='ck_reflection_revision'),
    sa.ForeignKeyConstraint(['session_id'], ['learning_sessions.id'], ),
    sa.PrimaryKeyConstraint('session_id')
    )
    op.create_table('learning_summaries',
    sa.Column('session_id', sa.Uuid(), nullable=False),
    sa.Column('facts', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['session_id'], ['study_reflections.session_id'], ),
    sa.PrimaryKeyConstraint('session_id')
    )
    op.create_table('learning_teacher_note_revisions',
    sa.Column('note_id', sa.Uuid(), nullable=False),
    sa.Column('revision', sa.Integer(), nullable=False),
    sa.Column('payload', sa.LargeBinary(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['note_id'], ['learning_teacher_notes.id'], ),
    sa.PrimaryKeyConstraint('note_id', 'revision')
    )
    op.create_table('learning_goal_continuity',
    sa.Column('goal_id', sa.Uuid(), nullable=False),
    sa.Column('session_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['goal_id'], ['study_goals.id'], ),
    sa.ForeignKeyConstraint(['session_id'], ['learning_summaries.session_id'], ),
    sa.PrimaryKeyConstraint('goal_id')
    )
    op.create_index(op.f('ix_learning_goal_continuity_session_id'), 'learning_goal_continuity', ['session_id'], unique=False)
    op.create_table('learning_support_requests',
    sa.Column('session_id', sa.Uuid(), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('handled_by', sa.Uuid(), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('pending','in_review','addressed')", name='ck_learning_support_status'),
    sa.ForeignKeyConstraint(['handled_by'], ['user_accounts.id'], ),
    sa.ForeignKeyConstraint(['session_id'], ['learning_summaries.session_id'], ),
    sa.PrimaryKeyConstraint('session_id')
    )
    # ### end Alembic commands ###


def downgrade() -> None:
    op.execute("UPDATE learning_sessions SET phase = 'reflection_pending' WHERE phase = 'reflection'")
    op.drop_constraint("ck_learning_phase", "learning_sessions", type_="check")
    op.create_check_constraint(
        "ck_learning_phase", "learning_sessions",
        "phase IN ('scheduled','planning','execution','reflection_pending','completed','cancelled')",
    )
    op.execute("DELETE FROM role_permissions WHERE permission_key = 'study:program'")
    op.execute("DELETE FROM permissions WHERE key = 'study:program'")
    # ### commands auto generated by Alembic - please adjust! ###
    op.drop_table('learning_support_requests')
    op.drop_index(op.f('ix_learning_goal_continuity_session_id'), table_name='learning_goal_continuity')
    op.drop_table('learning_goal_continuity')
    op.drop_table('learning_teacher_note_revisions')
    op.drop_table('learning_summaries')
    op.drop_table('study_reflections')
    op.drop_index(op.f('ix_learning_teacher_notes_session_id'), table_name='learning_teacher_notes')
    op.drop_table('learning_teacher_notes')
    op.drop_index(op.f('ix_learning_protocol_incidents_session_id'), table_name='learning_protocol_incidents')
    op.drop_table('learning_protocol_incidents')
    op.drop_table('learning_material_consultations')
    op.drop_table('intervention_attendance_reviews')
    op.drop_index('ix_intervention_slot_course_date', table_name='intervention_slots')
    op.drop_table('intervention_slots')
    op.drop_index(op.f('ix_intervention_programs_section_id'), table_name='intervention_programs')
    op.drop_table('intervention_programs')
    # ### end Alembic commands ###
