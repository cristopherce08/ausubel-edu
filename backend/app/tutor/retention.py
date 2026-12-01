"""Inspecciona o redacta texto de conversaciones vencidas según la política local."""
import argparse
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import engine
from app.tutor.models import TutorTurn, TurnSource


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    cutoff = datetime.now(UTC) - timedelta(days=get_settings().tutor_retention_days)
    conditions = (TutorTurn.created_at < cutoff, TutorTurn.status != "running")
    with Session(engine) as db, db.begin():
        ids = select(TutorTurn.id).where(*conditions)
        if args.apply:
            db.execute(update(TurnSource).where(TurnSource.turn_id.in_(ids)).values(lab_excerpt=None, payload=None))
            rows = db.execute(update(TutorTurn).where(*conditions).values(
                question=None, answer=None, guiding_question=None, payload=None, has_check=False,
            ))
            print(f"Turnos revisados: {rows.rowcount}")
        else:
            count = db.scalar(select(func.count()).select_from(TutorTurn).where(*conditions))
            print(f"Turnos elegibles para redactar: {count}")


if __name__ == "__main__":
    main()
