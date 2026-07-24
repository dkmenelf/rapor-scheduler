from database import engine
from nlp_sql import dogal_dil_sql_cevir
from anomali import anomali_kontrol_et
from fastapi.responses import StreamingResponse
import csv
import io
from agent import agent_calistir
from sqlalchemy import text
from fastapi import File, UploadFile, Form
import pandas as pd
from fastapi import WebSocket, WebSocketDisconnect
import asyncio
import json
from datetime import datetime
from database import RaporGorev, RaporLog, Kullanici, AnomaliKural, RaporSablon, db_al, tablolari_olustur
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from database import RaporGorev, RaporLog, Kullanici, AnomaliKural, db_al, tablolari_olustur
from scheduler import scheduler_baslat, gorev_ekle, gorev_sil, rapor_calistir
from auth import sifre_hashle, sifre_dogrula, token_olustur, mevcut_kullanici

app = FastAPI(title="Ziraat Teknoloji — Rapor Scheduler API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
def baslat():
    tablolari_olustur()
    scheduler_baslat()
    db = next(db_al())
    try:
        # Admin kullanıcı
        mevcut = db.query(Kullanici).filter(Kullanici.ad == "admin").first()
        if not mevcut:
            admin = Kullanici(
                ad="admin",
                sifre=sifre_hashle("ziraat123"),
                rol="admin"
            )
            db.add(admin)
            db.commit()
            print("✅ Admin kullanıcı oluşturuldu: admin / ziraat123")

        # Başlangıç şablonları
        if db.query(RaporSablon).count() == 0:
            sablonlar = [
                RaporSablon(
                    ad="Şube İşlem Özeti",
                    aciklama="Tüm şubelerin işlem hacmi ve adedi",
                    sql_sorgu="SELECT s.sube_adi, s.sehir, s.bolge, COUNT(i.id) as islem_adedi, ROUND(SUM(i.tutar)::numeric,2) as toplam_hacim FROM subeler s LEFT JOIN islemler i ON s.id = i.sube_id WHERE i.durum = 'Tamamlandı' GROUP BY s.id, s.sube_adi, s.sehir, s.bolge ORDER BY toplam_hacim DESC",
                    kategori="Şube"
                ),
                RaporSablon(
                    ad="Günlük İşlem Raporu",
                    aciklama="Bugünkü tüm işlemler",
                    sql_sorgu="SELECT i.islem_tipi, i.tutar, i.para_birimi, i.durum, s.sube_adi, i.tarih FROM islemler i JOIN subeler s ON i.sube_id = s.id WHERE DATE(i.tarih) = CURRENT_DATE ORDER BY i.tarih DESC",
                    kategori="İşlem"
                ),
                RaporSablon(
                    ad="Kredi Portföy Raporu",
                    aciklama="Kredi başvurularının özeti",
                    sql_sorgu="SELECT kredi_turu, durum, COUNT(*) as adet, ROUND(SUM(talep_tutari)::numeric,2) as toplam_talep, ROUND(SUM(onaylanan_tutar)::numeric,2) as toplam_onay FROM kredi_basvurulari GROUP BY kredi_turu, durum ORDER BY kredi_turu, durum",
                    kategori="Kredi"
                ),
                RaporSablon(
                    ad="Müşteri Segment Analizi",
                    aciklama="Müşterilerin segment ve şube dağılımı",
                    sql_sorgu="SELECT m.segment, s.bolge, COUNT(m.id) as musteri_sayisi FROM musteriler m JOIN subeler s ON m.sube_id = s.id GROUP BY m.segment, s.bolge ORDER BY musteri_sayisi DESC",
                    kategori="Müşteri"
                ),
                RaporSablon(
                    ad="Döviz İşlem Raporu",
                    aciklama="USD ve EUR işlemlerinin özeti",
                    sql_sorgu="SELECT para_birimi, islem_tipi, COUNT(*) as adet, ROUND(SUM(tutar)::numeric,2) as toplam FROM islemler WHERE para_birimi IN ('USD','EUR') AND durum='Tamamlandı' GROUP BY para_birimi, islem_tipi ORDER BY para_birimi, toplam DESC",
                    kategori="Döviz"
                ),
            ]
            for s in sablonlar:
                db.add(s)
            db.commit()
            print("✅ Başlangıç şablonları oluşturuldu")
    finally:
        db.close()
# --- Pydantic Şemaları ---
class GorevOlustur(BaseModel):
    ad: str
    sql_sorgu: str
    format: str = "excel"
    cron_ifade: str
    email: str
    cc_email: Optional[str] = None

class GorevYanit(BaseModel):
    id: int
    ad: str
    sql_sorgu: str
    format: str
    cron_ifade: str
    email: str
    cc_email: Optional[str]
    aktif: bool

    class Config:
        from_attributes = True

class LogYanit(BaseModel):
    id: int
    gorev_id: int
    gorev_ad: str
    durum: str
    mesaj: Optional[str]
    tarih: str

    class Config:
        from_attributes = True

# --- Auth ---
@app.post("/login")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(db_al)):
    kullanici = db.query(Kullanici).filter(Kullanici.ad == form.username).first()
    if not kullanici or not sifre_dogrula(form.password, kullanici.sifre):
        raise HTTPException(status_code=401, detail="Kullanıcı adı veya şifre hatalı")
    token = token_olustur({"sub": kullanici.ad, "rol": kullanici.rol})
    return {"access_token": token, "token_type": "bearer"}

