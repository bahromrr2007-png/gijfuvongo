from datetime import timedelta
from sqlalchemy import select
from .db import Order, now

TZ_OFFSET = timedelta(hours=5)  # Asia/Tashkent (UTC+5, yozgi vaqt yo'q)

def uz_now():
    """Hozirgi O'zbekiston vaqti (naive)."""
    return now() + TZ_OFFSET


def hours_ok(open_t: str, close_t: str, at=None) -> bool:
    """Ish vaqti ichidami? HH:MM, O'zbekiston vaqti. Yarim tundan o'tadigan jadval (22:00-02:00) va 24 soat (ochilish == yopilish) qo'llab-quvvatlanadi."""
    t = (at or uz_now()).strftime("%H:%M")
    open_t, close_t = open_t or "09:00", close_t or "23:00"
    if open_t == close_t:
        return True
    if open_t < close_t:
        return open_t <= t < close_t
    return t >= open_t or t < close_t


def partner_open(p) -> bool:
    """Hamkor hozir buyurtma qabul qiladimi: qo'lda yoqilgan VA ish vaqti ichida."""
    return bool(p.is_open) and hours_ok(p.open_time, p.close_time)


# eski holat -> {yangi holat: ruxsat etilgan aktorlar}
TRANSITIONS = {
    # karta bilan onlayn to'lov: to'lov tasdiqlanmaguncha buyurtma hamkorga ko'rinmaydi
    "AWAITING_PAYMENT": {"NEW": {"system"}, "PAYMENT_EXPIRED": {"system", "customer"}},
    "NEW": {"ACCEPTED": {"partner", "admin"}, "REJECTED": {"partner", "admin"}, "CANCELLED": {"customer", "admin"}},
    "ACCEPTED": {"PREPARING": {"partner", "admin"}, "CANCELLED": {"admin"}},
    "PREPARING": {"READY_FOR_PICKUP": {"partner", "admin"}, "CANCELLED": {"admin"}},
    "READY_FOR_PICKUP": {"COURIER_ASSIGNED": {"admin"}, "CANCELLED": {"admin"}},
    "COURIER_ASSIGNED": {"PICKED_UP": {"admin", "courier"}, "CANCELLED": {"admin"}},
    "PICKED_UP": {"DELIVERED": {"admin", "courier"}, "DELIVERY_FAILED": {"admin"}},
    "DELIVERED": {"REFUNDED": {"admin"}},
    "DELIVERY_FAILED": {"REFUNDED": {"admin"}},
}


def money(n: int) -> str:
    return f"{int(n):,}".replace(",", " ") + " so'm"


def day_start(offset: int = 0):
    """Toshkent bo'yicha `offset` kun oldingi yarim tun (UTC naive) va mahalliy sana."""
    t = (now() + TZ_OFFSET).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=offset)
    return t - TZ_OFFSET, t.date()


def summarize(orders):
    done = [o for o in orders if o.status == "DELIVERED"]
    return {
        "orders": len(orders),
        "delivered": len(done),
        "cancelled": sum(o.status in ("CANCELLED", "REJECTED", "DELIVERY_FAILED") for o in orders),
        "revenue": sum(o.subtotal for o in done),
        "delivery_income": sum(o.delivery_fee for o in done),
        "commission": round(sum(o.subtotal * o.partner.commission / 100 for o in done)),
    }


UNPAID_STATES = ("AWAITING_PAYMENT", "PAYMENT_EXPIRED")  # to'lanmagan onlayn buyurtmalar hisobotga kirmaydi


async def period_orders(s, days: int, partner_id: int | None = None):
    q = select(Order).where(Order.created_at >= day_start(days - 1)[0], Order.status.not_in(UNPAID_STATES)).order_by(Order.id)
    if partner_id:
        q = q.where(Order.partner_id == partner_id)
    return (await s.scalars(q)).all()


def series(orders, days: int):
    out = []
    for i in range(days - 1, -1, -1):
        d = day_start(i)[1]
        day = [o for o in orders if (o.created_at + TZ_OFFSET).date() == d]
        out.append({"date": d.isoformat(), "orders": len(day),
                    "revenue": sum(o.subtotal for o in day if o.status == "DELIVERED")})
    return out


def distance_km(lat1, lon1, lat2, lon2) -> float:
    """Ikki nuqta orasidagi to'g'ri chiziq masofasi (km)."""
    import math
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(a))


def calc_fee(zone, partner, lat, lon):
    """Yetkazish narxi = boshlang'ich narx + (km x har bir km narxi). Koordinata yo'q bo'lsa faqat boshlang'ich narx.
    Qaytaradi: (fee, km yoki None). Narx 500 so'mgacha yaxlitlanadi."""
    fee = zone.fee
    km = None
    if zone.per_km and None not in (lat, lon, getattr(partner, "lat", None), getattr(partner, "lon", None)):
        km = round(distance_km(partner.lat, partner.lon, lat, lon), 1)
        fee += int(-(-zone.per_km * km // 500) * 500)
    return fee, km
