import os
import time
import json
import feedparser
import requests
from groq import Groq
import re # HTML etiketlerini temizlemek için

# ---------- ENV ----------
TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
GROQ_API_KEY = os.environ["GROQ_API_KEY"]

# ---------- RSS Kaynakları ----------
RSS_FEEDS = [
    "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "https://www.theblockcrypto.com/rss.xml",
    "https://cointelegraph.com/rss",
    "https://decrypt.co/feed",
    "https://bitcoinmagazine.com/feed",
]

# ---------- Sabitler ----------
SENT_FILE = "sent_news.json"
MAX_NEWS_PER_RUN = 3

groq_client = Groq(api_key=GROQ_API_KEY)


def load_sent():
    if os.path.exists(SENT_FILE):
        try:
            with open(SENT_FILE, "r", encoding="utf-8") as f:
                return set(json.load(f))
        except Exception:
            return set()
    return set()


def save_sent(sent_set):
    with open(SENT_FILE, "w", encoding="utf-8") as f:
        json.dump(list(sent_set), f, ensure_ascii=False, indent=2)


def fetch_news():
    news_list = []
    for feed_url in RSS_FEEDS:
        try:
            feed = feedparser.parse(feed_url)
            for entry in feed.entries[:10]:
                # HTML etiketlerini temizle
                raw_summary = entry.get("summary", "") or entry.get("description", "")
                clean_summary = re.sub(r'<[^>]+>', '', raw_summary).strip()
                
                # EĞER İÇERİK BOŞSA VEYA ÇOK KISAYSA, BAŞLIĞI İÇERİK OLARAK KULLAN
                final_content = clean_summary if len(clean_summary) > 20 else entry.get("title", "")
                
                news_list.append({
                    "title": entry.get("title", ""),
                    "link": entry.get("link", ""),
                    "summary": final_content, # Artık boş gelmiyor
                    "image": extract_image(entry),
                })
        except Exception as e:
            print(f"[!] Feed hatası ({feed_url}): {e}")
    return news_list


def extract_image(entry):
    if hasattr(entry, "media_content") and entry.media_content:
        return entry.media_content[0].get("url", "")
    if hasattr(entry, "media_thumbnail") and entry.media_thumbnail:
        return entry.media_thumbnail[0].get("url", "")
    if hasattr(entry, "enclosures") and entry.enclosures:
        for enc in entry.enclosures:
            if enc.get("type", "").startswith("image"):
                return enc.get("href", "")
    if hasattr(entry, "links"):
        for link in entry.links:
            if link.get("type", "").startswith("image"):
                return link.get("href", "")
    return ""


def rewrite_with_groq(title, summary):
    """Groq ile haberleri Türkçe, tam 2-4 satır arası özetler."""
    
    # (BURADAKİ KATI FİLTRE KALDIRILDI, ARTIK BAŞLIKLA BİLE ÇALIŞACAK)

    prompt = f"""Sen profesyonel bir kripto para analistisin. Aşağıdaki İngilizce kripto para haberini TÜRKÇE olarak yeniden yaz.

ÖNEMLİ KURALLAR:
1. Sadece ve sadece aşağıdaki FORMAT'ta istenen metni döndür. "HABER BAŞLIĞI:" veya "HABER İÇERİĞİ:" gibi hiçbir etiket, giriş veya açıklama YAZMA.
2. Metin TAM OLARAK 2 ile 4 satır arasında olmalıdır. Kesinlikle daha uzun yazma.
3. Sadece haberin en can alıcı ve önemli kısımlarını al, gereksiz detayları çıkar.
4. Metnin uygun yerlerine zenginleştirecek BOL VE RENKLİ EMOJİLER (🚀, 📊, ⚡, 💎, 📈, 🔥, 💣 vb.) ekle.
5. Reklam, sponsorluk içeren cümleleri temizle.

ÖRNEK ÇIKTI FORMATI (Aynen böyle görünmeli):
-----------------------------------------
 Gökhan Analiz Günün Haberi 📊🔥
-----------------------------------------

Bitcoin, 65.000 dolar seviyesini test ettikten sonra güçlü bir destek buldu 🚀. On-chain verilerine göre uzun vadeli cüzdanlarda birikim devam ediyor 💎. Piyasa yapıcıların açık pozisyonları dengelenirken, kısa vadeli volatilite beklentisi sürüyor 📊.

-----------------------------------------

Haber Başlığı: {title}
Haber İçeriği: {summary}
"""
    for attempt in range(3):
        try:
            chat_completion = groq_client.chat.completions.create(
                messages=[
                    {
                        "role": "user",
                        "content": prompt,
                    }
                ],
                model="openai/gpt-oss-120b",
                temperature=0.5,
            )
            response_text = chat_completion.choices[0].message.content.strip()
            
            # Ekstra güvenlik: Eğer yapay zeka yine de etiket eklerse kod ile temizle
            if "HABER BAŞLIĞI:" in response_text:
                response_text = response_text.split("HABER BAŞLIĞI:")[0].strip()
                
            return response_text
        except Exception as e:
            error_str = str(e)
            if "429" in error_str or "rate limit" in error_str.lower():
                wait = 5 * (attempt + 1)
                print(f"[!] Groq yoğun (deneme {attempt+1}/3), {wait}s bekleyip tekrar deniyorum...")
                time.sleep(wait)
                continue
            else:
                print(f"[!] Groq hatası: {e}")
                return None

    return None


def send_to_telegram(text, image_url=""):
    base = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"

    if image_url:
        url = f"{base}/sendPhoto"
        payload = {
            "chat_id": TELEGRAM_CHAT_ID,
            "photo": image_url,
            "caption": text[:1024],
            "parse_mode": "HTML",
        }
    else:
        url = f"{base}/sendMessage"
        payload = {
            "chat_id": TELEGRAM_CHAT_ID,
            "text": text[:4096],
            "parse_mode": "HTML",
        }

    try:
        r = requests.post(url, data=payload, timeout=20)
        if r.status_code == 200:
            print("[✓] Telegram'a gönderildi.")
            return True
        else:
            print(f"[!] Telegram hatası: {r.status_code} - {r.text}")
            if image_url:
                return send_to_telegram(text, image_url="")
            return False
    except Exception as e:
        print(f"[!] Telegram request hatası: {e}")
        return False


def main():
    print("[*] Kripto haber botu başladı.")

    sent = load_sent()
    print(f"[*] Daha önce gönderilen haber sayısı: {len(sent)}")

    news_list = fetch_news()
    print(f"[*] Toplam çekilen haber: {len(news_list)}")

    new_count = 0
    for news in news_list:
        if new_count >= MAX_NEWS_PER_RUN:
            break

        if news["link"] in sent:
            continue

        print(f"[*] İşleniyor: {news['title'][:60]}...")

        rewritten = rewrite_with_groq(news["title"], news["summary"])
        
        if not rewritten:
            print("[-] Groq hata verdi veya boş döndü, atlanıyor.")
            continue

        ok = send_to_telegram(rewritten, news.get("image", ""))
        if ok:
            sent.add(news["link"])
            new_count += 1

    save_sent(sent)
    print(f"[✓] Bu çalıştırmada {new_count} yeni haber gönderildi.")
    print("[*] Bitti.")


if __name__ == "__main__":
    main()