# --- Görevler ---
@app.get("/gorevler", response_model=list[GorevYanit])
def gorevleri_listele(db: Session = Depends(db_al), _=Depends(mevcut_kullanici)):
    return db.query(RaporGorev).all()

@app.post("/gorevler", response_model=GorevYanit)
def gorev_olustur(veri: GorevOlustur, db: Session = Depends(db_al), _=Depends(mevcut_kullanici)):
    yeni = RaporGorev(**veri.dict())
    db.add(yeni)
    db.commit()
    db.refresh(yeni)
    gorev_ekle(yeni)
    return yeni

@app.patch("/gorevler/{gorev_id}/toggle")
def gorev_toggle(gorev_id: int, db: Session = Depends(db_al), _=Depends(mevcut_kullanici)):
    gorev = db.query(RaporGorev).filter(RaporGorev.id == gorev_id).first()
    if not gorev:
        raise HTTPException(status_code=404, detail="Görev bulunamadı")
    gorev.aktif = not gorev.aktif
    if gorev.aktif:
        gorev_ekle(gorev)
    else:
        gorev_sil(gorev_id)
    db.commit()
    return {"aktif": gorev.aktif}

@app.delete("/gorevler/{gorev_id}")
def gorev_kaldir(gorev_id: int, db: Session = Depends(db_al), _=Depends(mevcut_kullanici)):
    gorev = db.query(RaporGorev).filter(RaporGorev.id == gorev_id).first()
    if not gorev:
        raise HTTPException(status_code=404, detail="Görev bulunamadı")
    gorev_sil(gorev_id)
    db.delete(gorev)
    db.commit()
    return {"mesaj": "Görev silindi"}

@app.post("/gorevler/{gorev_id}/calistir")
def gorevi_hemen_calistir(gorev_id: int, db: Session = Depends(db_al), _=Depends(mevcut_kullanici)):
    gorev = db.query(RaporGorev).filter(RaporGorev.id == gorev_id).first()
    if not gorev:
        raise HTTPException(status_code=404, detail="Görev bulunamadı")
    rapor_calistir(
        gorev_id=gorev.id,
        ad=gorev.ad,
        sql_sorgu=gorev.sql_sorgu,
        format=gorev.format,
        email=gorev.email,
        cc_email=gorev.cc_email,
    )
    return {"mesaj": f"'{gorev.ad}' raporu çalıştırıldı!"}

# --- Loglar ---
@app.get("/loglar")
def loglari_listele(db: Session = Depends(db_al), _=Depends(mevcut_kullanici)):
    loglar = db.query(RaporLog).order_by(RaporLog.tarih.desc()).limit(100).all()
    return [
        {
            "id": l.id,
            "gorev_id": l.gorev_id,
            "gorev_ad": l.gorev_ad,
            "durum": l.durum,
            "mesaj": l.mesaj,
            "tarih": l.tarih.strftime("%d.%m.%Y %H:%M"),
        }
        for l in loglar
    ]

