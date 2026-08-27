from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.models import User
from app.security import hash_password


DEMO_EMAIL = "demo@orchestai.local"
DEMO_PASSWORD = "OrchestAI-Demo-2026!"
DEMO_NAME = "OrchestAI Demo"


def seed_demo_user(db: Session, *, enabled: bool, environment: str) -> bool:
    if not enabled:
        return False
    if environment.lower() != "development":
        raise RuntimeError("The fixed demo account is allowed only in development.")
    user = db.scalar(select(User).where(User.email == DEMO_EMAIL))
    if user is None:
        user = User(full_name=DEMO_NAME, email=DEMO_EMAIL, password_hash=hash_password(DEMO_PASSWORD))
        db.add(user)
    else:
        user.full_name = DEMO_NAME
        user.password_hash = hash_password(DEMO_PASSWORD)
        user.is_active = True
    db.commit()
    return True


def main() -> None:
    with SessionLocal() as db:
        created = seed_demo_user(db, enabled=settings.enable_demo_account, environment=settings.environment)
    if created:
        print(f"Development demo account ready: {DEMO_EMAIL}")


if __name__ == "__main__":
    main()
