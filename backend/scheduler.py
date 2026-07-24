from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
import pandas as pd
import os
from mailer import mail_gonder

scheduler = BackgroundScheduler()

def scheduler_baslat():
    if not scheduler.running:
        scheduler.start()

def log_kaydet(gorev_id, gorev_ad, durum, mesaj=None):
    from database import RaporLog, SessionLocal
    db = SessionLocal()
    try:
        log = RaporLog(
            gorev_id=gorev_id,
            gorev_ad=gorev_ad,
            durum=durum,
            mesaj=mesaj
        )
        db.add(log)
        db.commit()
    finally:
        db.close()

def rapor_calistir(gorev_id, ad, sql_sorgu, format, email, cc_email=None):
    import sqlalchemy
    from database import engine
    from pdf_rapor import pdf_rapor_olustur
    try:
        print(f"🔄 Rapor çalışıyor: {ad}")
        with engine.connect() as conn:
            df = pd.read_sql_query(sqlalchemy.text(sql_sorgu), conn)

        os.makedirs("ciktilar", exist_ok=True)

        dosyalar = []

        # Excel veya CSV
        if format == "csv":
            dosya_yolu = f"ciktilar/{ad}_{gorev_id}.csv"
            df.to_csv(dosya_yolu, index=False)
        else:
            dosya_yolu = f"ciktilar/{ad}_{gorev_id}.xlsx"
            df.to_excel(dosya_yolu, index=False)
        dosyalar.append(dosya_yolu)

        # PDF her zaman oluştur
        kolonlar = list(df.columns)
        satirlar = df.astype(str).values.tolist()
        pdf_yolu = f"ciktilar/{ad}_{gorev_id}.pdf"
        pdf_rapor_olustur(ad, kolonlar, satirlar, pdf_yolu)
        dosyalar.append(pdf_yolu)

        # Mail gönder (tüm dosyaları ekle)
        for dosya in dosyalar:
            mail_gonder(
                alici=email,
                konu=f"Otomatik Rapor: {ad}",
                dosya_yolu=dosya,
                cc=cc_email if dosya == dosyalar[0] else None,
            )

        log_kaydet(gorev_id, ad, "basarili", "Rapor gönderildi (Excel + PDF)")
        print(f"✅ Tamamlandı: {ad}")

    except Exception as e:
        log_kaydet(gorev_id, ad, "hata", str(e))
        print(f"❌ Hata ({ad}): {e}")

def gorev_ekle(gorev):
    cron_parcalar = gorev.cron_ifade.split()
    trigger = CronTrigger(
        minute=cron_parcalar[0],
        hour=cron_parcalar[1],
        day=cron_parcalar[2],
        month=cron_parcalar[3],
        day_of_week=cron_parcalar[4],
    )
    scheduler.add_job(
        rapor_calistir,
        trigger=trigger,
        id=str(gorev.id),
        kwargs={
            "gorev_id": gorev.id,
            "ad": gorev.ad,
            "sql_sorgu": gorev.sql_sorgu,
            "format": gorev.format,
            "email": gorev.email,
            "cc_email": gorev.cc_email,
        },
        replace_existing=True,
    )

def gorev_sil(gorev_id):
    try:
        scheduler.remove_job(str(gorev_id))
    except:
        pass