from database import AnomaliKural, SessionLocal, engine
from mailer import mail_gonder
from sqlalchemy import text
from datetime import datetime, timedelta
import os

OPERATORLER = {
    "gt":  lambda a, b: a > b,
    "lt":  lambda a, b: a < b,
    "gte": lambda a, b: a >= b,
    "lte": lambda a, b: a <= b,
    "eq":  lambda a, b: a == b,
}

OPERATOR_ETIKET = {
    "gt": "büyüktür",
    "lt": "küçüktür",
    "gte": "büyük eşittir",
    "lte": "küçük eşittir",
    "eq": "eşittir",
}

def anomali_kontrol_et(kural_id: int):
    db = SessionLocal()
    try:
        kural = db.query(AnomaliKural).filter(AnomaliKural.id == kural_id).first()
        if not kural or not kural.aktif:
            return

        with engine.connect() as conn:
            result = conn.execute(text(kural.sql_sorgu))
            row = result.fetchone()
            if row is None:
                return
            deger = float(row[0])

        esik = float(kural.esik_deger)
        kontrol = OPERATORLER.get(kural.operator)

        if kontrol and kontrol(deger, esik):
            # Alarm gönder
            alarm_maili_gonder(kural, deger, esik)
            kural.son_alarm = datetime.utcnow()
            db.commit()
            print(f"🚨 Anomali tespit edildi: {kural.ad} | Değer: {deger}")
        else:
            print(f"✅ Normal: {kural.ad} | Değer: {deger}")

    except Exception as e:
        print(f"❌ Anomali kontrol hatası ({kural_id}): {e}")
    finally:
        db.close()

def alarm_maili_gonder(kural, deger: float, esik: float):
    tarih = datetime.now().strftime("%d.%m.%Y %H:%M")
    operator_etiket = OPERATOR_ETIKET.get(kural.operator, kural.operator)

    html = f"""
    <!DOCTYPE html>
    <html>
    <body style="margin:0;padding:0;background:#f5f5f5;font-family:'Segoe UI',sans-serif">
      <table width="100%" cellpadding="0" cellspacing="0" style="padding:32px 0">
        <tr><td align="center">
          <table width="600" cellpadding="0" cellspacing="0" 
                 style="background:white;border-radius:12px;overflow:hidden;box-shadow:0 2px 12px rgba(0,0,0,0.1)">
            <tr>
              <td style="background:linear-gradient(135deg,#C0001A,#8B0000);padding:28px 40px;text-align:center">
                <div style="font-size:32px">🚨</div>
                <div style="color:white;font-size:20px;font-weight:700">ANOMALİ ALARMI</div>
                <div style="color:rgba(255,255,255,0.8);font-size:12px;margin-top:4px">Ziraat Teknoloji — Otomatik İzleme Sistemi</div>
              </td>
            </tr>
            <tr>
              <td style="padding:32px 40px">
                <div style="font-size:18px;font-weight:700;color:#C0001A;margin-bottom:16px">
                  ⚠️ {kural.ad}
                </div>
                <table width="100%" style="background:#fff5f5;border-left:4px solid #C0001A;border-radius:0 8px 8px 0;margin-bottom:20px">
                  <tr><td style="padding:16px 20px">
                    <table cellpadding="4">
                      <tr>
                        <td style="color:#888;font-size:13px;width:160px">📊 Tespit Edilen Değer</td>
                        <td style="color:#C0001A;font-weight:700;font-size:16px">{deger:,.2f}</td>
                      </tr>
                      <tr>
                        <td style="color:#888;font-size:13px">🎯 Eşik Değer</td>
                        <td style="color:#333;font-weight:600;font-size:14px">{operator_etiket} {esik:,.2f}</td>
                      </tr>
                      <tr>
                        <td style="color:#888;font-size:13px">🕐 Tespit Zamanı</td>
                        <td style="color:#333;font-size:13px">{tarih}</td>
                      </tr>
                    </table>
                  </td></tr>
                </table>
                <div style="color:#888;font-size:12px;text-align:center;margin-top:24px">
                  Bu alarm Ziraat Teknoloji Rapor Scheduler tarafından otomatik gönderilmiştir.
                </div>
              </td>
            </tr>
          </table>
        </td></tr>
      </table>
    </body>
    </html>
    """

    # Geçici HTML dosyası oluştur
    os.makedirs("ciktilar", exist_ok=True)
    tmp = f"ciktilar/alarm_{kural.id}.html"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(html)

    gonderen = __import__('os').getenv("MAIL_FROM")
    sifre = __import__('os').getenv("MAIL_PASSWORD")
    server = __import__('os').getenv("MAIL_SERVER")
    port = int(__import__('os').getenv("MAIL_PORT"))

    import smtplib
    from email.mime.multipart import MIMEMultipart
    from email.mime.text import MIMEText
    from dotenv import load_dotenv
    load_dotenv()

    msg = MIMEMultipart("alternative")
    msg["From"] = gonderen
    msg["To"] = kural.email
    msg["Subject"] = f"🚨 ANOMALİ ALARMI: {kural.ad}"
    msg.attach(MIMEText(html, "html"))

    with smtplib.SMTP(server, port) as s:
        s.starttls()
        s.login(gonderen, sifre)
        s.send_message(msg)