# --- SQL Önizleme ---
@app.post("/onizle")
def sql_onizle(veri: dict, db: Session = Depends(db_al), _=Depends(mevcut_kullanici)):
    from sqlalchemy import text
    sql = veri.get("sql_sorgu", "").strip()
    if not sql.lower().startswith("select"):
        raise HTTPException(status_code=400, detail="Sadece SELECT sorguları çalıştırılabilir")
    try:
        result = db.execute(text(sql))
        kolonlar = list(result.keys())
        satirlar = [list(r) for r in result.fetchmany(10)]
        return {"kolonlar": kolonlar, "satirlar": satirlar}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    
@app.get("/dashboard")
def dashboard_verileri(db: Session = Depends(db_al), _=Depends(mevcut_kullanici)):
    from sqlalchemy import text
    with engine.connect() as conn:
        # İşlem tipi dağılımı
        islem_dagilim = conn.execute(text("""
            SELECT islem_tipi, COUNT(*) as adet, ROUND(SUM(tutar)::numeric, 2) as toplam
            FROM islemler WHERE durum = 'Tamamlandı'
            GROUP BY islem_tipi ORDER BY toplam DESC
        """)).fetchall()

        # Aylık işlem hacmi (son 6 ay)
        aylik_hacim = conn.execute(text("""
            SELECT TO_CHAR(tarih, 'MM/YYYY') as ay,
                   COUNT(*) as adet,
                   ROUND(SUM(tutar)::numeric, 2) as toplam
            FROM islemler
            WHERE tarih >= NOW() - INTERVAL '6 months'
            GROUP BY TO_CHAR(tarih, 'MM/YYYY')
            ORDER BY MIN(tarih)
        """)).fetchall()

        # Bölge bazlı müşteri dağılımı
        bolge_musteri = conn.execute(text("""
            SELECT s.bolge, COUNT(m.id) as musteri_sayisi
            FROM musteriler m JOIN subeler s ON m.sube_id = s.id
            GROUP BY s.bolge ORDER BY musteri_sayisi DESC
        """)).fetchall()

        # Kredi onay oranı
        kredi_durum = conn.execute(text("""
            SELECT durum, COUNT(*) as adet
            FROM kredi_basvurulari
            GROUP BY durum
        """)).fetchall()

        # Segment dağılımı
        segment = conn.execute(text("""
            SELECT segment, COUNT(*) as adet
            FROM musteriler GROUP BY segment
        """)).fetchall()

        # Özet rakamlar
        ozet = conn.execute(text("""
            SELECT
                (SELECT COUNT(*) FROM musteriler) as toplam_musteri,
                (SELECT COUNT(*) FROM islemler WHERE durum='Tamamlandı') as tamamlanan_islem,
                (SELECT ROUND(SUM(tutar)::numeric/1000000, 2) FROM islemler WHERE durum='Tamamlandı') as hacim_milyon,
                (SELECT COUNT(*) FROM kredi_basvurulari WHERE durum='Onaylandı') as onaylanan_kredi
        """)).fetchone()

    return {
        "ozet": {
            "toplam_musteri": ozet[0],
            "tamamlanan_islem": ozet[1],
            "hacim_milyon": float(ozet[2]),
            "onaylanan_kredi": ozet[3],
        },
        "islem_dagilim": [{"tip": r[0], "adet": r[1], "toplam": float(r[2])} for r in islem_dagilim],
        "aylik_hacim": [{"ay": r[0], "adet": r[1], "toplam": float(r[2])} for r in aylik_hacim],
        "bolge_musteri": [{"bolge": r[0], "sayi": r[1]} for r in bolge_musteri],
        "kredi_durum": [{"durum": r[0], "adet": r[1]} for r in kredi_durum],
        "segment": [{"segment": r[0], "adet": r[1]} for r in segment],
    }

# --- Anomali Kuralları ---
class AnomaliOlustur(BaseModel):
    ad: str
    sql_sorgu: str
    operator: str        # gt, lt, gte, lte, eq
    esik_deger: str
    email: str
    kontrol_siklik: int = 60

class AnomaliYanit(BaseModel):
    id: int
    ad: str
    sql_sorgu: str
    operator: str
    esik_deger: str
    email: str
    kontrol_siklik: int
    aktif: bool

    class Config:
        from_attributes = True

@app.get("/anomaliler", response_model=list[AnomaliYanit])
def anomalileri_listele(db: Session = Depends(db_al), _=Depends(mevcut_kullanici)):
    return db.query(AnomaliKural).all()

