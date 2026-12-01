from logging.config import fileConfig

from alembic import context
from sqlalchemy import text

from app.academics import models as academic_models  # noqa: F401
from app.auth import models as auth_models  # noqa: F401
from app.curriculum import models as curriculum_models  # noqa: F401
from app.planning import models as planning_models  # noqa: F401
from app.study import models as learning_models  # noqa: F401
from app.study import completion_models  # noqa: F401
from app.tutor import models as tutor_models  # noqa: F401
from app.research import models as research_models  # noqa: F401
from app.research.analysis import models as analysis_models  # noqa: F401
from app.platform import automations as automation_models  # noqa: F401
from app.config import get_settings
from app.db import Base, engine


if context.config.config_file_name:
    fileConfig(context.config.config_file_name)

if context.is_offline_mode():
    context.configure(url=get_settings().database_url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine.begin() as connection:
        # The lock is released on either commit or rollback.
        connection.execute(text("SELECT pg_advisory_xact_lock(30519, 1)"))
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
