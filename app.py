import os
import sys
import time
from zoneinfo import ZoneInfo
import psycopg2
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

# --- AYARLAR ---
HESAP_NO = "00470913"
URL = "https://online.kibtek.com/?lang=tr&t=prepaid"

# ZAMANLAMA
# KIBTEK her gün 00:00 - 08:30 (Atina saati) arası bakımda.
ATHENS = ZoneInfo("Europe/Athens")
BAKIM_BITIS = (8, 30)          # Bu saatten önce siteye hiç gidilmez
DENEME_SAYISI = 3              # Bir çalışmada kaç kez denensin
DENEMELER_ARASI_SN = 90        # Denemeler arası bekleme
FORCE_RUN = os.environ.get("FORCE_RUN") == "1"   # Manuel çalıştırmada kontrolleri atla

# GÜVENLİK
DATABASE_URL = os.environ.get("DATABASE_URL")
SENDER_EMAIL = os.environ.get("SENDER_EMAIL")
SENDER_PASSWORD = os.environ.get("SENDER_PASSWORD")
RECEIVER_EMAIL = os.environ.get("RECEIVER_EMAIL")

def send_alert_email(bakiye, percent):
    if not all([SENDER_EMAIL, SENDER_PASSWORD, RECEIVER_EMAIL]):
        print("Mail ayarları eksik olduğu için uyarı gönderilemedi.")
        return

    subject = f"⚠️ KIBTEK Düşük Bakiye Uyarısı (%{percent:.1f})"
    body = (
        f"Merhaba,\n\n"
        f"KIBTEK Darire 6 sayacınızdaki bakiye kritik seviyeye (%10 veya altı) ulaştı.\n\n"
        f"Güncel Bakiye: {bakiye} TL\n"
        f"Doluluk Oranı: %{percent:.1f}\n\n"
        f"Lütfen kesinti yaşamamak için en kısa sürede yükleme yapınız.\n"
        f"Enerji Yönetim Paneli Botu"
    )
    
    msg = MIMEMultipart()
    msg['From'] = SENDER_EMAIL
    msg['To'] = RECEIVER_EMAIL
    msg['Subject'] = subject
    msg.attach(MIMEText(body, 'plain', 'utf-8'))
    
    try:
        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(SENDER_EMAIL, SENDER_PASSWORD)
        server.sendmail(SENDER_EMAIL, RECEIVER_EMAIL, msg.as_string())
        server.quit()
        print("📧 Düşük bakiye uyarı e-postası başarıyla gönderildi!")
    except Exception as e:
        print(f"E-posta gönderme hatası: {e}")

def get_balance():
    chrome_options = Options()
    chrome_options.add_argument("--headless=new") 
    chrome_options.add_argument("--window-size=1920,1080")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
    
    try:
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=chrome_options)
    except Exception as e:
        print(f"webdriver-manager ile başlatılamadı ({e}), Selenium Manager deneniyor...")
        try:
            driver = webdriver.Chrome(options=chrome_options)
        except Exception as e2:
            print(f"Driver başlatma hatası: {e2}")
            return None
    
    try:
        print("1. Siteye gidiliyor...")
        driver.get(URL)
        wait = WebDriverWait(driver, 20)

        input_selector = "#__next > div > main > div > div:nth-child(5) > form > div > div > input"
        input_box = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, input_selector)))
        input_box.clear()
        input_box.send_keys(HESAP_NO)
        time.sleep(1)

        btn_selector = "#__next > div > main > div > div:nth-child(5) > form > div > button"
        devam_btn = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, btn_selector)))
        devam_btn.click()
        
        print("4. Sonuç sayfası bekleniyor...")
        balance_selector = "#__next > div > main > div > div:nth-child(5) > form > div:nth-child(5) > div:nth-child(1) > p"
        
        balance_element = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, balance_selector)))
        full_text = balance_element.text
    
        balance_str = ''.join(filter(lambda x: x.isdigit() or x == '.', full_text))
        balance_str = balance_str.strip('.')
        
        if balance_str:
            balance = int(float(balance_str)) 
            return balance
        else:
            print("Sayısal veri ayrıştırılamadı!")
            return None

    except Exception as e:
        print(f"HATA OLUŞTU: {e}")
        return None
    finally:
        driver.quit()