@app.post("/anomaliler", response_model=AnomaliYanit)
def anomali_olustur(veri: AnomaliOlustur, db: Session = Depends(db_al), _=Depends(mevcut_kullanici)):
    yeni = AnomaliKural(**veri.dict())
    db.add(yeni)
    db.commit()
    db.refresh(yeni)
    # Scheduler'a ekle
    from scheduler import scheduler
    from apscheduler.triggers.interval import IntervalTrigger
    scheduler.add_job(
        anomali_kontrol_et,
        trigger=IntervalTrigger(minutes=veri.kontrol_siklik),
        id=f"anomali_{yeni.id}",
        kwargs={"kural_id": yeni.id},
        replace_existing=True,
    )
    return yeni

@app.delete("/anomaliler/{anomali_id}")
def anomali_sil(anomali_id: int, db: Session = Depends(db_al), _=Depends(mevcut_kullanici)):
    kural = db.query(AnomaliKural).filter(AnomaliKural.id == anomali_id).first()
    if not kural:
        raise HTTPException(status_code=404, detail="Kural bulunamadı")
    from scheduler import scheduler
    try:
        scheduler.remove_job(f"anomali_{anomali_id}")
    except:
        pass
    db.delete(kural)
    db.commit()
    return {"mesaj": "Kural silindi"}

@app.post("/anomaliler/{anomali_id}/test")
def anomali_test(anomali_id: int, _=Depends(mevcut_kullanici)):
    anomali_kontrol_et(anomali_id)
    return {"mesaj": "Anomali kontrolü çalıştırıldı"}

