"""Sifarişlər: yoxlama və aylıq hesabat (saf funksiyalar)."""
from datetime import date

STATUSES = ("yeni", "hazirlanir", "hazir", "paylasilib")


def clean(body, old=None, today=None):
    """Gələn sahələri yoxlayır; səhv olduqda ValueError."""
    o = {"title": "", "client": None, "price": 0, "deadline": "", "publish": "", "status": "yeni",
         "paid": False, "paid_at": "", **(old or {})}
    o.update({k: body[k] for k in ("title", "client", "price", "deadline", "publish", "status", "paid") if k in body})
    o["title"] = str(o["title"]).strip()[:120]
    if not o["title"]:
        raise ValueError("Ad lazımdır")
    o["price"] = round(float(o["price"] or 0), 2)
    if not 0 <= o["price"] < 1e9:
        raise ValueError("Yanlış qiymət")
    for key in ("deadline", "publish"):
        if o[key]:
            date.fromisoformat(o[key])
    if o["status"] not in STATUSES:
        raise ValueError("Yanlış status")
    o["paid"] = bool(o["paid"])
    o["paid_at"] = (o["paid_at"] or (today or date.today()).isoformat()) if o["paid"] else ""
    return o


def report(orders, today=None):
    month = (today or date.today()).isoformat()[:7]
    return {"income": round(sum(o["price"] for o in orders if o["paid_at"].startswith(month)), 2),
            "unpaid": round(sum(o["price"] for o in orders if not o["paid"]), 2),
            "pending": sum(o["status"] in ("yeni", "hazirlanir") for o in orders),
            "ready": sum(o["status"] == "hazir" for o in orders)}
