import requests

SEMA = """
IMPORTANT: These are the ONLY tables that exist. Do not use any other table names.

PostgreSQL database schema:
...

1. subeler (id, sube_kodu, sube_adi, sehir, bolge)
2. musteriler (id, musteri_no, ad_soyad, sube_id, segment, kayit_tarihi DATE)
3. islemler (id, musteri_id, sube_id, islem_tipi, tutar DECIMAL, para_birimi, tarih TIMESTAMP, durum)
   - islem_tipi values: 'Havale', 'EFT', 'Para Yatırma', 'Para Çekme', 'Döviz Alım', 'Döviz Satım'
   - durum values: 'Tamamlandı', 'İptal', 'Beklemede'
   - para_birimi values: 'TRY', 'USD', 'EUR'
4. kredi_basvurulari (id, musteri_id, sube_id, kredi_turu, talep_tutari DECIMAL, onaylanan_tutar DECIMAL, faiz_orani DECIMAL, basvuru_tarihi DATE, durum)
   - kredi_turu values: 'Konut Kredisi', 'Taşıt Kredisi', 'İhtiyaç Kredisi', 'Ticari Kredi'
   - durum values: 'Onaylandı', 'Reddedildi', 'İncelemede'
"""

ÖRNEKLER = """
Examples:
Q: En yüksek işlem hacmine sahip 10 şube
A: SELECT s.sube_adi, s.sehir, ROUND(SUM(i.tutar)::numeric, 2) as toplam_hacim FROM islemler i JOIN subeler s ON i.sube_id = s.id WHERE i.durum = 'Tamamlandı' GROUP BY s.id, s.sube_adi, s.sehir ORDER BY toplam_hacim DESC LIMIT 10;

Q: Bölge bazında müşteri dağılımı
A: SELECT s.bolge, COUNT(m.id) as musteri_sayisi FROM musteriler m JOIN subeler s ON m.sube_id = s.id GROUP BY s.bolge ORDER BY musteri_sayisi DESC LIMIT 100;

Q: Son 30 günde iptal edilen işlemler
A: SELECT i.islem_tipi, i.tutar, i.tarih, s.sube_adi FROM islemler i JOIN subeler s ON i.sube_id = s.id WHERE i.durum = 'İptal' AND i.tarih >= NOW() - INTERVAL '30 days' ORDER BY i.tarih DESC LIMIT 100;

Q: Döviz işlemlerinin para birimine göre dağılımı
A: SELECT para_birimi, COUNT(*) as adet, ROUND(SUM(tutar)::numeric, 2) as toplam FROM islemler WHERE para_birimi IN ('USD', 'EUR') AND durum = 'Tamamlandı' GROUP BY para_birimi ORDER BY toplam DESC LIMIT 100;

Q: Bu ay onaylanan kredilerin toplam tutarı
A: SELECT kredi_turu, COUNT(*) as adet, ROUND(SUM(onaylanan_tutar)::numeric, 2) as toplam FROM kredi_basvurulari WHERE durum = 'Onaylandı' AND DATE_TRUNC('month', basvuru_tarihi) = DATE_TRUNC('month', CURRENT_DATE) GROUP BY kredi_turu ORDER BY toplam DESC LIMIT 100;

Q: En fazla kredi başvurusu olan şubeler
A: SELECT s.sube_adi, s.sehir, COUNT(k.id) as basvuru_sayisi FROM kredi_basvurulari k JOIN subeler s ON k.sube_id = s.id GROUP BY s.id, s.sube_adi, s.sehir ORDER BY basvuru_sayisi DESC LIMIT 10;

Q: En aktif müşteri segmentini ve işlem alışkanlıklarını raporla
A: SELECT m.segment, i.islem_tipi, COUNT(i.id) as islem_adedi, ROUND(SUM(i.tutar)::numeric,2) as toplam_tutar, ROUND(AVG(i.tutar)::numeric,2) as ort_tutar FROM musteriler m JOIN islemler i ON m.id = i.musteri_id WHERE i.durum = 'Tamamlandı' GROUP BY m.segment, i.islem_tipi ORDER BY toplam_tutar DESC LIMIT 100;
"""

def dogal_dil_sql_cevir(soru: str) -> dict:
    prompt = f"""You are a PostgreSQL expert. Convert the Turkish question to a PostgreSQL SELECT query.

{SEMA}

{ÖRNEKLER}

STRICT RULES:
- Output ONLY the SQL query
- No markdown, no backticks, no explanation
- Only SELECT statements allowed
- Always add LIMIT 100 unless asking for aggregates
- Use exact Turkish string values as shown in schema
- For joins always use proper ON conditions
- Cast numeric results with ::numeric before ROUND
- Do NOT use subqueries or WHERE IN (SELECT ...)
- Maximum 2 tables in JOIN
- Keep queries simple

Question: {soru}
SQL:"""

    yanit = requests.post("http://localhost:11434/api/generate", json={
        "model": "llama3.2",
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0.1,
            "top_p": 0.9,
        }
    })

    sql = yanit.json()["response"].strip()
    sql = sql.replace("```sql", "").replace("```", "").strip()

    # İlk noktalı virgüle kadar al (açıklama varsa temizle)
    if ";" in sql:
        sql = sql[:sql.index(";") + 1]

    return {"sql": sql, "soru": soru}