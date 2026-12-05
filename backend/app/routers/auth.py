"""Login (JWT), the current user and the demo accounts for the login page."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select

from app.deps import DB, CurrentUser
from app.models import User
from app.schemas import DemoUserOut, Token, UserOut
from app.security import create_access_token, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


def user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id, email=user.email, name=user.name, role=user.role, org_slug=user.org.slug, org_name=user.org.name
    )


@router.post("/login", response_model=Token)
async def login(db: DB, form: Annotated[OAuth2PasswordRequestForm, Depends()]) -> Token:
    user = await db.scalar(select(User).where(User.email == form.username.strip().lower()))
    if user is None or not verify_password(form.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    return Token(access_token=create_access_token(user.id, user.role))


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser) -> UserOut:
    return user_out(user)


@router.get("/demo-users", response_model=list[DemoUserOut])
async def demo_users(db: DB) -> list[DemoUserOut]:
    """The login page shows one button per account (password: demo1234)."""
    users = await db.scalars(select(User).order_by(User.org_id, User.id))
    return [
        DemoUserOut(email=u.email, name=u.name, role=u.role, org_slug=u.org.slug, org_name=u.org.name) for u in users
    ]
