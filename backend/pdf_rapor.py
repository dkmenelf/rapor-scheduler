from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from datetime import datetime
import os

ZIRAAT_KIRMIZI = colors.HexColor('#C0001A')
ZIRAAT_KOYU = colors.HexColor('#8B0000')
ACIK_GRI = colors.HexColor('#F5F5F5')
ORTA_GRI = colors.HexColor('#E0E0E0')

def pdf_rapor_olustur(ad: str, kolonlar: list, satirlar: list, dosya_yolu: str):
    doc = SimpleDocTemplate(
        dosya_yolu,
        pagesize=A4,
        rightMargin=1.5*cm,
        leftMargin=1.5*cm,
        topMargin=2*cm,
        bottomMargin=2*cm,
    )

    styles = getSampleStyleSheet()
    elementler = []

    # Başlık alanı
    baslik_stili = ParagraphStyle(
        'baslik', fontSize=18, textColor=colors.white,
        alignment=TA_CENTER, fontName='Helvetica-Bold', spaceAfter=4
    )
    alt_baslik_stili = ParagraphStyle(
        'altbaslik', fontSize=10, textColor=colors.white,
        alignment=TA_CENTER, fontName='Helvetica'
    )

    baslik_tablo = Table([[
        Paragraph("🌾 ZİRAAT TEKNOLOJİ", baslik_stili),
    ], [
        Paragraph("Raporlama & İş Zekası Birimi", alt_baslik_stili),
    ]], colWidths=[doc.width])

    baslik_tablo.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), ZIRAAT_KIRMIZI),
        ('ROWBACKGROUNDS', (0,0), (-1,-1), [ZIRAAT_KIRMIZI, ZIRAAT_KOYU]),
        ('TOPPADDING', (0,0), (-1,-1), 14),
        ('BOTTOMPADDING', (0,0), (-1,-1), 14),
        ('LEFTPADDING', (0,0), (-1,-1), 20),
        ('RIGHTPADDING', (0,0), (-1,-1), 20),
        ('ROUNDEDCORNERS', [8, 8, 8, 8]),
    ]))
    elementler.append(baslik_tablo)
    elementler.append(Spacer(1, 0.5*cm))

    # Rapor bilgileri
    bilgi_stili = ParagraphStyle(
        'bilgi', fontSize=10, textColor=colors.HexColor('#333333'),
        fontName='Helvetica'
    )
    rapor_adi_stili = ParagraphStyle(
        'raporadi', fontSize=14, textColor=ZIRAAT_KIRMIZI,
        fontName='Helvetica-Bold'
    )

    elementler.append(Paragraph(ad, rapor_adi_stili))
    elementler.append(Spacer(1, 0.2*cm))
    elementler.append(Paragraph(
        f"Oluşturma Tarihi: {datetime.now().strftime('%d.%m.%Y %H:%M')}  |  "
        f"Toplam Kayıt: {len(satirlar)}",
        bilgi_stili
    ))
    elementler.append(Spacer(1, 0.3*cm))
    elementler.append(HRFlowable(width="100%", thickness=2, color=ZIRAAT_KIRMIZI))
    elementler.append(Spacer(1, 0.4*cm))

    # Veri tablosu
    if satirlar:
        tablo_verisi = [kolonlar] + satirlar

        col_count = len(kolonlar)
        col_width = doc.width / col_count

        tablo = Table(tablo_verisi, colWidths=[col_width] * col_count, repeatRows=1)
        tablo.setStyle(TableStyle([
            # Başlık satırı
            ('BACKGROUND', (0,0), (-1,0), ZIRAAT_KIRMIZI),
            ('TEXTCOLOR', (0,0), (-1,0), colors.white),
            ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
            ('FONTSIZE', (0,0), (-1,0), 9),
            ('ALIGN', (0,0), (-1,0), 'CENTER'),
            ('TOPPADDING', (0,0), (-1,0), 10),
            ('BOTTOMPADDING', (0,0), (-1,0), 10),

            # Veri satırları
            ('FONTNAME', (0,1), (-1,-1), 'Helvetica'),
            ('FONTSIZE', (0,1), (-1,-1), 8),
            ('ALIGN', (0,1), (-1,-1), 'LEFT'),
            ('TOPPADDING', (0,1), (-1,-1), 7),
            ('BOTTOMPADDING', (0,1), (-1,-1), 7),
            ('LEFTPADDING', (0,0), (-1,-1), 8),
            ('RIGHTPADDING', (0,0), (-1,-1), 8),

            # Zebra renklendirme
            ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, ACIK_GRI]),

            # Kenarlıklar
            ('GRID', (0,0), (-1,-1), 0.5, ORTA_GRI),
            ('LINEBELOW', (0,0), (-1,0), 2, ZIRAAT_KIRMIZI),
        ]))
        elementler.append(tablo)
    else:
        elementler.append(Paragraph("Bu rapor için veri bulunamadı.", bilgi_stili))

    elementler.append(Spacer(1, 0.8*cm))
    elementler.append(HRFlowable(width="100%", thickness=0.5, color=ORTA_GRI))
    elementler.append(Spacer(1, 0.2*cm))

    # Alt bilgi
    altbilgi_stili = ParagraphStyle(
        'altbilgi', fontSize=8, textColor=colors.HexColor('#999999'),
        alignment=TA_CENTER, fontName='Helvetica'
    )
    elementler.append(Paragraph(
        "Bu rapor Ziraat Teknoloji Rapor Scheduler sistemi tarafından otomatik oluşturulmuştur. "
        "Gizlilik derecesi: Dahili Kullanım",
        altbilgi_stili
    ))

    doc.build(elementler)
    print(f"✅ PDF oluşturuldu: {dosya_yolu}")
    return dosya_yolu