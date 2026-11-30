from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import select

from app.academics.access import courses, require_context
from app.academics.models import AcademicPeriod, CourseOffering, GradeSubject, Section, Subject
from app.auth.dependencies import Database, check_origin, require_permission
from app.auth.models import UserAccount
from app.planning.models import GoalRevision, StudyGoal, StudySubgoal
from app.study.models import StudySession


router = APIRouter(prefix="/planning", tags=["Planificación"])
Student = Annotated[UserAccount, Depends(require_permission("planning:own"))]
origin = [Depends(check_origin)]
Status = Literal["pending", "in_progress", "completed", "cancelled"]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
LIMA = ZoneInfo("America/Lima")


class SubgoalInput(BaseModel):
    id: UUID | None = None
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    done: bool = False


class GoalInput(BaseModel):
    offering_id: UUID
    unit_id: UUID | None = None
    topic_id: UUID | None = None
    title: Title
    description: Note
    scheduled_at: AwareDatetime
    duration_minutes: int = Field(ge=5, le=240)
    strategy: Note
    resources: Note
    criterion: Note
    status: Status = "pending"
    subgoals: list[SubgoalInput] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def validate_progress(self):
        if self.status == "completed" and not all(item.done for item in self.subgoals):
            raise ValueError("Completa las submetas para cerrar la meta")
        return self


class GoalEdit(GoalInput):
    revision: int = Field(ge=1)


class GoalView(GoalInput):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    revision: int
    updated_at: datetime
    subject: str


class GoalHistory(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    revision: int
    changed_at: datetime
    snapshot: GoalView


def goal_view(db: Database, goal: StudyGoal) -> GoalView:
    offering = db.get(CourseOffering, goal.offering_id)
    subject = db.get(Subject, db.get(GradeSubject, offering.grade_subject_id).subject_id).name
    data = {field: getattr(goal, field) for field in GoalInput.model_fields if field != "subgoals"}
    return GoalView(
        **data, id=goal.id, subject=subject, revision=goal.revision, updated_at=goal.updated_at,
        subgoals=[SubgoalInput(id=item.id, title=item.title, done=item.done) for item in
                  sorted(goal.subgoals, key=lambda item: item.position)],
    )


def owned_goal(db: Database, actor: UserAccount, goal_id: UUID, lock: bool = False) -> StudyGoal:
    query = select(StudyGoal).where(StudyGoal.id == goal_id, StudyGoal.student_id == actor.id)
    goal = db.scalar(query.with_for_update() if lock else query)
    if not goal:
        raise HTTPException(404, "Meta no disponible")
    return goal


def save_goal(db: Database, actor: UserAccount, data: GoalInput, goal: StudyGoal | None = None, *, commit: bool = True) -> GoalView:
    course = next((item for item in courses(db, actor) if item.offering_id == data.offering_id), None)
    if not course:
        raise HTTPException(404, "Asignatura no disponible en tus matrículas")
    require_context(db, actor, course.grade_subject_id, data.unit_id, data.topic_id)
    period = db.get(AcademicPeriod, db.get(Section, course.section_id).period_id)
    scheduled_on = data.scheduled_at.astimezone(LIMA).date()
    if not period.starts_on <= scheduled_on <= period.ends_on:
        raise HTTPException(422, "La fecha debe estar dentro del periodo académico")
    values = data.model_dump(exclude={"subgoals", "revision"})
    if goal is None:
        goal = StudyGoal(student_id=actor.id, **values)
        db.add(goal)
        db.flush()
    else:
        for field, value in values.items():
            setattr(goal, field, value)
        goal.revision += 1
        goal.updated_at = datetime.now(UTC)

    previous = {item.id: item for item in goal.subgoals}
    submitted = [item.id for item in data.subgoals if item.id]
    if len(submitted) != len(set(submitted)) or any(key not in previous for key in submitted):
        raise HTTPException(422, "Las submetas deben pertenecer a esta meta")
    ordered: list[StudySubgoal] = []
    for position, item in enumerate(data.subgoals):
        child = previous[item.id] if item.id else StudySubgoal()
        child.position, child.title, child.done = position, item.title, item.done
        ordered.append(child)
    goal.subgoals = ordered
    db.flush()
    view = goal_view(db, goal)
    db.add(GoalRevision(goal_id=goal.id, revision=goal.revision, snapshot=view.model_dump(mode="json")))
    if commit:
        db.commit()
    return view


@router.get("/goals")
def list_goals(
    db: Database, actor: Student, status: Status | None = None, offering_id: UUID | None = None,
    start: AwareDatetime | None = None, end: AwareDatetime | None = None,
    limit: Annotated[int | None, Query(ge=1, le=500)] = None, order: Literal["schedule", "recent"] = "schedule",
) -> list[GoalView]:
    if start and end and start >= end:
        raise HTTPException(422, "El intervalo semanal no es válido")
    query = select(StudyGoal).where(StudyGoal.student_id == actor.id)
    for value, condition in (
        (status, StudyGoal.status == status), (offering_id, StudyGoal.offering_id == offering_id),
        (start, StudyGoal.scheduled_at >= start if start else None),
        (end, StudyGoal.scheduled_at < end if end else None),
    ):
        if value is not None:
            query = query.where(condition)
    sorting = StudyGoal.updated_at.desc() if order == "recent" else StudyGoal.scheduled_at
    bounded_window = start is not None and end is not None and (end - start) <= timedelta(days=31)
    effective_limit = limit if limit is not None else (None if bounded_window else 100)
    ordered = query.order_by(sorting, StudyGoal.id)
    if effective_limit is not None:
        ordered = ordered.limit(effective_limit)
    return [goal_view(db, goal) for goal in db.scalars(ordered)]


@router.post("/goals", status_code=201, dependencies=origin)
def create_goal(data: GoalInput, db: Database, actor: Student) -> GoalView:
    return save_goal(db, actor, data)


@router.get("/goals/{goal_id}")
def read_goal(goal_id: UUID, db: Database, actor: Student) -> GoalView:
    return goal_view(db, owned_goal(db, actor, goal_id))


@router.put("/goals/{goal_id}", dependencies=origin)
def edit_goal(goal_id: UUID, data: GoalEdit, db: Database, actor: Student) -> GoalView:
    goal = owned_goal(db, actor, goal_id, lock=True)
    if db.scalar(select(StudySession.id).where(StudySession.goal_id == goal.id, StudySession.phase == "execution")):
        raise HTTPException(409, "Registra el progreso desde el espacio de aprendizaje durante la ejecución")
    if data.revision != goal.revision:
        raise HTTPException(409, "Recarga la meta antes de guardar los cambios")
    return save_goal(db, actor, data, goal)


@router.get("/goals/{goal_id}/history")
def read_history(goal_id: UUID, db: Database, actor: Student) -> list[GoalHistory]:
    owned_goal(db, actor, goal_id)
    return [GoalHistory.model_validate(item) for item in db.scalars(
        select(GoalRevision).where(GoalRevision.goal_id == goal_id).order_by(GoalRevision.revision.desc())
    )]