def athens_now():
    return datetime.now(ATHENS)

def bugun_kayit_var_mi(conn):
    """Bugün bakım bittikten sonra (08:30 Atina) alınmış bir okuma var mı?"""
    simdi = athens_now()
    esik = simdi.replace(hour=BAKIM_BITIS[0], minute=BAKIM_BITIS[1], second=0, microsecond=0)
    c = conn.cursor()
    c.execute(
        "SELECT 1 FROM readings WHERE account_no = %s AND date_time >= %s LIMIT 1",
        (HESAP_NO, esik.strftime("%Y-%m-%d %H:%M:%S")),
    )
    var = c.fetchone() is not None
    c.close()
    return var

def get_balance_with_retry():
    for deneme in range(1, DENEME_SAYISI + 1):
        print(f"--- Deneme {deneme}/{DENEME_SAYISI} ---")
        bakiye = get_balance()
        if bakiye is not None:
            return bakiye
        if deneme < DENEME_SAYISI:
            print(f"{DENEMELER_ARASI_SN} sn sonra tekrar denenecek...")
            time.sleep(DENEMELER_ARASI_SN)
    return None

def main():
    print("Program Başlıyor...")
    simdi = athens_now()
    print(f"Atina saati: {simdi.strftime('%Y-%m-%d %H:%M:%S %Z')}")

    if not DATABASE_URL:
        print("HATA: DATABASE_URL bulunamadı!")
        sys.exit(1)

    if not FORCE_RUN:
        # 1) Bakım saatindeysek hiç deneme
        if (simdi.hour, simdi.minute) < BAKIM_BITIS:
            print("KIBTEK bakım saatinde (00:00-08:30). Çalışma atlanıyor.")
            return
        # 2) Bugünün verisi zaten alındıysa yedek çalışmaları atla
        try:
            conn = psycopg2.connect(DATABASE_URL)
            zaten_var = bugun_kayit_var_mi(conn)
            conn.close()
        except Exception as e:
            print(f"Günlük kayıt kontrolü yapılamadı, yine de devam ediliyor: {e}")
            zaten_var = False
        if zaten_var:
            print("✅ Bugünün okuması zaten alınmış. Yedek çalışma atlanıyor.")
            return

    bakiye = get_balance_with_retry()

    if bakiye is None:
        print("\n❌ İŞLEM BAŞARISIZ. (Bir sonraki planlı çalışmada tekrar denenecek)")
        sys.exit(1)

    try:
        conn = psycopg2.connect(DATABASE_URL)
        c = conn.cursor()
        # Kayıt zamanı artık Atina saatiyle tutuluyor (eskiden sunucunun UTC saatiydi)
        now = athens_now().strftime("%Y-%m-%d %H:%M:%S")

        c.execute("INSERT INTO readings (date_time, account_no, balance) VALUES (%s, %s, %s)",
                  (now, HESAP_NO, bakiye))
        conn.commit()
        c.close()
        conn.close()
        print(f"\n✅ İŞLEM BAŞARILI!\nKayıt Zamanı (Atina): {now}\nKaydedilen Tutar: {bakiye} TL")
    except Exception as e:
        print(f"Veritabanı kayıt hatası: {e}")
        sys.exit(1)

    # --- YÜZDE HESAPLAMA VE MAİL KONTROLÜ ---
    if bakiye >= 7000:
        percent = 100.0
    elif bakiye <= 500:
        percent = (bakiye / 500) * 5.0
    else:
        percent = 5 + ((bakiye - 500) / 6500) * 95

    if percent <= 10.0:
        print("Bakiye %10 veya altına düştü! Uyarı maili tetikleniyor...")
        send_alert_email(bakiye, percent)

if __name__ == "__main__":
    main()