@app.post("/dogal-dil-sql")
def dogal_dil_sorgu(veri: dict, db: Session = Depends(db_al), _=Depends(mevcut_kullanici)):
    soru = veri.get("soru", "").strip()
    if not soru:
        raise HTTPException(status_code=400, detail="Soru boş olamaz")
    try:
        sonuc = dogal_dil_sql_cevir(soru)
        from sqlalchemy import text
        result = db.execute(text(sonuc["sql"]))
        kolonlar = list(result.keys())
        satirlar = [list(r) for r in result.fetchmany(100)]
        return {
            "soru": soru,
            "sql": sonuc["sql"],
            "kolonlar": kolonlar,
            "satirlar": satirlar,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    
@app.get("/gorevler/{gorev_id}/stream")
def rapor_stream(gorev_id: int, db: Session = Depends(db_al), _=Depends(mevcut_kullanici)):
    gorev = db.query(RaporGorev).filter(RaporGorev.id == gorev_id).first()
    if not gorev:
        raise HTTPException(status_code=404, detail="Görev bulunamadı")

    if not gorev.sql_sorgu.strip().lower().startswith("select"):
        raise HTTPException(status_code=400, detail="Sadece SELECT sorguları desteklenir")

    try:
        with engine.connect() as conn:
            result = conn.execute(text(gorev.sql_sorgu))
            kolonlar = list(result.keys())
            satirlar = result.fetchall()

        output = io.BytesIO()
        output.write(u'\ufeff'.encode('utf-8'))  # BOM — Excel Türkçe okusun
        
        wrapper = io.TextIOWrapper(output, encoding='utf-8', newline='')
        writer = csv.writer(wrapper)
        writer.writerow(kolonlar)
        for satir in satirlar:
            writer.writerow([str(x) if x is not None else "" for x in satir])
        wrapper.flush()
        wrapper.detach()

        output.seek(0)
        dosya_adi = gorev.ad.encode('ascii', 'ignore').decode() + ".csv"

        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv; charset=utf-8-sig",
            headers={"Content-Disposition": f"attachment; filename={dosya_adi}"}
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    
@app.post("/cok-kaynakli-rapor")
async def cok_kaynakli_rapor(
    dosya: UploadFile = File(...),
    sql_sorgu: str = Form(...),
    birlestir_kolonu: str = Form(...),
    _=Depends(mevcut_kullanici)
):
    from sqlalchemy import text
    import os

    if not sql_sorgu.strip().lower().startswith("select"):
        raise HTTPException(status_code=400, detail="Sadece SELECT sorguları desteklenir")

    try:
        icerik = await dosya.read()
        csv_df = pd.read_csv(io.BytesIO(icerik))

        with engine.connect() as conn:
            db_df = pd.read_sql_query(text(sql_sorgu), conn)

        if birlestir_kolonu not in csv_df.columns or birlestir_kolonu not in db_df.columns:
            raise HTTPException(
                status_code=400,
                detail=f"'{birlestir_kolonu}' kolonu bulunamadı. "
                       f"CSV kolonları: {list(csv_df.columns)}, "
                       f"DB kolonları: {list(db_df.columns)}"
            )

        birlesik = pd.merge(db_df, csv_df, on=birlestir_kolonu, how="left")

        output = io.BytesIO()
        birlesik.to_excel(output, index=False)
        output.seek(0)

        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=birlesik_rapor.xlsx"}
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    
# --- Rapor Şablonları ---
class SablonOlustur(BaseModel):
    ad: str
    aciklama: Optional[str] = None
    sql_sorgu: str
    format: str = "excel"
    kategori: str = "Genel"

class SablonYanit(BaseModel):
    id: int
    ad: str
    aciklama: Optional[str]
    sql_sorgu: str
    format: str
    kategori: str

    class Config:
        from_attributes = True

@app.get("/sablonlar", response_model=list[SablonYanit])
def sablonlari_listele(db: Session = Depends(db_al), _=Depends(mevcut_kullanici)):
    return db.query(RaporSablon).all()

@app.post("/sablonlar", response_model=SablonYanit)
def sablon_olustur(veri: SablonOlustur, db: Session = Depends(db_al), _=Depends(mevcut_kullanici)):
    yeni = RaporSablon(**veri.dict())
    db.add(yeni)
    db.commit()
    db.refresh(yeni)
    return yeni

@app.delete("/sablonlar/{sablon_id}")
def sablon_sil(sablon_id: int, db: Session = Depends(db_al), _=Depends(mevcut_kullanici)):
    sablon = db.query(RaporSablon).filter(RaporSablon.id == sablon_id).first()
    if not sablon:
        raise HTTPException(status_code=404, detail="Şablon bulunamadı")
    db.delete(sablon)
    db.commit()
    return {"mesaj": "Şablon silindi"}

# --- Kullanıcı Yönetimi ---
class KullaniciOlustur(BaseModel):
    ad: str
    sifre: str
    rol: str = "user"

class KullaniciYanit(BaseModel):
    id: int
    ad: str
    rol: str

    class Config:
        from_attributes = True

@app.get("/kullanicilar", response_model=list[KullaniciYanit])
def kullanicilari_listele(db: Session = Depends(db_al), kullanici=Depends(mevcut_kullanici)):
    if kullanici.rol != "admin":
        raise HTTPException(status_code=403, detail="Yetersiz yetki")
    return db.query(Kullanici).all()

@app.post("/kullanicilar", response_model=KullaniciYanit)
def kullanici_olustur(veri: KullaniciOlustur, db: Session = Depends(db_al), kullanici=Depends(mevcut_kullanici)):
    if kullanici.rol != "admin":
        raise HTTPException(status_code=403, detail="Yetersiz yetki")
    mevcut = db.query(Kullanici).filter(Kullanici.ad == veri.ad).first()
    if mevcut:
        raise HTTPException(status_code=400, detail="Bu kullanıcı adı zaten mevcut")
    yeni = Kullanici(ad=veri.ad, sifre=sifre_hashle(veri.sifre), rol=veri.rol)
    db.add(yeni)
    db.commit()
    db.refresh(yeni)
    return yeni

@app.delete("/kullanicilar/{kullanici_id}")
def kullanici_sil(kullanici_id: int, db: Session = Depends(db_al), kullanici=Depends(mevcut_kullanici)):
    if kullanici.rol != "admin":
        raise HTTPException(status_code=403, detail="Yetersiz yetki")
    hedef = db.query(Kullanici).filter(Kullanici.id == kullanici_id).first()
    if not hedef:
        raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı")
    if hedef.ad == "admin":
        raise HTTPException(status_code=400, detail="Admin silinemez")
    db.delete(hedef)
    db.commit()
    return {"mesaj": "Kullanıcı silindi"}

@app.patch("/kullanicilar/{kullanici_id}/sifre")
def sifre_degistir(kullanici_id: int, veri: dict, db: Session = Depends(db_al), kullanici=Depends(mevcut_kullanici)):
    if kullanici.rol != "admin" and kullanici.id != kullanici_id:
        raise HTTPException(status_code=403, detail="Yetersiz yetki")
    hedef = db.query(Kullanici).filter(Kullanici.id == kullanici_id).first()
    if not hedef:
        raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı")
    hedef.sifre = sifre_hashle(veri.get("sifre", ""))
    db.commit()
    return {"mesaj": "Şifre güncellendi"}

@app.get("/ben")
def kim_oldugum(kullanici=Depends(mevcut_kullanici)):
    return {"id": kullanici.id, "ad": kullanici.ad, "rol": kullanici.rol}

@app.post("/ai-yorum")
def ai_yorum_uret(veri: dict, _=Depends(mevcut_kullanici)):
    import requests as req
    
    kolonlar = veri.get("kolonlar", [])
    satirlar = veri.get("satirlar", [])
    rapor_adi = veri.get("rapor_adi", "Rapor")

    if not satirlar:
        raise HTTPException(status_code=400, detail="Veri bulunamadı")

    # İlk 20 satırı özetle
    ozet_satirlar = satirlar[:20]
    tablo_str = " | ".join(kolonlar) + "\n"
    for satir in ozet_satirlar:
        tablo_str += " | ".join([str(x) for x in satir]) + "\n"

    prompt = f"""You are a senior business analyst at a Turkish bank. Analyze this report data and provide insights in Turkish.

Report name: {rapor_adi}
Total rows: {len(satirlar)}

Data sample:
{tablo_str}

Provide exactly 3 key insights in Turkish. Format your response as:
1. [insight]
2. [insight]  
3. [insight]

Then add one short recommendation starting with "💡 Öneri:"
Keep it concise and business-focused. Write in Turkish."""

    try:
        yanit = req.post("http://localhost:11434/api/generate", json={
            "model": "llama3.2",
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.3}
        }, timeout=60)
        yorum = yanit.json()["response"].strip()
        return {"yorum": yorum}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
