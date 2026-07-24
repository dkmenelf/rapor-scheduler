from sqlalchemy import (create_engine, Column, Integer, 
                        String, Boolean, DateTime, Text)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime
from dotenv import load_dotenv
import os

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class RaporSablon(Base):
    __tablename__ = "rapor_sablonlar"

    id          = Column(Integer, primary_key=True, index=True)
    ad          = Column(String, nullable=False)
    aciklama    = Column(String, nullable=True)
    sql_sorgu   = Column(Text, nullable=False)
    format      = Column(String, default="excel")
    kategori    = Column(String, default="Genel")

class AnomaliKural(Base):
    __tablename__ = "anomali_kurallar"

    id            = Column(Integer, primary_key=True, index=True)
    ad            = Column(String, nullable=False)
    sql_sorgu     = Column(Text, nullable=False)   # tek sayı döndürmeli
    operator      = Column(String, nullable=False)  # gt, lt, gte, lte
    esik_deger    = Column(String, nullable=False)  # karşılaştırılacak değer
    email         = Column(String, nullable=False)
    kontrol_siklik = Column(Integer, default=60)   # dakika cinsinden
    aktif         = Column(Boolean, default=True)
    son_alarm     = Column(DateTime, nullable=True)

class Kullanici(Base):
    __tablename__ = "kullanicilar"
    id       = Column(Integer, primary_key=True, index=True)
    ad       = Column(String, unique=True, nullable=False)
    sifre    = Column(String, nullable=False)
    rol      = Column(String, default="user")  # admin / user

class RaporGorev(Base):
    __tablename__ = "rapor_gorevler"
    id          = Column(Integer, primary_key=True, index=True)
    ad          = Column(String, nullable=False)
    sql_sorgu   = Column(Text, nullable=False)
    format      = Column(String, default="excel")
    cron_ifade  = Column(String, nullable=False)
    email       = Column(String, nullable=False)
    cc_email    = Column(String, nullable=True)
    aktif       = Column(Boolean, default=True)

class RaporLog(Base):
    __tablename__ = "rapor_loglar"
    id          = Column(Integer, primary_key=True, index=True)
    gorev_id    = Column(Integer, nullable=False)
    gorev_ad    = Column(String, nullable=False)
    durum       = Column(String, nullable=False)  # basarili / hata
    mesaj       = Column(Text, nullable=True)
    tarih       = Column(DateTime, default=datetime.utcnow)

def tablolari_olustur():
    Base.metadata.create_all(bind=engine)

def db_al():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()