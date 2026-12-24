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

LINE = "━━━━━━━━━━━━━━━━━━"

# Paylaşılacak tanıtım yazısı (HTML formatı, görselsiz)
PROMO_TEXT = f"""{LINE}
💼 <b>KRİPTO YOLCULUĞUNDA YALNIZ DEĞİLSİN</b>

Piyasayı takip etmeye vaktin yok mu, nereden başlayacağını bilmiyor musun? Ekibimiz bu süreçte yanında.

✅ Kişiye özel yatırım danışmanlığı
📊 Günlük piyasa ve coin analizleri
🐋 Balina hareketleri ve önemli gelişmelerin takibi
🎯 Risk yönetimi ve bilinçli alım-satım stratejileri
🎓 Yeni başlayanlar için birebir rehberlik

📩 Bilgi almak ve ekibimize katılmak için yaz:
👉 <b>@{CONTACT_USERNAME}</b> 👈
{LINE}"""


def main():
    print("[*] Tanıtım paylaşımı başladı.")

    # Elle çalıştırmada kontrol yok; otomatik çalışmada PROMO_EVERY_NEWS haberden sonra paylaş
    if not slots.is_manual():
        count = slots.news_count()
        if count < PROMO_EVERY_NEWS:
            print(f"[*] Son tanıtımdan beri {count} haber paylaşıldı, tanıtım için {PROMO_EVERY_NEWS} gerekiyor, çıkılıyor.")
            return
        print(f"[*] {count} haber paylaşıldı, tanıtım zamanı.")

    reply_markup = {
        "inline_keyboard": [
            [{"text": BUTTON_TEXT, "url": f"https://t.me/{CONTACT_USERNAME}"}]
        ]
    }

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": PROMO_TEXT[:4096],
        "parse_mode": "HTML",
        "disable_web_page_preview": "true",
        "reply_markup": json.dumps(reply_markup),
    }

    try:
        r = requests.post(url, data=payload, timeout=30)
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
