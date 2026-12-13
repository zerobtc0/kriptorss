"""Paylaşım saatlerini (slot) takip eden yardımcı modül.

GitHub zamanlayıcısı işleri geç başlatabildiği veya atlayabildiği için bot sık sık
tetiklenir; her çalıştığında "saati gelmiş ve henüz paylaşılmamış bir paylaşım var mı?"
diye buraya sorar. Varsa 1 paylaşım yapılır, yoksa hiçbir şey yapılmaz.
"""
import os
import json
from datetime import datetime, timedelta, timezone

TR = timezone(timedelta(hours=3))   # Türkiye saati (UTC+3)
STATE_FILE = "slot_state.json"
GRACE_HOURS = 6                     # Bir paylaşım saatinden sonra en fazla bu kadar geç gönderilebilir


def _load():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def is_manual():
    """Actions'tan elle (Run workflow) başlatıldıysa True döner; saat kontrolü atlanır."""
    return os.environ.get("FORCE_RUN", "").lower() in ("1", "true", "yes")


def due_slot(name, hours):
    """Saati gelmiş ve henüz paylaşılmamış en eski paylaşım saatini döndürür, yoksa None."""
    now = datetime.now(TR)
    done = set(_load().get(name, []))
    for day_offset in (1, 0):
        day = (now - timedelta(days=day_offset)).date()
        for hour in sorted(hours):
            slot_time = datetime(day.year, day.month, day.day, hour, 0, tzinfo=TR)
            if slot_time <= now < slot_time + timedelta(hours=GRACE_HOURS):
                key = slot_time.strftime("%Y-%m-%d %H:00")
                if key not in done:
                    return key
    return None


def mark_done(name, key):
    """Bir paylaşım saatini 'paylaşıldı' olarak kaydeder."""
    state = _load()
    items = state.get(name, [])
    if key not in items:
        items.append(key)
    state[name] = items[-20:]
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

def news_count():
    """Son tanıtımdan bu yana gönderilen haber sayısı."""
    try:
        return int(_load().get("news_since_promo", 0))
    except Exception:
        return 0


def add_news_count(n=1):
    """Gönderilen haber sayısını sayaca ekler."""
    state = _load()
    try:
        current = int(state.get("news_since_promo", 0))
    except Exception:
        current = 0
    state["news_since_promo"] = current + n
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def reset_news_count():
    """Tanıtım gönderilince sayacı sıfırlar."""
    state = _load()
    state["news_since_promo"] = 0
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
