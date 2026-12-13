import os
import time
import json
import calendar
import slots
import feedparser
import requests
from groq import Groq
import re 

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
MAX_NEWS_PER_RUN = 1  # Her çalıştırmada 1 haber (09:00, 12:00, 15:00, 21:00)
NEWS_HOURS = [9, 12, 15, 21]   # Paylaşım saatleri (Türkiye saati)
MAX_CANDIDATES = 30      # Önem analizine gönderilecek en fazla aday haber
FRESH_HOURS = 24         # Sadece son 24 saatin haberleri aday olur (yoksa hepsi)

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
                raw_summary = entry.get("summary", "") or entry.get("description", "")
                clean_summary = re.sub(r'<[^>]+>', '', raw_summary).strip()
                
                final_content = clean_summary if len(clean_summary) > 20 else entry.get("title", "")
                
                news_list.append({
                    "title": entry.get("title", ""),
                    "link": entry.get("link", ""),
                    "summary": final_content,
                    "image": extract_image(entry),
                    "published": entry_timestamp(entry),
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
    """Groq ile haberleri Türkçe, 2-4 satır arası ve tamamı alıntı formatında özetler."""
    
    # Yapay zekaya TÜM metni blockquote içine almasını söylüyoruz
    prompt = f"""Sen profesyonel bir kripto para analistisin. Aşağıdaki İngilizce kripto para haberini TÜRKÇE olarak yeniden yaz.

ÖNEMLİ KURALLAR:
1. Sadece ve sadece aşağıdaki FORMAT'ta istenen metni döndür. "HABER BAŞLIĞI:" veya "HABER İÇERİĞİ:" gibi hiçbir etiket, giriş veya açıklama YAZMA.
2. Haberin Türkçe, çarpıcı ve kısa bir başlığını yaz.
3. Başlığın altına boşluk bırakıp, haberin en can alıcı kısımlarını içeren 2-4 satırlık özetini yaz.
4. Metnin uygun yerlerine zenginleştirecek BOL VE RENKLİ EMOJİLER (🚀, 📊, ⚡, 💎, 📈, 🔥, 💣 vb.) ekle.
5. ÇOK ÖNEMLİ: Yazdığın BAŞLIK ve ÖZET metninin TAMAMINI en dıştan <blockquote> ve </blockquote> HTML etiketleri arasına al. Etiketlerin dışında hiçbir harf kalmasın.
6. Reklam, sponsorluk içeren cümleleri temizle.

ÖRNEK ÇIKTI FORMATI (Aynen böyle görünmeli):
<blockquote>Anthropic Büyük IPO Başvurusu 📈🚀

Anthropic, güvenli yapay zeka çözümleriyle dev bir halka arz için başvurdu 💎. Yatırımcı ilgisi artıyor, sektörde rekabet kızışıyor ⚡.</blockquote>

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
            
            # Güvenlik önlemi: Yapay zeka en alta yine HABER BAŞLIĞI: yazarsa kesip at.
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


def entry_timestamp(entry):
    """Haberin yayın zamanını (epoch saniye) döndürür, bilinmiyorsa 0."""
    for key in ("published_parsed", "updated_parsed"):
        t = entry.get(key)
        if t:
            try:
                return calendar.timegm(t)
            except Exception:
                pass
    return 0

def select_candidates(news_list, sent):
    """Daha önce gönderilmemiş, güncel ve tekrarsız aday haberleri seçer."""
    seen = set()
    unsent = []
    for news in news_list:
        link = news.get("link", "")
        if not link or link in sent or link in seen:
            continue
        seen.add(link)
        unsent.append(news)

    limit = time.time() - FRESH_HOURS * 3600
    fresh = [n for n in unsent if n.get("published", 0) == 0 or n["published"] >= limit]
    candidates = fresh if fresh else unsent

    # En yeni haberler önce gelsin, sonra aday sayısını sınırla
    candidates.sort(key=lambda n: n.get("published", 0), reverse=True)
    return candidates[:MAX_CANDIDATES]

def rank_by_importance(candidates):
    """Groq ile aday haberleri önem sırasına dizer. Hata olursa mevcut sırayı korur."""
    if len(candidates) <= 1:
        return candidates

    lines = []
    for i, news in enumerate(candidates, start=1):
        lines.append(f"{i}. {news['title']} | {news['summary'][:120]}")
    news_block = "\n".join(lines)

    prompt = f"""Sen deneyimli bir kripto para haber editörüsün. Aşağıda numaralı bir haber listesi var.
Bu haberleri kripto piyasası ve yatırımcılar açısından ÖNEM derecesine göre değerlendir.

ÖNEM KRİTERLERİ (yüksekten düşüğe):
- Piyasayı doğrudan etkileyen gelişmeler: Bitcoin/Ethereum'da sert fiyat hareketleri, ETF kararları, büyük likidasyonlar
- Regülasyon ve devlet kararları: SEC, FED, faiz kararları, yasalar, yasaklar, davalar
- Büyük kurumların hamleleri: dev şirket/fon alımları, borsalarla ilgili kritik gelişmeler
- Güvenlik olayları: büyük hack'ler, iflaslar, dolandırıcılıklar
- Büyük projelerde önemli teknik gelişmeler ve güncellemeler

DÜŞÜK ÖNEMLİ: reklam/sponsorlu içerik, fiyat tahmini yazıları, küçük altcoin/memecoin haberleri, röportaj ve köşe yazıları, rehber içerikler.

GÖREV: En önemli 5 haberin numarasını, EN ÖNEMLİDEN başlayarak virgülle ayırıp yaz.
SADECE numaraları yaz, başka hiçbir şey yazma. Örnek çıktı: 7, 2, 15, 4, 9

HABERLER:
{news_block}
"""
    for attempt in range(3):
        try:
            chat_completion = groq_client.chat.completions.create(
                messages=[{"role": "user", "content": prompt}],
                model="openai/gpt-oss-120b",
                temperature=0.2,
            )
            answer = chat_completion.choices[0].message.content or ""
            order = []
            for num in re.findall(r"\d+", answer):
                idx = int(num) - 1
                if 0 <= idx < len(candidates) and idx not in order:
                    order.append(idx)

            if not order:
                print("[!] Önem analizi boş döndü, mevcut sıra kullanılacak.")
                return candidates

            ranked = [candidates[i] for i in order]
            rest = [n for i, n in enumerate(candidates) if i not in order]
            print(f"[*] Önem analizi tamam. En önemli haber: {ranked[0]['title'][:70]}")
            return ranked + rest
        except Exception as e:
            error_str = str(e)
            if "429" in error_str or "rate limit" in error_str.lower():
                wait = 5 * (attempt + 1)
                print(f"[!] Groq yoğun (önem analizi, deneme {attempt+1}/3), {wait}s bekleniyor...")
                time.sleep(wait)
                continue
            print(f"[!] Önem analizi hatası: {e}")
            return candidates

    return candidates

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

    # Elle çalıştırmada saat kontrolü yok; otomatik çalışmada sadece saati gelmişse paylaş
    slot = None
    if not slots.is_manual():
        slot = slots.due_slot("news", NEWS_HOURS)
        if not slot:
            print("[*] Şu an haber paylaşım saati değil, çıkılıyor.")
            return
        print(f"[*] Haber paylaşım zamanı: {slot}")

    sent = load_sent()
    print(f"[*] Daha önce gönderilen haber sayısı: {len(sent)}")

    news_list = fetch_news()
    print(f"[*] Toplam çekilen haber: {len(news_list)}")

    candidates = select_candidates(news_list, sent)
    print(f"[*] Gönderilmemiş aday haber: {len(candidates)}")

    # Aday haberleri önem sırasına diz, en önemlisinden başla
    ranked = rank_by_importance(candidates)

    new_count = 0
    for news in ranked:
        if new_count >= MAX_NEWS_PER_RUN:
            break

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
    if slot and new_count > 0:
        slots.mark_done("news", slot)
    if new_count > 0:
        slots.add_news_count(new_count)   # Tanıtım sayacı (2 haberde bir tanıtım)
    print(f"[✓] Bu çalıştırmada {new_count} yeni haber gönderildi.")
    print("[*] Bitti.")


if __name__ == "__main__":
    main()
