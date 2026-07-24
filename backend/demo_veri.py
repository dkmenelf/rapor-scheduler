import sqlalchemy
from sqlalchemy import text
from faker import Faker
import random
from datetime import datetime, timedelta
from database import engine

fake = Faker('tr_TR')

def demo_veri_olustur():
    with engine.connect() as conn:

        # Tabloları oluştur
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS subeler (
                id SERIAL PRIMARY KEY,
                sube_kodu VARCHAR(10),
                sube_adi VARCHAR(100),
                sehir VARCHAR(50),
                bolge VARCHAR(50)
            )
        """))

        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS musteriler (
                id SERIAL PRIMARY KEY,
                musteri_no VARCHAR(20),
                ad_soyad VARCHAR(100),
                sube_id INTEGER,
                segment VARCHAR(20),
                kayit_tarihi DATE
            )
        """))

        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS islemler (
                id SERIAL PRIMARY KEY,
                musteri_id INTEGER,
                sube_id INTEGER,
                islem_tipi VARCHAR(30),
                tutar DECIMAL(15,2),
                para_birimi VARCHAR(5),
                tarih TIMESTAMP,
                durum VARCHAR(20)
            )
        """))

        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS kredi_basvurulari (
                id SERIAL PRIMARY KEY,
                musteri_id INTEGER,
                sube_id INTEGER,
                kredi_turu VARCHAR(30),
                talep_tutari DECIMAL(15,2),
                onaylanan_tutar DECIMAL(15,2),
                faiz_orani DECIMAL(5,2),
                basvuru_tarihi DATE,
                durum VARCHAR(20)
            )
        """))

        conn.commit()

        # Şube verisi
        sehirler = ['İstanbul', 'Ankara', 'İzmir', 'Bursa', 'Antalya', 'Adana', 'Konya', 'Gaziantep']
        bolgeler = {'İstanbul': 'Marmara', 'Ankara': 'İç Anadolu', 'İzmir': 'Ege',
                    'Bursa': 'Marmara', 'Antalya': 'Akdeniz', 'Adana': 'Akdeniz',
                    'Konya': 'İç Anadolu', 'Gaziantep': 'Güneydoğu'}

        sube_ids = []
        for i in range(1, 21):
            sehir = random.choice(sehirler)
            result = conn.execute(text("""
                INSERT INTO subeler (sube_kodu, sube_adi, sehir, bolge)
                VALUES (:kod, :ad, :sehir, :bolge)
                ON CONFLICT DO NOTHING RETURNING id
            """), {
                "kod": f"ZT{i:04d}",
                "ad": f"{sehir} {fake.street_name()} Şubesi",
                "sehir": sehir,
                "bolge": bolgeler[sehir]
            })
            row = result.fetchone()
            if row:
                sube_ids.append(row[0])
        conn.commit()

        if not sube_ids:
            result = conn.execute(text("SELECT id FROM subeler"))
            sube_ids = [r[0] for r in result.fetchall()]

        # Müşteri verisi
        segmentler = ['Bireysel', 'KOBİ', 'Kurumsal', 'Özel Bankacılık']
        musteri_ids = []
        for i in range(1, 201):
            result = conn.execute(text("""
                INSERT INTO musteriler (musteri_no, ad_soyad, sube_id, segment, kayit_tarihi)
                VALUES (:no, :ad, :sube, :seg, :tarih)
                ON CONFLICT DO NOTHING RETURNING id
            """), {
                "no": f"MUS{i:06d}",
                "ad": fake.name(),
                "sube": random.choice(sube_ids),
                "seg": random.choice(segmentler),
                "tarih": fake.date_between(start_date='-3y', end_date='today')
            })
            row = result.fetchone()
            if row:
                musteri_ids.append(row[0])
        conn.commit()

        if not musteri_ids:
            result = conn.execute(text("SELECT id FROM musteriler"))
            musteri_ids = [r[0] for r in result.fetchall()]

        # İşlem verisi
        islem_tipleri = ['Havale', 'EFT', 'Para Yatırma', 'Para Çekme', 'Döviz Alım', 'Döviz Satım']
        durumlar = ['Tamamlandı', 'Tamamlandı', 'Tamamlandı', 'İptal', 'Beklemede']
        for _ in range(500):
            conn.execute(text("""
                INSERT INTO islemler (musteri_id, sube_id, islem_tipi, tutar, para_birimi, tarih, durum)
                VALUES (:mid, :sid, :tip, :tutar, :pb, :tarih, :durum)
            """), {
                "mid": random.choice(musteri_ids),
                "sid": random.choice(sube_ids),
                "tip": random.choice(islem_tipleri),
                "tutar": round(random.uniform(100, 500000), 2),
                "pb": random.choice(['TRY', 'TRY', 'TRY', 'USD', 'EUR']),
                "tarih": fake.date_time_between(start_date='-1y', end_date='now'),
                "durum": random.choice(durumlar)
            })
        conn.commit()

        # Kredi başvuruları
        kredi_turleri = ['Konut Kredisi', 'Taşıt Kredisi', 'İhtiyaç Kredisi', 'Ticari Kredi']
        kredi_durumlari = ['Onaylandı', 'Onaylandı', 'Reddedildi', 'İncelemede']
        for _ in range(150):
            talep = round(random.uniform(10000, 2000000), 2)
            durum = random.choice(kredi_durumlari)
            onay = round(talep * random.uniform(0.7, 1.0), 2) if durum == 'Onaylandı' else 0
            conn.execute(text("""
                INSERT INTO kredi_basvurulari
                (musteri_id, sube_id, kredi_turu, talep_tutari, onaylanan_tutar, faiz_orani, basvuru_tarihi, durum)
                VALUES (:mid, :sid, :tur, :talep, :onay, :faiz, :tarih, :durum)
            """), {
                "mid": random.choice(musteri_ids),
                "sid": random.choice(sube_ids),
                "tur": random.choice(kredi_turleri),
                "talep": talep,
                "onay": onay,
                "faiz": round(random.uniform(18, 45), 2),
                "tarih": fake.date_between(start_date='-1y', end_date='today'),
                "durum": durum
            })
        conn.commit()

        print("✅ Demo veri oluşturuldu!")
        print("   - 20 Şube")
        print("   - 200 Müşteri")
        print("   - 500 İşlem")
        print("   - 150 Kredi Başvurusu")

if __name__ == "__main__":
    demo_veri_olustur()