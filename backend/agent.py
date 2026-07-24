import requests
from database import SessionLocal, RaporGorev, engine
from nlp_sql import dogal_dil_sql_cevir
from sqlalchemy import text
import os

def agent_calistir(istek: str, email: str, cron: str = None) -> dict:
    adimlar = []
    rapor_adi = "AI Raporu"
    sql = ""
    kolonlar = []
    satirlar = []
    yorum = ""

    try:
        # ADIM 1: İsteği analiz et
        adimlar.append({"adim": 1, "durum": "çalışıyor", "mesaj": "İstek analiz ediliyor..."})
        analiz = istek_analiz_et(istek)
        rapor_adi = analiz["rapor_adi"]
        adimlar[-1] = {"adim": 1, "durum": "tamam", "mesaj": f"Analiz tamamlandı: {rapor_adi}"}
# ADIM 2 & 3: SQL üret ve çalıştır (3 deneme)
        adimlar.append({"adim": 2, "durum": "çalışıyor", "mesaj": "SQL sorgusu üretiliyor..."})
        
        son_hata = None
        for deneme in range(3):
            try:
                sql_sonuc = dogal_dil_sql_cevir(analiz["sql_sorusu"] if deneme == 0 
                            else analiz["sql_sorusu"] + " (use simple JOINs only, no subqueries)")
                sql = sql_sonuc["sql"].strip().rstrip(';')
                
                adimlar[-1] = {"adim": 2, "durum": "tamam", "mesaj": f"SQL üretildi (deneme {deneme+1})"}
                
                # ADIM 3: Çalıştır
                adimlar.append({"adim": 3, "durum": "çalışıyor", "mesaj": f"Veri çekiliyor... (deneme {deneme+1})"})
                with engine.connect() as conn:
                    result = conn.execute(text(sql))
                    kolonlar = list(result.keys())
                    satirlar = [list(r) for r in result.fetchall()]
                adimlar[-1] = {"adim": 3, "durum": "tamam", "mesaj": f"{len(satirlar)} satır veri çekildi"}
                break  # Başarılı, döngüden çık
                
            except Exception as e:
                son_hata = e
                print(f"Deneme {deneme+1} başarısız: {e}")
                if deneme < 2:
                    adimlar[-1] = {"adim": 2, "durum": "çalışıyor", 
                                   "mesaj": f"SQL yeniden üretiliyor... (deneme {deneme+2})"}
                    if len(adimlar) > 1 and adimlar[-1]["adim"] == 3:
                        adimlar.pop()
                else:
                    raise Exception(f"3 denemede de SQL üretilemedi: {son_hata}")
        # ADIM 4: AI yorumu
        adimlar.append({"adim": 4, "durum": "çalışıyor", "mesaj": "AI analiz yapıyor..."})
        yorum = ai_yorum_uret(rapor_adi, kolonlar, satirlar, istek)
        adimlar[-1] = {"adim": 4, "durum": "tamam", "mesaj": "AI yorumu tamamlandı"}

        # ADIM 5: PDF oluştur
        adimlar.append({"adim": 5, "durum": "çalışıyor", "mesaj": "PDF rapor oluşturuluyor..."})
        pdf_yolu = pdf_olustur(rapor_adi, kolonlar, satirlar, yorum, istek)
        adimlar[-1] = {"adim": 5, "durum": "tamam", "mesaj": "PDF oluşturuldu"}

        # ADIM 6: Mail gönder
        adimlar.append({"adim": 6, "durum": "çalışıyor", "mesaj": f"Mail gönderiliyor: {email}"})
        from mailer import mail_gonder
        mail_gonder(alici=email, konu=f"🤖 AI Agent Raporu: {rapor_adi}", dosya_yolu=pdf_yolu)
        adimlar[-1] = {"adim": 6, "durum": "tamam", "mesaj": "Mail gönderildi"}

        # ADIM 7: Cron'a kaydet
        if cron:
            adimlar.append({"adim": 7, "durum": "çalışıyor", "mesaj": "Zamanlama kaydediliyor..."})
            db = SessionLocal()
            try:
                gorev = RaporGorev(
                    ad=rapor_adi, sql_sorgu=sql,
                    format="excel", cron_ifade=cron,
                    email=email, aktif=True
                )
                db.add(gorev)
                db.commit()
                db.refresh(gorev)
                from scheduler import gorev_ekle
                gorev_ekle(gorev)
            finally:
                db.close()
            adimlar[-1] = {"adim": 7, "durum": "tamam", "mesaj": f"Cron kaydedildi: {cron}"}

        return {
            "basarili": True,
            "rapor_adi": rapor_adi,
            "sql": sql,
            "ai_yorumu": yorum,
            "kayit_sayisi": len(satirlar),
            "adimlar": adimlar,
        }

    except Exception as e:
        if adimlar:
            adimlar[-1]["durum"] = "hata"
            adimlar[-1]["mesaj"] = str(e)
        return {"basarili": False, "hata": str(e), "adimlar": adimlar}


