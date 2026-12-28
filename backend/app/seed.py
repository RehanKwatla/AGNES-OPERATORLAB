import uuid

from sqlalchemy import select

from app.config import get_settings
from app.core.catalog import OPERATORS
from app.core.security import hash_password
from app.database import SessionLocal
from app.models import Operator, Project, User, UserSettings, Workspace

OPERATOR_NAMESPACE = uuid.UUID("a6e5c3d2-4b1a-4e7f-9c0d-8f1e2a3b4c5d")


def operator_id(code: str) -> uuid.UUID:
    return uuid.uuid5(OPERATOR_NAMESPACE, code)


def seed() -> None:
    settings = get_settings()
    db = SessionLocal()
    try:
        for item in OPERATORS:
            code = str(item["code"])
            catalog_fields = ("name", "category", "summary", "tag", "symbol", "complexity", "executable")
            existing = db.scalar(select(Operator).where(Operator.code == code))
            payload = {key: item[key] for key in ("code", *catalog_fields)}
            if existing is None:
                db.add(Operator(id=operator_id(code), **payload))
            else:
                for key in catalog_fields:
                    setattr(existing, key, item[key])
        db.commit()
        if not settings.seed_user_password:
            return
        user = db.scalar(select(User).where(User.email == settings.seed_user_email.lower()))
        if user is None:
            user = User(
                email=settings.seed_user_email.lower(),
                password_hash=hash_password(settings.seed_user_password),
                display_name=settings.seed_user_name,
            )
            db.add(user)
            db.flush()
            workspace = Workspace(owner_user_id=user.id, name=settings.seed_workspace_name)
            db.add(workspace)
            db.flush()
            db.add(Project(workspace_id=workspace.id, name=settings.seed_project_name, description="Seeded local project. No runs are invented.", status="active"))
            db.add(UserSettings(user_id=user.id, timezone="Asia/Kolkata", onboarding_tour_status="completed"))
            db.commit()
        else:
            # Keep the explicit public demo account usable after its password
            # is first added to a deployment's environment configuration.
            user.password_hash = hash_password(settings.seed_user_password)
            db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    seed()
