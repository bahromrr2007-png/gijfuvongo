from datetime import timedelta
from sqlalchemy import select
from .db import Order, now

TZ_OFFSET = timedelta(hours=5)  # Asia/Tashkent (UTC+5, yozgi vaqt yo'q)

# eski holat -> {yangi holat: ruxsat etilgan aktorlar}
TRANSITIONS = {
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


async def period_orders(s, days: int, partner_id: int | None = None):
    q = select(Order).where(Order.created_at >= day_start(days - 1)[0]).order_by(Order.id)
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