def istek_analiz_et(istek: str) -> dict:
    try:
        prompt = f"""Analyze this Turkish report request and extract:
1. A short report name (max 5 words, in Turkish)
2. The core data question to query (in Turkish, suitable for SQL generation)

Available tables and EXACT columns:
- subeler: id, sube_kodu, sube_adi, sehir, bolge
- musteriler: id, musteri_no, ad_soyad, sube_id, segment, kayit_tarihi
- islemler: id, musteri_id, sube_id, islem_tipi, tutar, para_birimi, tarih, durum
- kredi_basvurulari: id, musteri_id, sube_id, kredi_turu, talep_tutari, onaylanan_tutar, faiz_orani, basvuru_tarihi, durum

IMPORTANT: Use ONLY these exact table and column names.

Request: {istek}

Respond ONLY in this exact format:
RAPOR_ADI: [name]
SQL_SORUSU: [question]"""

        yanit = requests.post("http://localhost:11434/api/generate", json={
            "model": "llama3.2",
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.1}
        }, timeout=60)

        metin = yanit.json().get("response", "").strip()
        rapor_adi = "AI Raporu"
        sql_sorusu = istek

        for satir in metin.split('\n'):
            if satir.startswith("RAPOR_ADI:"):
                rapor_adi = satir.replace("RAPOR_ADI:", "").strip()
            elif satir.startswith("SQL_SORUSU:"):
                sql_sorusu = satir.replace("SQL_SORUSU:", "").strip()

        return {"rapor_adi": rapor_adi, "sql_sorusu": sql_sorusu}
    except Exception as e:
        print(f"Analiz hatası: {e}")
        return {"rapor_adi": "AI Raporu", "sql_sorusu": istek}


def ai_yorum_uret(rapor_adi: str, kolonlar: list, satirlar: list, orijinal_istek: str) -> str:
    tablo_str = " | ".join(kolonlar) + "\n"
    for satir in satirlar[:15]:
        tablo_str += " | ".join([str(x) for x in satir]) + "\n"

    prompt = f"""You are a senior banking analyst. A user requested: "{orijinal_istek}"

Data retrieved:
{tablo_str}

Write a concise analysis in Turkish with:
1. 3 key findings
2. Root cause analysis
3. One concrete recommendation

Be specific with numbers from the data. Write in Turkish."""

    try:
        yanit = requests.post("http://localhost:11434/api/generate", json={
            "model": "llama3.2",
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.3}
        }, timeout=120)
        return yanit.json().get("response", "Yorum üretilemedi.").strip()
    except Exception as e:
        return f"AI yorumu üretilemedi: {e}"


def pdf_olustur(rapor_adi: str, kolonlar: list, satirlar: list, yorum: str, istek: str) -> str:
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.lib.enums import TA_CENTER
    from datetime import datetime

    KIRMIZI = colors.HexColor('#C0001A')
    GRI = colors.HexColor('#F5F5F5')

    os.makedirs("ciktilar", exist_ok=True)
    pdf_yolu = f"ciktilar/agent_{rapor_adi.replace(' ', '_')}.pdf"

    doc = SimpleDocTemplate(pdf_yolu, pagesize=A4,
                            rightMargin=1.5*cm, leftMargin=1.5*cm,
                            topMargin=2*cm, bottomMargin=2*cm)
    elementler = []

    baslik_stili = ParagraphStyle('b', fontSize=16, textColor=colors.white,
                                  alignment=TA_CENTER, fontName='Helvetica-Bold')
    alt_stili = ParagraphStyle('a', fontSize=10, textColor=colors.white,
                               alignment=TA_CENTER, fontName='Helvetica')
    baslik_tablo = Table([
        [Paragraph("ZİRAAT TEKNOLOJİ — AI AGENT RAPORU", baslik_stili)],
        [Paragraph("Otonom Analiz Sistemi", alt_stili)]
    ], colWidths=[doc.width])
    baslik_tablo.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), KIRMIZI),
        ('TOPPADDING', (0, 0), (-1, -1), 14),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 14),
    ]))
    elementler.append(baslik_tablo)
    elementler.append(Spacer(1, 0.4*cm))

    baslik2 = ParagraphStyle('b2', fontSize=12, textColor=colors.HexColor('#333'),
                              fontName='Helvetica-Bold')
    icerik = ParagraphStyle('ic', fontSize=10, textColor=colors.HexColor('#555'),
                             fontName='Helvetica', leftIndent=20)

    elementler.append(Paragraph("Kullanici Istegi:", baslik2))
    elementler.append(Spacer(1, 0.2*cm))
    elementler.append(Paragraph(istek, icerik))
    elementler.append(Spacer(1, 0.3*cm))
    elementler.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#eee')))
    elementler.append(Spacer(1, 0.3*cm))

    elementler.append(Paragraph("AI Analizi:", baslik2))
    elementler.append(Spacer(1, 0.2*cm))
    for satir in yorum.split('\n'):
        if satir.strip():
            elementler.append(Paragraph(satir.strip(), icerik))
            elementler.append(Spacer(1, 0.1*cm))

    elementler.append(Spacer(1, 0.3*cm))
    elementler.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#eee')))
    elementler.append(Spacer(1, 0.3*cm))
    elementler.append(Paragraph("Veri:", baslik2))
    elementler.append(Spacer(1, 0.2*cm))

    if satirlar:
        tablo_verisi = [kolonlar] + [[str(x) if x is not None else '-' for x in r] for r in satirlar[:50]]
        col_w = doc.width / len(kolonlar)
        tablo = Table(tablo_verisi, colWidths=[col_w]*len(kolonlar), repeatRows=1)
        tablo.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), KIRMIZI),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, GRI]),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E0E0E0')),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ]))
        elementler.append(tablo)

    elementler.append(Spacer(1, 0.5*cm))
    alt_bilgi = ParagraphStyle('alt', fontSize=8, textColor=colors.HexColor('#999'),
                               alignment=TA_CENTER)
    elementler.append(Paragraph(
        f"Olusturma: {datetime.now().strftime('%d.%m.%Y %H:%M')} | Ziraat Teknoloji AI Agent",
        alt_bilgi))

    doc.build(elementler)
    return pdf_yolu