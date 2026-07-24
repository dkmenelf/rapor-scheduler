import smtplib
import os
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from dotenv import load_dotenv

load_dotenv()

def mail_gonder(alici: str, konu: str, dosya_yolu: str, cc: str = None):
    gonderen = os.getenv("MAIL_FROM")
    sifre = os.getenv("MAIL_PASSWORD")
    server = os.getenv("MAIL_SERVER")
    port = int(os.getenv("MAIL_PORT"))

    msg = MIMEMultipart()
    msg["From"] = gonderen
    msg["To"] = alici
    msg["Subject"] = konu
    if cc:
        msg["Cc"] = cc

    msg.attach(MIMEText("Raporunuz ekte yer almaktadır.", "plain"))

    with open(dosya_yolu, "rb") as f:
        ek = MIMEBase("application", "octet-stream")
        ek.set_payload(f.read())
        encoders.encode_base64(ek)
        dosya_adi = os.path.basename(dosya_yolu)
        ek.add_header("Content-Disposition", f"attachment; filename={dosya_adi}")
        msg.attach(ek)

    alicilar = [alici]
    if cc:
        alicilar.append(cc)

    with smtplib.SMTP(server, port) as s:
        s.starttls()
        s.login(gonderen, sifre)
        s.sendmail(gonderen, alicilar, msg.as_string())
        print(f"✅ Mail gönderildi: {alici}")