@app.post("/karsilastir")
def rapor_karsilastir(veri: dict, db: Session = Depends(db_al), _=Depends(mevcut_kullanici)):
    from sqlalchemy import text

    sql = veri.get("sql", "").strip()
    donem1_baslangic = veri.get("donem1_baslangic")
    donem1_bitis = veri.get("donem1_bitis")
    donem2_baslangic = veri.get("donem2_baslangic")
    donem2_bitis = veri.get("donem2_bitis")
    karsilastir_kolonu = veri.get("karsilastir_kolonu", "")

    if not sql.lower().startswith("select"):
        raise HTTPException(status_code=400, detail="Sadece SELECT sorguları desteklenir")

    try:
        with engine.connect() as conn:
            # Dönem 1
            sql1 = text(sql.replace("{BASLANGIC}", donem1_baslangic).replace("{BITIS}", donem1_bitis))
            r1 = conn.execute(sql1)
            kolonlar = list(r1.keys())
            satirlar1 = [list(r) for r in r1.fetchall()]

            # Dönem 2
            sql2 = text(sql.replace("{BASLANGIC}", donem2_baslangic).replace("{BITIS}", donem2_bitis))
            r2 = conn.execute(sql2)
            satirlar2 = [list(r) for r in r2.fetchall()]

        # Karşılaştırma kolonu indexi
        try:
            kolon_idx = kolonlar.index(karsilastir_kolonu)
        except ValueError:
            kolon_idx = 0

        # Dict'e çevir
        def satirlari_dict(satirlar):
            return {str(s[kolon_idx]): s for s in satirlar}

        dict1 = satirlari_dict(satirlar1)
        dict2 = satirlari_dict(satirlar2)

        # Tüm anahtarları birleştir
        tum_anahtarlar = sorted(set(list(dict1.keys()) + list(dict2.keys())))

        karsilastirma = []
        for anahtar in tum_anahtarlar:
            s1 = dict1.get(anahtar, [None] * len(kolonlar))
            s2 = dict2.get(anahtar, [None] * len(kolonlar))
            karsilastirma.append({
                "anahtar": anahtar,
                "donem1": s1,
                "donem2": s2,
            })

        return {
            "kolonlar": kolonlar,
            "karsilastirma": karsilastirma,
            "donem1_label": f"{donem1_baslangic} / {donem1_bitis}",
            "donem2_label": f"{donem2_baslangic} / {donem2_bitis}",
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    
# --- WebSocket Bağlantı Yöneticisi ---
class BaglantiYoneticisi:
    def __init__(self):
        self.aktif_baglantilar: list[WebSocket] = []

    async def baglan(self, websocket: WebSocket):
        await websocket.accept()
        self.aktif_baglantilar.append(websocket)

    def ayril(self, websocket: WebSocket):
        if websocket in self.aktif_baglantilar:
            self.aktif_baglantilar.remove(websocket)

    async def herkese_gonder(self, mesaj: dict):
        kapatilacaklar = []
        for baglanti in self.aktif_baglantilar:
            try:
                await baglanti.send_json(mesaj)
            except:
                kapatilacaklar.append(baglanti)
        for b in kapatilacaklar:
            self.ayril(b)

yonetici = BaglantiYoneticisi()

async def canli_veri_uret():
    while True:
        try:
            with engine.connect() as conn:
                # Anlık istatistikler
                ozet = conn.execute(text("""
                    SELECT
                        (SELECT COUNT(*) FROM islemler WHERE tarih >= NOW() - INTERVAL '1 hour') as son_1_saat,
                        (SELECT COUNT(*) FROM islemler WHERE DATE(tarih) = CURRENT_DATE) as bugun,
                        (SELECT COALESCE(ROUND(SUM(tutar)::numeric,2),0) FROM islemler 
                         WHERE DATE(tarih) = CURRENT_DATE AND durum='Tamamlandı') as bugun_hacim,
                        (SELECT COUNT(*) FROM islemler WHERE durum='Beklemede') as bekleyen,
                        (SELECT COUNT(*) FROM kredi_basvurulari 
                         WHERE basvuru_tarihi = CURRENT_DATE) as bugun_kredi,
                        (SELECT COUNT(*) FROM musteriler 
                         WHERE kayit_tarihi = CURRENT_DATE) as bugun_musteri
                """)).fetchone()

                # Son 5 işlem
                son_islemler = conn.execute(text("""
                    SELECT i.islem_tipi, i.tutar, i.para_birimi, i.durum, 
                           s.sube_adi, TO_CHAR(i.tarih, 'HH24:MI:SS') as saat
                    FROM islemler i JOIN subeler s ON i.sube_id = s.id
                    ORDER BY i.tarih DESC LIMIT 5
                """)).fetchall()

                # Saatlik trend (son 6 saat)
                saatlik = conn.execute(text("""
                    SELECT TO_CHAR(DATE_TRUNC('hour', tarih), 'HH24:00') as saat,
                           COUNT(*) as adet
                    FROM islemler
                    WHERE tarih >= NOW() - INTERVAL '6 hours'
                    GROUP BY DATE_TRUNC('hour', tarih)
                    ORDER BY DATE_TRUNC('hour', tarih)
                """)).fetchall()

            mesaj = {
                "tip": "guncelleme",
                "zaman": datetime.utcnow().strftime("%H:%M:%S"),
                "ozet": {
                    "son_1_saat": ozet[0],
                    "bugun": ozet[1],
                    "bugun_hacim": float(ozet[2]),
                    "bekleyen": ozet[3],
                    "bugun_kredi": ozet[4],
                    "bugun_musteri": ozet[5],
                },
                "son_islemler": [
                    {
                        "tip": r[0], "tutar": float(r[1]),
                        "para_birimi": r[2], "durum": r[3],
                        "sube": r[4], "saat": r[5]
                    } for r in son_islemler
                ],
                "saatlik_trend": [
                    {"saat": r[0], "adet": r[1]} for r in saatlik
                ],
            }
            await yonetici.herkese_gonder(mesaj)
        except Exception as e:
            print(f"WebSocket veri hatası: {e}")

        await asyncio.sleep(5)  # Her 5 saniyede güncelle

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await yonetici.baglan(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        yonetici.ayril(websocket)

@app.on_event("startup")
async def ws_baslat():
    asyncio.create_task(canli_veri_uret())

@app.post("/agent")
def agent_endpoint(veri: dict, _=Depends(mevcut_kullanici)):
    istek = veri.get("istek", "").strip()
    email = veri.get("email", "")
    cron = veri.get("cron", None)

    if not istek or not email:
        raise HTTPException(status_code=400, detail="İstek ve email zorunlu")

    sonuc = agent_calistir(istek, email, cron)
    return sonuc