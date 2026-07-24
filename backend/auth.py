from datetime import datetime, timedelta
from jose import JWTError, jwt
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from database import Kullanici, db_al
from dotenv import load_dotenv
import os

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = os.getenv("ALGORITHM")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES"))

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")

def sifre_hashle(sifre: str) -> str:
    return pwd_context.hash(sifre)

def sifre_dogrula(sifre: str, hashed: str) -> bool:
    return pwd_context.verify(sifre, hashed)

def token_olustur(data: dict) -> str:
    kopya = data.copy()
    bitis = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    kopya.update({"exp": bitis})
    return jwt.encode(kopya, SECRET_KEY, algorithm=ALGORITHM)

def mevcut_kullanici(token: str = Depends(oauth2_scheme), db: Session = Depends(db_al)):
    hata = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Geçersiz veya süresi dolmuş token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        kullanici_adi = payload.get("sub")
        if not kullanici_adi:
            raise hata
    except JWTError:
        raise hata

    kullanici = db.query(Kullanici).filter(Kullanici.ad == kullanici_adi).first()
    if not kullanici:
        raise hata
    return kullanici