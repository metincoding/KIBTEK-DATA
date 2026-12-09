"""
Streamlit Community Cloud uygulamasını uyku moduna girmemesi için ziyaret eder.
Uygulama uyuyorsa "Yes, get this app back up!" butonuna basıp uyandırır.

Düz bir HTTP isteği (curl) trafik sayılmaz; bu yüzden gerçek bir (headless) tarayıcı
açıp sayfanın Streamlit websocket bağlantısını kurmasını bekliyoruz.
"""
import os
import sys
import time

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

URL = os.environ.get("STREAMLIT_APP_URL", "").strip()
WAKE_XPATH = "//button[contains(., 'get this app back up')]"


def main():
    if not URL:
        print("HATA: STREAMLIT_APP_URL secret'ı tanımlı değil.")
        sys.exit(1)

    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--window-size=1280,900")
    driver = webdriver.Chrome(options=opts)

    try:
        print(f"Açılıyor: {URL}")
        driver.get(URL)
        time.sleep(8)

        buttons = driver.find_elements(By.XPATH, WAKE_XPATH)
        if buttons:
            print("😴 Uygulama uyuyordu, uyandırılıyor...")
            buttons[0].click()
            # Uygulamanın yeniden ayağa kalkması 1-2 dakika sürebilir
            try:
                WebDriverWait(driver, 180).until(
                    EC.invisibility_of_element_located((By.XPATH, WAKE_XPATH))
                )
            except Exception:
                pass
            time.sleep(60)
            print("✅ Uyandırma isteği gönderildi.")
        else:
            print("✅ Uygulama zaten uyanık.")

        # Oturumun gerçekten açılıp trafik olarak sayılması için biraz bekle
        time.sleep(20)
        print(f"Sayfa başlığı: {driver.title}")
    finally:
        driver.quit()


if __name__ == "__main__":
    main()
