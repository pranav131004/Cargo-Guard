
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.database import get_db
from app.models.models import Officer

bearer_scheme = HTTPBearer()


def get_current_officer(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Officer:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        token = credentials.credentials
        payload = decode_access_token(token)
        officer_id = payload.get("sub")

        if officer_id is None:
            raise credentials_exception

    except JWTError:
        raise credentials_exception

    officer = db.query(Officer).filter(Officer.id == officer_id).first()

    if officer is None:
        raise credentials_exception

    return officer
