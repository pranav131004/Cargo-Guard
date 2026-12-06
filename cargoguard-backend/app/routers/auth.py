
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.deps import get_current_officer
from app.core.security import create_access_token, hash_password, verify_password
from app.database import get_db
from app.models.models import Officer
from app.schemas.schemas import OfficerCreate, OfficerLogin, OfficerOut, Token

router = APIRouter(prefix="/auth", tags=["auth"])


# ---------- Register ----------

@router.post("/register", response_model=OfficerOut, status_code=status.HTTP_201_CREATED)
def register(
    payload: OfficerCreate,
    db: Session = Depends(get_db),
):
    existing = db.query(Officer).filter(Officer.email == payload.email).first()

    if existing:
        raise HTTPException(
            status_code=400,
            detail="Email already registered",
        )

    officer = Officer(
        full_name=payload.full_name,
        email=payload.email,
        password_hash=hash_password(payload.password),
    )

    db.add(officer)
    db.commit()
    db.refresh(officer)

    return officer


# ---------- JSON Login (for React frontend) ----------

@router.post("/login", response_model=Token)
def login(
    payload: OfficerLogin,
    db: Session = Depends(get_db),
):
    officer = db.query(Officer).filter(Officer.email == payload.email).first()

    if not officer or not verify_password(
        payload.password,
        officer.password_hash,
    ):
        raise HTTPException(
            status_code=401,
            detail="Incorrect email or password",
        )

    access_token = create_access_token(data={"sub": str(officer.id)})

    return Token(
        access_token=access_token,
        officer=officer,
    )


# ---------- OAuth2 Token (for Swagger authorization) ----------

@router.post("/token")
def token(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    # Swagger sends the email in the "username" field
    officer = (
        db.query(Officer)
        .filter(Officer.email == form_data.username)
        .first()
    )

    if not officer or not verify_password(
        form_data.password,
        officer.password_hash,
    ):
        raise HTTPException(
            status_code=401,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(data={"sub": str(officer.id)})

    return {
        "access_token": access_token,
        "token_type": "bearer",
    }


# ---------- Current Officer ----------

@router.get("/me", response_model=OfficerOut)
def me(
    current_officer: Officer = Depends(get_current_officer),
):
    return current_officer
