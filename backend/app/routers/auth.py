from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import User
from app.schemas import AuthResponse, SignInRequest, SignUpRequest, UserResponse
from app.security import create_session_token, decode_session_token, hash_password, verify_password


router = APIRouter(prefix="/api/auth", tags=["authentication"])
DbSession = Annotated[Session, Depends(get_db)]


def _public_user(user: User) -> UserResponse:
    return UserResponse.model_validate(user)


def _set_session_cookie(response: Response, user: User) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=create_session_token(user.id),
        max_age=settings.session_lifetime_hours * 60 * 60,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        path="/",
    )


def _find_current_user(session_token: str | None, db: Session) -> User | None:
    if not session_token:
        return None
    user_id = decode_session_token(session_token)
    if user_id is None:
        return None
    return db.get(User, user_id)


def require_current_user(
    db: DbSession,
    session_token: Annotated[str | None, Cookie(alias=settings.session_cookie_name)] = None,
) -> User:
    try:
        user = _find_current_user(session_token, db)
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail="The authentication database is unavailable.") from error
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Authentication required.")
    return user


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(request: SignUpRequest, response: Response, db: DbSession) -> AuthResponse:
    email = request.email.strip().lower()
    try:
        if db.scalar(select(User).where(User.email == email)) is not None:
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        user = User(
            full_name=request.full_name.strip(),
            email=email,
            password_hash=hash_password(request.password),
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    except HTTPException:
        raise
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists.") from error
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(status_code=503, detail="The authentication database is unavailable.") from error
    _set_session_cookie(response, user)
    return AuthResponse(user=_public_user(user))


@router.post("/signin", response_model=AuthResponse)
def signin(request: SignInRequest, response: Response, db: DbSession) -> AuthResponse:
    try:
        user = db.scalar(select(User).where(User.email == request.email.strip().lower()))
    except SQLAlchemyError as error:
        raise HTTPException(status_code=503, detail="The authentication database is unavailable.") from error
    if user is None or not verify_password(request.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect email or password.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="This account is disabled.")
    _set_session_cookie(response, user)
    return AuthResponse(user=_public_user(user))


@router.get("/me", response_model=UserResponse)
def current_user(
    db: DbSession,
    session_token: Annotated[str | None, Cookie(alias=settings.session_cookie_name)] = None,
) -> UserResponse:
    user = require_current_user(db, session_token)
    return _public_user(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response) -> Response:
    response.delete_cookie(settings.session_cookie_name, path="/")
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
