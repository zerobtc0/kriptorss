import os
import sys
import json
import requests
import slots

# ---------- ENV ----------
TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

# ---------- Ayarlar ----------
CONTACT_USERNAME = "atilla_iletsim"          # İletişim hesabı (başında @ olmadan)
BUTTON_TEXT = "📩 HEMEN İLETİŞİME GEÇ"       # Gönderinin altındaki buton yazısı
PROMO_EVERY_NEWS = 2                         # Kaç haberde bir tanıtım paylaşılsın
IMAGE_FILES = ["promo.png", "promo.jpg", "promo.jpeg"]  # Repo ana dizinindeki tanıtım görseli

LINE = "━━━━━━━━━━━━━━━━━━"

# Görselin altına yazılacak metin (HTML formatı)
CAPTION = f"""{LINE}
🚀 <b>KRİPTO'DA DOĞRU ADIMLARIN ZAMANI!</b>

📊 Özel yatırım danışmanlığı
🐋 Doğru coin seçimleri ve piyasa analizleri
🎯 Bilinçli alım-satım stratejileri

📩 Özel ekibimize katılmak için 👇

👉 <b>@{CONTACT_USERNAME}</b> 👈
{LINE}"""


def find_image():
    for name in IMAGE_FILES:
        if os.path.exists(name):
            return name
    return None


def main():
    print("[*] Tanıtım paylaşımı başladı.")

    # Elle çalıştırmada kontrol yok; otomatik çalışmada PROMO_EVERY_NEWS haberden sonra paylaş
    if not slots.is_manual():
        count = slots.news_count()
        if count < PROMO_EVERY_NEWS:
            print(f"[*] Son tanıtımdan beri {count} haber paylaşıldı, tanıtım için {PROMO_EVERY_NEWS} gerekiyor, çıkılıyor.")
            return
        print(f"[*] {count} haber paylaşıldı, tanıtım zamanı.")

    image_path = find_image()
    if not image_path:
        print("[!] Tanıtım görseli bulunamadı. Repo ana dizinine promo.png yükleyin.")
        sys.exit(1)

    reply_markup = {
        "inline_keyboard": [
            [{"text": BUTTON_TEXT, "url": f"https://t.me/{CONTACT_USERNAME}"}]
        ]
    }

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "caption": CAPTION[:1024],
        "parse_mode": "HTML",
        "reply_markup": json.dumps(reply_markup),
    }

    try:
        with open(image_path, "rb") as photo:
            r = requests.post(url, data=payload, files={"photo": photo}, timeout=60)
    except Exception as e:
        print(f"[!] Telegram request hatası: {e}")
        sys.exit(1)

    if r.status_code == 200:
        print("[✓] Tanıtım paylaşımı gönderildi.")
        slots.reset_news_count()
    else:
        print(f"[!] Telegram hatası: {r.status_code} - {r.text}")
        sys.exit(1)


if __name__ == "__main__":
    main()
