import os

os.environ["DATABASE_URL"] = "postgresql+psycopg://operatorlab:operatorlab@localhost:5432/operatorlab_test"
os.environ["REDIS_URL"] = "redis://localhost:6379/0"
os.environ["JWT_SECRET"] = "test-secret-at-least-32-characters"
os.environ["RQ_ASYNC"] = "false"
os.environ["PASSWORD_BCRYPT_ROUNDS"] = "4"
os.environ["SEED_USER_PASSWORD"] = ""
os.environ["AGNES_API_KEY"] = ""
os.environ["OPERATORLAB_SAMPLES"] = "1"
os.environ["OPERATORLAB_WARMUP"] = "0"
os.environ["OPERATORLAB_SUITE"] = "false"

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


@pytest.fixture(scope="session")
def migrated_database():
    url = make_url(os.environ["DATABASE_URL"])
    admin_url = url.set(database="operatorlab")
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        exists = connection.execute(text("SELECT 1 FROM pg_database WHERE datname = 'operatorlab_test'")).scalar()
        if not exists:
            connection.execute(text("CREATE DATABASE operatorlab_test"))
    admin.dispose()
    from alembic import command
    from alembic.config import Config

    from app.config import get_settings
    from app.seed import seed

    get_settings.cache_clear()
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    seed()
    yield
    get_settings.cache_clear()


@pytest.fixture
def database(migrated_database):
    from app.database import SessionLocal

    db = SessionLocal()
    db.execute(
        text(
            "TRUNCATE activity_logs, benchmark_results, verification_results, runs, "
            "source_artifacts, experiments, projects, user_settings, workspaces, users CASCADE"
        )
    )
    db.commit()
    db.close()
    yield
