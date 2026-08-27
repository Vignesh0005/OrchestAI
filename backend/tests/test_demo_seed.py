from sqlalchemy import select
from sqlalchemy.orm import Session
import pytest

from app.database import Base, engine
from app.models import User
from app.security import verify_password
from app.seed_demo import DEMO_EMAIL, DEMO_PASSWORD, seed_demo_user


def test_demo_account_is_explicit_and_development_only() -> None:
    Base.metadata.create_all(bind=engine)
    with Session(engine) as db:
        assert not seed_demo_user(db, enabled=False, environment="development")
        assert db.scalar(select(User).where(User.email == DEMO_EMAIL)) is None
        assert seed_demo_user(db, enabled=True, environment="development")
        user = db.scalar(select(User).where(User.email == DEMO_EMAIL))
        assert user is not None
        assert verify_password(DEMO_PASSWORD, user.password_hash)
        with pytest.raises(RuntimeError):
            seed_demo_user(db, enabled=True, environment="production")
    Base.metadata.drop_all(bind=engine)
