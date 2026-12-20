import asyncio
import html
import json
import logging
import math
import re
import time
from datetime import datetime, timedelta

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from . import bots, config as C, hamyon
from .db import (AuditLog, AuthToken, Courier, Customer, Order, OrderItem, Partner, Product, Session, Setting, StatusHistory, Upload, Zone, now)
from .security import hash_password, new_token, token_hash, validate_init_data, verify_password
from .services import UNPAID_STATES, uz_now, calc_fee, TRANSITIONS, day_start, money, partner_open, period_orders, series, summarize

router = APIRouter(prefix="/api/v1")
log = logging.getLogger("payments")
TOKENS = {"user": C.USER_BOT_TOKEN, "partner": C.PARTNER_BOT_TOKEN, "admin": C.ADMIN_BOT_TOKEN, "courier": C.COURIER_BOT_TOKEN}
PARTNER_ACTIVE = ("ACCEPTED", "PREPARING", "READY_FOR_PICKUP", "COURIER_ASSIGNED", "PICKED_UP")
TXT = {
    "ACCEPTED": "✅ Buyurtmangiz qabul qilindi", "PREPARING": "👨‍🍳 Buyurtmangiz tayyorlanmoqda",
    "READY_FOR_PICKUP": "📦 Buyurtmangiz tayyor, kuryer kutilmoqda", "COURIER_ASSIGNED": "🛵 Kuryer biriktirildi",
    "PICKED_UP": "🚚 Kuryer buyurtmani olib yo'lga chiqdi", "DELIVERED": "🎉 Buyurtma yetkazildi. Yoqimli ishtaha!",
    "REJECTED": "😔 Afsuski, hamkor buyurtmani qabul qila olmadi", "CANCELLED": "🚫 Buyurtma bekor qilindi",
    "DELIVERY_FAILED": "⚠️ Buyurtmani yetkazib bo'lmadi", "REFUNDED": "💸 To'lov qaytarildi",
    "PAYMENT_EXPIRED": "⌛ To'lov amalga oshmadi, buyurtma bekor qilindi",
}


async def get_session():
    async with Session() as s:
        yield s


class Ctx:
    def __init__(self, uid, user, partner=None, courier=None):
        self.uid, self.user, self.partner, self.courier = uid, user, partner, courier

    @property
    def name(self):
        return f"{self.user.get('first_name', '')} {self.user.get('last_name', '')}".strip()


TOKEN_DAYS = 90  # "eslab qolish": kirish shuncha kun faol bo'lmasa tugaydi, ishlatilsa uzayadi


async def token_ctx(s, kind: str, authorization: str) -> Ctx:
    """Hamkor/kuryer: Telegram ID emas, login-parol orqali olingan token bilan kirish."""
    tok = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
    if not tok:
        raise HTTPException(401, "auth_failed")
    t = await s.scalar(select(AuthToken).where(AuthToken.token_hash == token_hash(tok), AuthToken.role == kind))
    if not t or t.expires_at < now():
        raise HTTPException(401, "auth_failed")
    model = Partner if kind == "partner" else Courier
    obj = await s.get(model, t.subject_id)
    if not obj or not obj.is_active:
        raise HTTPException(401, "auth_failed")
    if now() - t.last_used > timedelta(hours=12):
        t.last_used, t.expires_at = now(), now() + timedelta(days=TOKEN_DAYS)
        await s.commit()
    if kind == "partner":
        uid = obj.owner_tg_id or -obj.id
        return Ctx(uid, {"id": uid, "first_name": obj.name}, partner=obj)
    uid = obj.tg_id or -(1_000_000 + obj.id)
    return Ctx(uid, {"id": uid, "first_name": obj.name}, courier=obj)


def client_ip(request: Request) -> str:
    """Mijoz IP'si. Proksi sarlavhalariga faqat TRUST_PROXY=1 bo'lsagina ishonamiz (aks holda soxtalashtirish mumkin)."""
    if C.TRUST_PROXY:
        ip = request.headers.get("cf-connecting-ip", "").strip()
        if not ip:
            chain = [x.strip() for x in request.headers.get("x-forwarded-for", "").split(",") if x.strip()]
            ip = chain[-1] if chain else ""  # eng o'ng yozuvni proksining o'zi qo'shgan
        if ip:
            return ip[:64]
    return request.client.host if request.client else "?"


def dev_request_ok(request: Request) -> bool:
    """DEV_MODE kirishi faqat to'g'ridan-to'g'ri lokal (loopback) so'rovlarga ruxsat; tunnel/proksi orqali kelganiga yo'q."""
    h = request.headers
    if h.get("x-forwarded-for") or h.get("cf-connecting-ip") or h.get("forwarded") or h.get("x-real-ip"):
        return False
    return (request.client.host if request.client else "") in ("127.0.0.1", "::1")


def auth(kind: str):
    async def dep(request: Request, x_init_data: str = Header(""), x_dev_user: str = Header(""), authorization: str = Header(""),
                  s: AsyncSession = Depends(get_session)):
        if kind in ("partner", "courier"):
            return await token_ctx(s, kind, authorization)
        if C.DEV_MODE and x_dev_user.isdigit() and dev_request_ok(request):
            user = {"id": int(x_dev_user), "first_name": "Dev"}
        else:
            try:
                user = validate_init_data(x_init_data, TOKENS[kind])
            except (ValueError, KeyError):
                raise HTTPException(401, "auth_failed")
        uid, partner, courier = user["id"], None, None
        if kind == "user":
            st = (await s.execute(select(Customer.is_blocked, Customer.phone_verified).where(Customer.tg_id == uid))).first()
            if st and st.is_blocked:
                raise HTTPException(403, "blocked")
            if not (st and st.phone_verified):  # botda telefon raqami tasdiqlanmaguncha ilovadan foydalanib bo'lmaydi
                raise HTTPException(403, "phone_required")
        if kind == "admin" and uid not in C.ADMIN_IDS:
            raise HTTPException(403, "not_admin")
        return Ctx(uid, user, partner, courier)
    return dep


def _like(q: str) -> str:
    """ILIKE uchun maxsus belgilarni (%, _) escape qiladi."""
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def case_delivered():
    from sqlalchemy import case
    return case((Order.status == "DELIVERED", 1), else_=0)


def case_spent():
    from sqlalchemy import case
    return case((Order.status == "DELIVERED", Order.grand_total), else_=0)


def iso(d):
    return d.isoformat() + "Z" if d else None


def order_out(o: Order, view="customer", history=None):
    d = {
        "id": o.id, "status": o.status, "created_at": iso(o.created_at), "partner": {"id": o.partner_id, "name": o.partner.name},
        "subtotal": o.subtotal, "delivery_fee": o.delivery_fee, "delivery_note": o.delivery_note or "", "grand_total": o.grand_total,
        "payment_method": o.payment_method, "payment_status": o.payment_status, "note": o.note,
        "customer_name": o.customer_name, "rating": o.rating, "review": o.review,
        "items": [{"name_uz": i.name_uz, "name_ru": i.name_ru, "price": i.unit_price, "qty": i.qty, "total": i.line_total} for i in o.items],
        "next": [n for n, a in TRANSITIONS.get(o.status, {}).items() if view in a],
    }
    if view in ("courier", "admin") and o.partner.lat is not None and o.partner.lon is not None:
        d["partner"].update(lat=o.partner.lat, lon=o.partner.lon)
    if view != "partner":  # hamkor mijoz manzili va telefonini ko'rmaydi
        d.update(phone=o.phone, address_text=o.address_text, lat=o.lat, lon=o.lon)
        d["courier"] = {"id": o.courier.id, "name": o.courier.name, "phone": o.courier.phone} if o.courier else None
    if view == "customer" and o.status == "AWAITING_PAYMENT" and o.pay_card:
        d["payment"] = {"card": o.pay_card, "amount": o.pay_amount, "expires_at": iso(o.pay_expires)}
    if history is not None:
        d["history"] = [{"old": h.old_status, "new": h.new_status, "actor": h.actor, "note": h.note, "at": iso(h.created_at)} for h in history]
    return d


async def history_of(s, oid):
    return (await s.scalars(select(StatusHistory).where(StatusHistory.order_id == oid).order_by(StatusHistory.id))).all()


async def change_status(s, o: Order, new: str, actor: str, uid: int, note: str = ""):
    if actor not in TRANSITIONS.get(o.status, {}).get(new, set()):
        raise HTTPException(409, "bad_transition")
    old, o.status = o.status, new
    if new == "DELIVERED":
        o.payment_status = "PAID"
    if new == "REFUNDED":
        o.payment_status = "REFUNDED"
    s.add(StatusHistory(order_id=o.id, old_status=old, new_status=new, actor=actor, actor_tg=uid, note=note))
    if actor == "admin":
        s.add(AuditLog(actor_tg=uid, action="order_status", entity="order", entity_id=o.id, meta=json.dumps({"from": old, "to": new, "note": note})))
    await s.commit()
    text = f"🧾 <b>Buyurtma #{o.id}</b>\n{TXT.get(new, new)}" + (f"\n💬 {html.escape(note)}" if note and actor != "customer" else "")
    bots.spawn(bots.notify("user", o.customer_tg, text))
    if actor == "customer" and old != "AWAITING_PAYMENT" and o.partner.owner_tg_id:  # to'lanmagan buyurtmadan hamkor xabardor emas
        bots.spawn(bots.notify("partner", o.partner.owner_tg_id, f"🚫 <b>Buyurtma #{o.id}</b>\nMijoz buyurtmani bekor qildi"))


async def load_order(s, oid, lock: bool = False):
    """lock=True: qatorni tranzaksiya oxirigacha qulflaydi (bir vaqtdagi holat o'zgarishlari to'qnashmasligi uchun)."""
    if lock:
        o = await s.scalar(select(Order).where(Order.id == oid).with_for_update(of=Order).execution_options(populate_existing=True))
    else:
        o = await s.get(Order, oid)
    if not o:
        raise HTTPException(404, "order_not_found")
    return o


# ---------------------------------------------------------------- LOGIN (hamkor / kuryer)
_FAILS: dict[str, list[float]] = {}
_FAILS_MAX = 50_000


def _rate_ok(key: str, limit: int = 8, window: int = 600) -> bool:
    t = time.time()
    if len(_FAILS) > _FAILS_MAX // 2:  # xotira o'sib ketmasligi uchun eskirgan yozuvlarni tozalash
        for k in [k for k, v in _FAILS.items() if not v or t - v[-1] > window]:
            _FAILS.pop(k, None)
    if key not in _FAILS and len(_FAILS) >= _FAILS_MAX:
        return False
    _FAILS[key] = fresh = [x for x in _FAILS.get(key, []) if t - x < window]
    return len(fresh) < limit


def _rate_take(key: str, limit: int, window: int) -> bool:
    """Chegaradan oshmagan bo'lsa urinishni hisobga olib True qaytaradi."""
    if not _rate_ok(key, limit, window):
        return False
    _FAILS[key].append(time.time())
    return True


class LoginIn(BaseModel):
    role: str = Field(pattern="^(partner|courier)$")
    login: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=64)


@router.post("/login")
async def login(b: LoginIn, request: Request, x_init_data: str = Header(""), s: AsyncSession = Depends(get_session)):
    ip = client_ip(request)
    lg = b.login.strip().lower()
    # IP bo'yicha umumiy, (IP+login) bo'yicha qat'iy, login bo'yicha keng limit: begona odam loginni bloklab qo'ya olmaydi
    limits = ((f"ip:{ip}", 30), (f"ipl:{ip}:{lg}", 8), (f"lg:{lg}", 60))
    if not all([_rate_ok(k, n) for k, n in limits]):
        raise HTTPException(429, "too_many_attempts")
    keys = [k for k, _ in limits]
    model = Partner if b.role == "partner" else Courier
    obj = await s.scalar(select(model).where(model.login == lg, model.is_active == True))  # noqa
    if not obj or not verify_password(b.password, obj.password_hash):
        for k in keys:
            _FAILS.setdefault(k, []).append(time.time())
        raise HTTPException(401, "bad_login")
    _FAILS.pop(f"ipl:{ip}:{lg}", None)
    # Telegram ichida kirilgan bo'lsa, bot xabarnomalari uchun ID ni avtomatik eslab qolamiz (majburiy emas)
    try:
        tg = validate_init_data(x_init_data, TOKENS[b.role])["id"]
        field = "owner_tg_id" if b.role == "partner" else "tg_id"
        if getattr(obj, field) != tg and not await s.scalar(select(model.id).where(getattr(model, field) == tg, model.id != obj.id)):
            setattr(obj, field, tg)
    except Exception:
        pass
    await s.execute(delete(AuthToken).where(AuthToken.expires_at < now()))  # muddati o'tgan tokenlarni tozalash
    stale = (await s.scalars(select(AuthToken.id).where(AuthToken.role == b.role, AuthToken.subject_id == obj.id)
                             .order_by(AuthToken.id.desc()).offset(9))).all()  # bitta hisobga ko'pi bilan 10 ta qurilma
    if stale:
        await s.execute(delete(AuthToken).where(AuthToken.id.in_(stale)))
    token = new_token()
    s.add(AuthToken(token_hash=token_hash(token), role=b.role, subject_id=obj.id, expires_at=now() + timedelta(days=TOKEN_DAYS)))
    await s.commit()
    return {"token": token, "role": b.role, "name": obj.name}


@router.post("/logout")
async def logout(authorization: str = Header(""), s: AsyncSession = Depends(get_session)):
    tok = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
    if tok:
        await s.execute(delete(AuthToken).where(AuthToken.token_hash == token_hash(tok)))
        await s.commit()
    return {"ok": True}


DEFAULT_SETTINGS = {"snow": "1", "orders_paused": "0"}
SEASONS = ("auto", "winter", "spring", "summer", "autumn")


def season_now() -> str:
    """O'zbekiston vaqti bo'yicha hozirgi fasl."""
    m = uz_now().month
    return "winter" if m in (12, 1, 2) else "spring" if m in (3, 4, 5) else "summer" if m in (6, 7, 8) else "autumn"


async def get_settings(s) -> dict:
    stored = {r.key: r.value for r in (await s.scalars(select(Setting))).all()}
    merged = {**DEFAULT_SETTINGS, **stored}
    out = {k: merged[k] == "1" for k in DEFAULT_SETTINGS}
    season = stored.get("season", "auto")
    if season not in SEASONS:
        season = "auto"
    out["season"] = season
    out["season_eff"] = season_now() if season == "auto" else season
    return out


# ---------------------------------------------------------------- HAMYONAPI CALLBACK
async def _callback_params(request: Request) -> dict:
    raw = await request.body()
    if "json" in request.headers.get("content-type", ""):
        try:
            d = json.loads(raw or b"{}")
        except ValueError:
            return {}
        return {str(k): v for k, v in d.items()} if isinstance(d, dict) else {}
    from urllib.parse import parse_qsl
    d = dict(parse_qsl(raw.decode("utf-8", "ignore"), keep_blank_values=True))
    d.update(request.query_params)
    return d


@router.api_route("/hamyon/{stage}", methods=["GET", "POST"])
async def hamyon_callback(stage: str, request: Request):
    """HamyonAPI prepare/complete xabarlari. Imzo tekshiriladi, lekin buyurtma faqat serverdan olingan holat bilan
    tasdiqlanadi (settle_payment); soxta/takroriy xabar hech narsani buzmaydi."""
    if stage not in ("prepare", "complete"):
        raise HTTPException(404)
    p = await _callback_params(request)
    pid, amount, sign = str(p.get("payment_id", "")), str(p.get("amount", "")), str(p.get("sign", ""))
    if str(p.get("shop_id", C.HAMYON_SHOP_ID)) != C.HAMYON_SHOP_ID or not hamyon.sign_ok(pid, amount, sign):
        raise HTTPException(403, "bad_sign")
    async with Session() as s:
        o = await s.scalar(select(Order).where(Order.pay_id == pid))
        if not o:
            raise HTTPException(404, "order_not_found")
        oid, status, expected = o.id, o.status, o.pay_amount
    if str(expected) != amount.split(".")[0]:
        log.error("order %s: callback summasi mos emas (%s != %s)", oid, amount, expected)
        raise HTTPException(409, "amount_mismatch")
    if stage == "complete":
        status = await settle_payment(oid)
        if status == "PAYMENT_EXPIRED":
            await _late_payment_check(oid)
    return {"ok": True, "status": "ok"}


# ---------------------------------------------------------------- MIJOZ
@router.get("/settings")
async def public_settings(c: Ctx = Depends(auth("user")), s: AsyncSession = Depends(get_session)):
    return {**await get_settings(s), "card_online": hamyon.enabled()}


@router.get("/me")
async def me(c: Ctx = Depends(auth("user")), s: AsyncSession = Depends(get_session)):
    cu = await s.get(Customer, c.uid)
    total, delivered, spent = (await s.execute(select(
        func.count(Order.id),
        func.coalesce(func.sum(case_delivered()), 0),
        func.coalesce(func.sum(case_spent()), 0)).where(Order.customer_tg == c.uid))).one()
    return {
        "id": c.uid,
        "name": (cu.name or c.name) if cu else c.name,
        "phone": cu.phone if cu else None,
        "address": cu.address if cu else "",
        "lat": cu.lat if cu else None,
        "lon": cu.lon if cu else None,
        "stats": {"orders": int(total or 0), "delivered": int(delivered or 0), "spent": int(spent or 0)},
    }


@router.get("/partners")
async def partners(c: Ctx = Depends(auth("user")), s: AsyncSession = Depends(get_session)):
    rows = (await s.scalars(select(Partner).where(Partner.is_active == True).order_by(Partner.id))).all()  # noqa
    rows.sort(key=lambda p: not partner_open(p))  # ochiqlari tepada
    return [{"id": p.id, "name": p.name, "kind": p.kind, "description": p.description, "is_open": partner_open(p),
             "open_time": p.open_time, "close_time": p.close_time, "image_url": p.image_url} for p in rows]


@router.get("/partners/{pid}/products")
async def partner_products(pid: int, c: Ctx = Depends(auth("user")), s: AsyncSession = Depends(get_session)):
    pr = await s.get(Partner, pid)
    if not pr or not pr.is_active:
        raise HTTPException(404, "partner_not_found")
    rows = (await s.scalars(select(Product).where(Product.partner_id == pid, Product.is_deleted == False).order_by(Product.category, Product.id))).all()  # noqa
    return [{"id": p.id, "category": p.category, "name_uz": p.name_uz, "name_ru": p.name_ru, "description": p.description,
             "price": p.price, "image_url": p.image_url, "is_available": p.is_available} for p in rows]


@router.get("/zones")
async def zones(c: Ctx = Depends(auth("user")), s: AsyncSession = Depends(get_session)):
    rows = (await s.scalars(select(Zone).where(Zone.is_active == True))).all()  # noqa
    return [{"id": z.id, "name": z.name, "fee": z.fee, "per_km": z.per_km, "note": z.note or "", "min_order": z.min_order,
             "eta_minutes": z.eta_minutes} for z in rows]


@router.get("/quote")
async def quote(partner_id: int, zone_id: int, lat: float | None = None, lon: float | None = None,
                c: Ctx = Depends(auth("user")), s: AsyncSession = Depends(get_session)):
    """Yetkazish narxi: boshlang'ich narx + km x tarif."""
    partner, zone = await s.get(Partner, partner_id), await s.get(Zone, zone_id)
    if not partner or not zone:
        raise HTTPException(404, "zone_invalid")
    fee, km = calc_fee(zone, partner, lat, lon)
    return {"fee": fee, "km": km}


_GEO_CACHE: dict[tuple[float, float], tuple[float, dict]] = {}
_GEO_LOCK = asyncio.Lock()
_GEO_LAST = [0.0]


@router.get("/geocode")
async def geocode(lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180), c: Ctx = Depends(auth("user"))):
    """Koordinatadan manzil matni (OpenStreetMap). Topilmasa bo'sh qaytadi - mijoz o'zi yozadi.
    Nominatim siyosati (sekundiga 1 so'rov) uchun kesh + navbat; foydalanuvchiga daqiqasiga 20 ta."""
    import urllib.request
    if not (math.isfinite(lat) and math.isfinite(lon)):
        raise HTTPException(422, "bad_coords")
    if not _rate_take(f"geo:{c.uid}", 20, 60):
        raise HTTPException(429, "too_many_requests")
    ck = (round(lat, 4), round(lon, 4))
    hit = _GEO_CACHE.get(ck)
    if hit and time.time() - hit[0] < 86400:
        return hit[1]

    def fetch():
        req = urllib.request.Request(
            f"https://nominatim.openstreetmap.org/reverse?format=jsonv2&zoom=18&addressdetails=1&accept-language=uz,ru&lat={lat}&lon={lon}",
            headers={"User-Agent": "GijduvonGo/1.0"})
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.loads(r.read(200_000).decode())
    try:
        async with _GEO_LOCK:
            wait = 1.1 - (time.time() - _GEO_LAST[0])
            if wait > 0:
                await asyncio.sleep(wait)
            _GEO_LAST[0] = time.time()
            j = await asyncio.to_thread(fetch)
    except Exception:
        return {"address": ""}
    ad = j.get("address") or {}
    street = ad.get("road") or ad.get("pedestrian") or ad.get("residential") or ad.get("neighbourhood") or ""
    place = ad.get("suburb") or ad.get("quarter") or ad.get("village") or ad.get("city") or ad.get("town") or ""
    parts = [p for p in (street, ad.get("house_number") and f"{ad['house_number']}-uy", place if place != street else "") if p]
    out = {"address": ", ".join(parts)[:200]}
    if len(_GEO_CACHE) > 2000:
        _GEO_CACHE.clear()
    _GEO_CACHE[ck] = (time.time(), out)
    return out


PHONE_RE = re.compile(r"^\+?[0-9][0-9\s\-()]{5,18}$")


def _check_phone(v: str) -> str:
    v = v.strip()
    if not PHONE_RE.fullmatch(v):
        raise ValueError("bad phone")
    return v


class ItemIn(BaseModel):
    product_id: int
    qty: int = Field(ge=1, le=50)


class OrderIn(BaseModel):
    partner_id: int
    zone_id: int
    items: list[ItemIn] = Field(min_length=1, max_length=60)
    address_text: str = Field(min_length=5, max_length=300)
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)
    phone: str = Field(min_length=7, max_length=20)
    note: str = Field("", max_length=300)
    payment_method: str = Field("cash", pattern="^(cash|card_courier|card_online)$")

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v):
        return _check_phone(v)

    @model_validator(mode="after")
    def validate_location_pair(self):
        if (self.lat is None) != (self.lon is None):
            raise ValueError("lat and lon must be supplied together")
        return self


def announce_new_order(o: Order):
    """Buyurtma hamkorga o'tganda (naqd: darhol, karta: to'lov tasdiqlangach) hamkor, admin va mijozga xabar yuboradi."""
    paid = o.payment_status == "PAID"
    lines = "\n".join(f"🍽 {i.qty} × {html.escape(i.name_uz)}" for i in o.items)
    pname = html.escape(o.partner.name)
    msg = (f"🛎 <b>Yangi buyurtma #{o.id}</b>\n🏪 {pname}\n\n{lines}\n\n💰 Mahsulotlar: <b>{money(o.subtotal)}</b>"
           + ("\n💳 Karta bilan to'langan" if paid else "")
           + (f"\n🗒 Izoh: {html.escape(o.note)}" if o.note else ""))
    bots.spawn(bots.notify("partner", o.partner.owner_tg_id, msg))
    adm = (msg + f"\n🚚 Yetkazish: {money(o.delivery_fee) if o.delivery_fee else (o.delivery_note or '—')}\n🧾 Jami: <b>{money(o.grand_total)}</b>\n📍 {html.escape(o.address_text)}\n"
           f"📞 {html.escape(o.phone)}\n👤 {html.escape(o.customer_name or '-')}")
    for a in C.ADMIN_IDS:
        bots.spawn(bots.notify("admin", a, adm))
    bots.spawn(bots.notify("user", o.customer_tg, f"🧾 <b>Buyurtma #{o.id} yuborildi</b>\n🏪 {pname}\n💰 Jami: <b>{money(o.grand_total)}</b>\n"
                           + ("✅ To'lov qabul qilindi\n" if paid else "") + "⏳ Hamkor tasdiqlashini kuting"))


def alert_admins(text: str):
    for a in C.ADMIN_IDS:
        bots.spawn(bots.notify("admin", a, text))


async def _fail_card_order(s, o: Order, note: str):
    o.status, o.idem_key = "PAYMENT_EXPIRED", None  # idem_key bo'shatiladi: qayta urinish yangi buyurtma yaratsin
    s.add(StatusHistory(order_id=o.id, old_status="AWAITING_PAYMENT", new_status="PAYMENT_EXPIRED", actor="system", note=note))
    await s.commit()


_PAY_ALERT_AT = 0.0


async def _open_card_payment(s, o: Order):
    """HamyonAPI'da to'lov ochadi va karta/summa ma'lumotini buyurtmaga yozadi. Hamkorga hali xabar yuborilmaydi."""
    try:
        pay = await hamyon.create_payment(f"GG{o.id}", o.grand_total)
        # HamyonAPI band summa uchun bir necha so'm qo'shishi mumkin; kutilmagan farq bo'lsa mijozni yo'qotmaymiz
        if not o.grand_total <= pay.amount <= o.grand_total + 500:
            raise hamyon.HamyonError(f"amount_mismatch:{pay.amount}")
    except hamyon.HamyonError as e:
        log.error("order %s: to'lov ochilmadi: %s %s", o.id, e, getattr(e, "detail", ""))
        global _PAY_ALERT_AT
        if time.time() - _PAY_ALERT_AT > 300:  # adminni spamlamaslik: 5 daqiqada 1 ta
            _PAY_ALERT_AT = time.time()
            alert_admins(f"⚠️ Karta to'lovi ochilmadi (buyurtma #{o.id}): {e} {getattr(e, 'detail', '')}"[:400])
        await _fail_card_order(s, o, "To'lov ochilmadi")
        raise HTTPException(502, "payment_unavailable")
    o.pay_id, o.pay_card, o.pay_amount = pay.payment_id, pay.card, pay.amount
    o.pay_expires = now() + timedelta(seconds=pay.window)
    await s.commit()
    return order_out(o)


PAY_GRACE = timedelta(seconds=90)  # callback kechikishi uchun qo'shimcha vaqt
_ALERTED: set[tuple[int, str]] = set()
_LAST_CHECK: dict[int, float] = {}


async def settle_payment(oid: int) -> str:
    """Kutilayotgan karta to'lovini HamyonAPI'dan serverdan tekshirib, buyurtmani yangilaydi. Yangi holatni qaytaradi.
    Mijoz brauzeri yoki callback tanasiga ishonilmaydi: faqat serverdan olingan holat hisobga olinadi."""
    async with Session() as s:
        o = await s.get(Order, oid)
        if not o:
            return ""
        if o.status != "AWAITING_PAYMENT" or not o.pay_id:
            return o.status
        pay_id, due = o.pay_id, o.pay_expires
    try:
        st = await hamyon.payment_status(pay_id)
    except hamyon.HamyonError as e:
        log.warning("order %s: holatni tekshirib bo'lmadi: %s", oid, e)
        st = None
    async with Session() as s:
        o = await load_order(s, oid, lock=True)
        if o.status != "AWAITING_PAYMENT":
            return o.status
        if st and st.state == "paid":
            if st.amount is not None and st.amount != o.pay_amount:
                if (oid, "amount") not in _ALERTED:
                    _ALERTED.add((oid, "amount"))
                    alert_admins(f"⚠️ <b>Buyurtma #{oid}</b>: to'lov summasi mos emas (kutilgan {money(o.pay_amount)}, kelgan {money(st.amount)}). "
                                 f"Avtomatik tasdiqlanmadi, qo'lda tekshiring. To'lov ID: <code>{html.escape(o.pay_id)}</code>")
                return o.status
            o.payment_status, o.status = "PAID", "NEW"
            s.add(StatusHistory(order_id=o.id, old_status="AWAITING_PAYMENT", new_status="NEW", actor="system", note="Karta to'lovi tasdiqlandi"))
            await s.commit()
            announce_new_order(o)
            return "NEW"
        expired = bool(due) and now() > due + PAY_GRACE
        if st is None and (not due or now() < due + timedelta(minutes=10)):
            return o.status  # HamyonAPI vaqtincha javob bermayapti: pul o'tgan bo'lishi mumkin, shoshilib bekor qilmaymiz
        if (st and st.state == "cancelled") or expired:
            await _fail_card_order(s, o, "To'lov bajarilmadi")
            bots.spawn(bots.notify("user", o.customer_tg, f"🧾 <b>Buyurtma #{o.id}</b>\n{TXT['PAYMENT_EXPIRED']}"))
            return "PAYMENT_EXPIRED"
        return o.status


async def _late_payment_check(oid: int):
    """Muddati o'tgan buyurtma uchun pul kelgan bo'lsa adminga bildiradi (pul qaytarilishi yoki buyurtma tiklanishi kerak)."""
    async with Session() as s:
        o = await s.get(Order, oid)
        if not o or o.status != "PAYMENT_EXPIRED" or not o.pay_id or (oid, "late") in _ALERTED:
            return
        pay_id, amount = o.pay_id, o.pay_amount
    try:
        st = await hamyon.payment_status(pay_id)
    except hamyon.HamyonError:
        return
    if st.state == "paid":
        _ALERTED.add((oid, "late"))
        alert_admins(f"⚠️ <b>Buyurtma #{oid}</b> uchun to'lov kech keldi (buyurtma bekor bo'lgan): {money(amount or 0)}. "
                     f"Mijozga pulni qaytaring yoki buyurtmani qayta rasmiylashtiring. To'lov ID: <code>{html.escape(pay_id)}</code>")


LATE_WINDOW = timedelta(minutes=45)  # muddati o'tgan buyurtma uchun kech kelgan pulni shuncha vaqt kuzatamiz
LATE_EVERY = 8  # payment_watcher tsikllarida (8 x 15 s = 2 daqiqa)


async def late_payment_scan():
    """Callback kelmasa ham, bekor bo'lgan buyurtmaga pul tushgan bo'lsa adminga bildiradi."""
    async with Session() as s:
        ids = (await s.scalars(select(Order.id).where(
            Order.status == "PAYMENT_EXPIRED", Order.pay_id.is_not(None), Order.created_at > now() - LATE_WINDOW)
            .order_by(Order.id.desc()).limit(20))).all()
    for oid in ids:
        if (oid, "late") not in _ALERTED:
            try:
                await _late_payment_check(oid)
            except Exception:
                log.exception("order %s: kech to'lovni tekshirishda xato", oid)


async def payment_watcher():
    """Callback yetib bormasa ham to'lovlar tekshirilib, muddati o'tganlari bekor qilinadi."""
    tick = 0
    while True:
        tick += 1
        if tick % LATE_EVERY == 0:
            try:
                await late_payment_scan()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("late_payment_scan xatosi")
        try:
            async with Session() as s:
                ids = (await s.scalars(select(Order.id).where(Order.status == "AWAITING_PAYMENT").order_by(Order.id).limit(100))).all()
            for oid in ids:
                try:
                    await settle_payment(oid)
                except Exception:
                    log.exception("order %s: to'lovni tekshirishda xato", oid)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("payment_watcher xatosi")
        await asyncio.sleep(15)


_WATCHER: asyncio.Task | None = None


def start_payment_watcher():
    global _WATCHER
    if _WATCHER is None:
        _WATCHER = asyncio.create_task(payment_watcher())


async def stop_payment_watcher():
    global _WATCHER
    if _WATCHER:
        _WATCHER.cancel()
        _WATCHER = None


@router.post("/orders")
async def create_order(b: OrderIn, idem: str = Header("", alias="Idempotency-Key"),
                       c: Ctx = Depends(auth("user")), s: AsyncSession = Depends(get_session)):
    key = f"{c.uid}:{idem[:60]}" if idem else None
    if key:
        ex = await s.scalar(select(Order).where(Order.idem_key == key))
        if ex:
            return order_out(ex)
    if (await get_settings(s))["orders_paused"]:
        raise HTTPException(409, "orders_paused")
    card = b.payment_method == "card_online"
    if card:
        if not hamyon.enabled():
            raise HTTPException(409, "card_unavailable")
        if await s.scalar(select(func.count(Order.id)).where(Order.customer_tg == c.uid, Order.status == "AWAITING_PAYMENT")):
            raise HTTPException(409, "payment_pending")  # bir vaqtda faqat bitta to'lanmagan onlayn buyurtma
    # spamdan himoya: 10 daqiqada 5 tadan ko'p yoki 3 tadan ko'p kutilayotgan buyurtma yo'q
    recent = await s.scalar(select(func.count(Order.id)).where(Order.customer_tg == c.uid, Order.created_at > now() - timedelta(minutes=10),
        ~((Order.status == "PAYMENT_EXPIRED") & Order.pay_id.is_(None))))  # HamyonAPI ochilmagan urinishlar limitga kirmaydi
    waiting = await s.scalar(select(func.count(Order.id)).where(Order.customer_tg == c.uid, Order.status.in_(("NEW", "AWAITING_PAYMENT"))))
    if (recent or 0) >= 5 or (waiting or 0) >= 3:
        raise HTTPException(429, "too_many_orders")
    partner, zone = await s.get(Partner, b.partner_id), await s.get(Zone, b.zone_id)
    if not partner or not partner.is_active:
        raise HTTPException(404, "partner_not_found")
    if not partner_open(partner):
        raise HTTPException(409, "partner_closed")
    if not zone or not zone.is_active:
        raise HTTPException(422, "zone_invalid")
    qty: dict[int, int] = {}
    for i in b.items:
        qty[i.product_id] = qty.get(i.product_id, 0) + i.qty
    prods = (await s.scalars(select(Product).where(Product.id.in_(qty), Product.partner_id == partner.id,
                                                   Product.is_available == True, Product.is_deleted == False))).all()  # noqa
    if len(prods) != len(qty):
        raise HTTPException(422, "product_unavailable")
    sub = sum(p.price * qty[p.id] for p in prods)  # narx serverda hisoblanadi
    if sub < zone.min_order:
        raise HTTPException(422, "min_order")
    if zone.per_km and partner.lat is not None and partner.lon is not None and b.lat is None:
        raise HTTPException(422, "location_required")  # km bo'yicha tarifda GPS majburiy, aks holda narx aylanib o'tiladi
    fee, _km = calc_fee(zone, partner, b.lat, b.lon)
    cu = await s.get(Customer, c.uid) or Customer(tg_id=c.uid, name=c.name)
    profile_name = (cu.name or c.name).strip()
    o = Order(customer_tg=c.uid, customer_name=profile_name, phone=b.phone, partner=partner, zone_id=zone.id, subtotal=sub,
              delivery_fee=fee, delivery_note=(zone.note or "") if not fee else "", grand_total=sub + fee, payment_method=b.payment_method, status="AWAITING_PAYMENT" if card else "NEW", address_text=b.address_text,
              lat=b.lat, lon=b.lon, note=b.note, idem_key=key,
              items=[OrderItem(product_id=p.id, name_uz=p.name_uz, name_ru=p.name_ru, unit_price=p.price, qty=qty[p.id],
                               line_total=p.price * qty[p.id]) for p in prods])
    s.add(o)
    cu.name = profile_name
    cu.phone = b.phone.strip()
    cu.address = b.address_text.strip()
    if b.lat is not None and b.lon is not None:
        cu.lat, cu.lon = b.lat, b.lon
    s.add(cu)
    try:
        await s.flush()
        s.add(StatusHistory(order_id=o.id, old_status=None, new_status=o.status, actor="customer", actor_tg=c.uid))
        await s.commit()
    except IntegrityError:
        await s.rollback()
        ex = await s.scalar(select(Order).where(Order.idem_key == key, Order.customer_tg == c.uid)) if key else None
        if not ex:
            raise HTTPException(409, "conflict")
        return order_out(ex)
    if card:
        return await _open_card_payment(s, o)
    announce_new_order(o)
    return order_out(o)


@router.get("/orders")
async def my_orders(c: Ctx = Depends(auth("user")), s: AsyncSession = Depends(get_session)):
    rows = (await s.scalars(select(Order).where(Order.customer_tg == c.uid).order_by(Order.id.desc()).limit(50))).all()
    return [order_out(o) for o in rows]


async def own_order(s, c, oid, lock: bool = False):
    o = await load_order(s, oid, lock)
    if o.customer_tg != c.uid:
        raise HTTPException(404, "order_not_found")  # boshqa mijoz buyurtmasi ko'rinmaydi
    return o


@router.get("/orders/{oid}")
async def my_order(oid: int, c: Ctx = Depends(auth("user")), s: AsyncSession = Depends(get_session)):
    o = await own_order(s, c, oid)
    if o.status == "AWAITING_PAYMENT" and time.time() - _LAST_CHECK.get(oid, 0) > 4:  # mijoz kutayotganda tezroq tasdiqlash
        if len(_LAST_CHECK) > 2000:
            _LAST_CHECK.clear()
        _LAST_CHECK[oid] = time.time()
        await settle_payment(oid)
        await s.refresh(o)
    return order_out(o, history=await history_of(s, oid))


@router.post("/orders/{oid}/cancel")
async def cancel(oid: int, c: Ctx = Depends(auth("user")), s: AsyncSession = Depends(get_session)):
    o = await own_order(s, c, oid, lock=True)
    await change_status(s, o, "PAYMENT_EXPIRED" if o.status == "AWAITING_PAYMENT" else "CANCELLED", "customer", c.uid, "Mijoz bekor qildi")
    return order_out(o)


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    review: str = Field("", max_length=500)


@router.post("/orders/{oid}/review")
async def review(oid: int, b: ReviewIn, c: Ctx = Depends(auth("user")), s: AsyncSession = Depends(get_session)):
    o = await own_order(s, c, oid, lock=True)
    if o.status != "DELIVERED" or o.rating:
        raise HTTPException(409, "cannot_review")
    o.rating, o.review = b.rating, b.review
    await s.commit()
    return order_out(o)


@router.get("/notifications")
async def notifications(c: Ctx = Depends(auth("user")), s: AsyncSession = Depends(get_session)):
    """Mijoz buyurtmalari bo'yicha holat o'zgarishlari (mijozning o'z amallaridan tashqari)."""
    rows = (await s.execute(
        select(StatusHistory, Order.partner_id)
        .join(Order, Order.id == StatusHistory.order_id)
        .where(Order.customer_tg == c.uid, StatusHistory.actor != "customer")
        .order_by(StatusHistory.id.desc()).limit(30))).all()
    return [{"id": h.id, "order_id": h.order_id, "status": h.new_status, "note": h.note, "at": iso(h.created_at)} for h, _ in rows]


class ProfileIn(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    phone: str | None = Field(None, max_length=20)
    address: str | None = Field(None, max_length=300)
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value):
        if value is not None and not value.strip():
            raise ValueError("name cannot be blank")
        return value.strip() if value is not None else value

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value):
        if value is None:
            return value
        return _check_phone(value)

    @model_validator(mode="after")
    def validate_location_pair(self):
        if (self.lat is None) != (self.lon is None):
            raise ValueError("lat and lon must be supplied together")
        return self


@router.put("/me")
async def save_me(b: ProfileIn, c: Ctx = Depends(auth("user")), s: AsyncSession = Depends(get_session)):
    cu = await s.get(Customer, c.uid) or Customer(tg_id=c.uid, name=c.name)
    if b.phone is not None:
        cu.phone = b.phone.strip()
    if b.name is not None:
        cu.name = b.name.strip()
    if b.address is not None:
        cu.address = b.address.strip()
    if (b.lat is None) != (b.lon is None):
        raise HTTPException(422, "location_incomplete")
    if b.lat is not None and b.lon is not None:
        cu.lat, cu.lon = b.lat, b.lon
    s.add(cu)
    await s.commit()
    return {"ok": True}


# ---------------------------------------------------------------- HAMKOR
class StatusIn(BaseModel):
    status: str
    note: str = Field("", max_length=300)
    minutes: int | None = Field(None, ge=1, le=240)


PROD_FIELDS = {"category", "name_uz", "name_ru", "description", "price", "image_url", "is_available"}


BOUNDS = {"lat": (-90, 90), "lon": (-180, 180), "commission": (0, 100), "fee": (0, 10_000_000), "per_km": (0, 1_000_000),
          "min_order": (0, 100_000_000), "eta_minutes": (0, 1440), "price": (0, 1_000_000_000),
          "owner_tg_id": (1, 10**13), "tg_id": (1, 10**13)}
KINDS = {"restaurant", "market", "pharmacy", "shop"}


def apply(o, model, allowed, data):
    if isinstance(data.get("price"), str):
        data["price"] = re.sub(r"[^\d]", "", data["price"])
    for k in allowed:
        if k not in data:
            continue
        col, v = model.__table__.c[k], data[k]
        if k == "image_url" and v and not (isinstance(v, str) and (v.startswith("/static/uploads/") or v.startswith("https://"))):
            raise HTTPException(422, "bad_image")
        if k in ("open_time", "close_time"):
            if not (isinstance(v, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v.strip())):
                raise HTTPException(422, "bad_hours")
            setattr(o, k, v.strip())
            continue
        if v in ("", None):
            if not col.nullable and col.type.python_type is not str:
                continue
            v = None if col.nullable else ""
        if v is not None:
            try:
                if col.type.python_type is bool:
                    if isinstance(v, str):
                        lowered = v.strip().lower()
                        if lowered not in {"true", "false", "1", "0", "yes", "no", "on", "off"}:
                            raise ValueError("invalid boolean")
                        v = lowered in {"true", "1", "yes", "on"}
                    else:
                        v = bool(v)
                else:
                    v = col.type.python_type(v)
            except Exception:
                raise HTTPException(422, f"bad_{k}")
            if isinstance(v, float) and not math.isfinite(v):
                raise HTTPException(422, f"bad_{k}")
            if k in BOUNDS and isinstance(v, (int, float)) and not isinstance(v, bool) and not (BOUNDS[k][0] <= v <= BOUNDS[k][1]):
                raise HTTPException(422, f"bad_{k}")
            maxlen = getattr(col.type, "length", None)
            if isinstance(v, str) and maxlen and len(v) > maxlen:
                raise HTTPException(422, f"bad_{k}")
            if k == "kind" and v not in KINDS:
                raise HTTPException(422, "bad_kind")
        setattr(o, k, v)


def row(o):
    d = {c.name: (iso(getattr(o, c.name)) if isinstance(getattr(o, c.name), datetime) else getattr(o, c.name))
         for c in o.__table__.columns if c.name != "password_hash"}
    if hasattr(o, "password_hash"):
        d["has_password"] = bool(o.password_hash)
    return d


def partner_out(p):
    return {"id": p.id, "name": p.name, "kind": p.kind, "is_open": p.is_open, "open_now": partner_open(p),
            "open_time": p.open_time, "close_time": p.close_time, "commission": p.commission,
            "description": p.description or "", "phone": p.phone or "", "image_url": p.image_url or ""}


@router.get("/partner/me")
async def p_me(c: Ctx = Depends(auth("partner"))):
    return partner_out(c.partner)


@router.put("/partner/me")
async def p_me_edit(data: dict = Body(...), c: Ctx = Depends(auth("partner")), s: AsyncSession = Depends(get_session)):
    from .upload import save_base64_image, delete_image
    p = c.partner
    name = str(data.get("name", p.name) or "").strip()
    if not name or len(name) > 120:
        raise HTTPException(422, "bad_name")
    old_image, new_image = p.image_url, None
    if data.get("image_data"):
        try:
            new_image = await save_base64_image(data["image_data"], f"partners_{p.id}")
        except ValueError as exc:
            raise HTTPException(422, "bad_image") from exc
        p.image_url = new_image
    p.name = name
    p.description = str(data.get("description", p.description) or "").strip()[:500]
    phone = str(data.get("phone", p.phone) or "").strip()[:20]
    p.phone = phone or None
    try:
        await s.commit()
    except Exception:
        await s.rollback()
        if new_image:
            await delete_image(new_image)
        raise
    if new_image and old_image and old_image != new_image:
        await delete_image(old_image)
    return partner_out(p)


@router.post("/partner/toggle-open")
async def p_toggle(c: Ctx = Depends(auth("partner")), s: AsyncSession = Depends(get_session)):
    c.partner.is_open = not c.partner.is_open
    s.add(c.partner)
    await s.commit()
    return {"is_open": c.partner.is_open}


@router.get("/partner/orders")
async def p_orders(c: Ctx = Depends(auth("partner")), s: AsyncSession = Depends(get_session)):
    rows = (await s.scalars(select(Order).where(Order.partner_id == c.partner.id, Order.status.not_in(UNPAID_STATES)).order_by(Order.id.desc()).limit(100))).all()
    return [order_out(o, "partner") for o in rows]


@router.post("/partner/orders/{oid}/status")
async def p_status(oid: int, b: StatusIn, c: Ctx = Depends(auth("partner")), s: AsyncSession = Depends(get_session)):
    o = await load_order(s, oid, lock=True)
    if o.partner_id != c.partner.id:
        raise HTTPException(404, "order_not_found")
    note = b.note or (f"Tayyorlash vaqti: {b.minutes} daqiqa" if b.minutes and b.status == "ACCEPTED" else "")
    await change_status(s, o, b.status, "partner", c.uid, note)
    return order_out(o, "partner")


@router.get("/partner/products")
async def p_products(c: Ctx = Depends(auth("partner")), s: AsyncSession = Depends(get_session)):
    rows = (await s.scalars(select(Product).where(Product.partner_id == c.partner.id, Product.is_deleted == False).order_by(Product.category, Product.id))).all()  # noqa
    return [row(p) for p in rows]


async def own_product(s, c, pid):
    p = await s.get(Product, pid)
    if not p or p.partner_id != c.partner.id or p.is_deleted:
        raise HTTPException(404, "product_not_found")
    return p


@router.put("/partner/products/{pid}")
async def p_edit(pid: int, data: dict = Body(...), c: Ctx = Depends(auth("partner")), s: AsyncSession = Depends(get_session)):
    """Hamkor faqat mahsulotni yoqib/o'chira oladi. Nom, narx, rasm va o'chirish faqat adminda."""
    if set(data) - {"is_available"}:
        raise HTTPException(403, "admin_only")
    p = await own_product(s, c, pid)
    apply(p, Product, {"is_available"}, data)
    await s.commit()
    return row(p)


@router.get("/partner/stats")
async def p_stats(c: Ctx = Depends(auth("partner")), s: AsyncSession = Depends(get_session)):
    week = await period_orders(s, 7, c.partner.id)
    today = [o for o in week if o.created_at >= day_start(0)[0]]
    return {"today": summarize(today), "week": summarize(week), "series": series(week, 7)}


# ---------------------------------------------------------------- KURYER
@router.get("/courier/me")
async def courier_me(c: Ctx = Depends(auth("courier"))):
    return {"id": c.courier.id, "name": c.courier.name}


@router.get("/courier/orders")
async def courier_orders(c: Ctx = Depends(auth("courier")), s: AsyncSession = Depends(get_session)):
    rows = (await s.scalars(select(Order).where(
        Order.courier_id == c.courier.id
    ).order_by(Order.id.desc()).limit(50))).all()
    return [order_out(o, "courier") for o in rows]


@router.post("/courier/orders/{oid}/pickup")
async def courier_pickup(oid: int, c: Ctx = Depends(auth("courier")), s: AsyncSession = Depends(get_session)):
    o = await load_order(s, oid, lock=True)
    if o.courier_id != c.courier.id:
        raise HTTPException(404, "order_not_found")
    await change_status(s, o, "PICKED_UP", "courier", c.uid, f"Kuryer: {c.courier.name}")
    return order_out(o, "courier")


@router.post("/courier/orders/{oid}/deliver")
async def courier_deliver(oid: int, c: Ctx = Depends(auth("courier")), s: AsyncSession = Depends(get_session)):
    o = await load_order(s, oid, lock=True)
    if o.courier_id != c.courier.id:
        raise HTTPException(404, "order_not_found")
    await change_status(s, o, "DELIVERED", "courier", c.uid)
    return order_out(o, "courier")


# ---------------------------------------------------------------- ADMIN
RES = {
    "partners": (Partner, {"name", "kind", "description", "phone", "owner_tg_id", "commission", "is_active", "is_open", "open_time", "close_time", "image_url", "lat", "lon"}),
    "couriers": (Courier, {"name", "phone", "vehicle", "is_active", "tg_id"}),
    "zones": (Zone, {"name", "fee", "per_km", "note", "min_order", "eta_minutes", "is_active"}),
}


def audit(s, c, action, entity, eid, meta=None):
    s.add(AuditLog(actor_tg=c.uid, action=action, entity=entity, entity_id=eid, meta=json.dumps(meta or {}, ensure_ascii=False)))


@router.get("/admin/stats")
async def a_stats(c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    week = await period_orders(s, 7)
    today = [o for o in week if o.created_at >= day_start(0)[0]]
    customers = await s.scalar(select(func.count(Customer.tg_id)))
    avg_rating = await s.scalar(select(func.avg(Order.rating)).where(Order.rating.is_not(None)))
    return {"today": summarize(today), "week": summarize(week), "series": series(week, 7),
            "new_now": sum(o.status == "NEW" for o in week), "active_now": sum(o.status in PARTNER_ACTIVE for o in week),
            "customers": int(customers or 0), "avg_rating": round(float(avg_rating), 1) if avg_rating else None}


@router.get("/admin/orders")
async def a_orders(status: str = "", q: str = "", partner_id: str = "", c: Ctx = Depends(auth("admin")),
                   s: AsyncSession = Depends(get_session)):
    stmt = select(Order).order_by(Order.id.desc()).limit(150)
    if status:
        stmt = stmt.where(Order.status.in_(status.split(",")))
    else:  # to'lanmagan onlayn buyurtmalar (va ochilmagan urinishlar) umumiy ro'yxatni to'ldirmasin
        stmt = stmt.where(Order.status.not_in(UNPAID_STATES))
    if partner_id.isdigit():
        stmt = stmt.where(Order.partner_id == int(partner_id))
    q = q.strip().lstrip("#")
    if q:
        conds = [Order.phone.ilike(_like(q), escape="\\"), Order.customer_name.ilike(_like(q), escape="\\")]
        if q.isdigit() and len(q) < 10:
            conds.append(Order.id == int(q))
        stmt = stmt.where(or_(*conds))
    return [order_out(o, "admin") for o in (await s.scalars(stmt)).all()]


@router.get("/admin/orders/{oid}")
async def a_order(oid: int, c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    return order_out(await load_order(s, oid), "admin", await history_of(s, oid))


@router.post("/admin/orders/{oid}/status")
async def a_status(oid: int, b: StatusIn, c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    o = await load_order(s, oid, lock=True)
    await change_status(s, o, b.status, "admin", c.uid, b.note)
    return order_out(o, "admin", await history_of(s, oid))


class AssignIn(BaseModel):
    courier_id: int


@router.post("/admin/orders/{oid}/assign")
async def a_assign(oid: int, b: AssignIn, c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    o, cr = await load_order(s, oid, lock=True), await s.get(Courier, b.courier_id)
    if not cr or not cr.is_active:
        raise HTTPException(422, "courier_invalid")
    if o.status not in ("READY_FOR_PICKUP", "COURIER_ASSIGNED"):
        raise HTTPException(409, "bad_transition")
    o.courier = cr
    audit(s, c, "assign_courier", "order", o.id, {"courier": cr.name})
    first = o.status == "READY_FOR_PICKUP"
    if first:
        await change_status(s, o, "COURIER_ASSIGNED", "admin", c.uid, f"Kuryer: {cr.name}, {cr.phone}")
    else:
        await s.commit()
    bots.spawn(bots.notify("courier", cr.tg_id,
                           f"🛵 <b>Yangi buyurtma #{o.id}</b>\n🏪 {html.escape(o.partner.name)}\n📍 {html.escape(o.address_text)}\n"
                           f"📞 {html.escape(o.phone)}\n💰 Jami: <b>{money(o.grand_total)}</b> · "
                           f"{'💵 naqd' if o.payment_method == 'cash' else '💳 karta'}"))
    if o.partner.owner_tg_id:
        bots.spawn(bots.notify("partner", o.partner.owner_tg_id,
                               f"🛵 <b>Buyurtma #{o.id}</b>\nKuryer biriktirildi: {html.escape(cr.name)}"))
    return order_out(o, "admin", await history_of(s, oid))


def apply_credentials(o, res: str, data: dict) -> bool:
    """Admin berayotgan login/parol (faqat hamkor va kuryer). Parol bo'sh qoldirilsa o'zgarmaydi. Parol o'zgargan bo'lsa True."""
    login_given, pw = "login" in data, data.pop("password", None)
    lg = data.pop("login", None)
    if res not in ("partners", "couriers"):
        return False
    if login_given:
        lg = (lg or "").strip().lower()
        if lg and not re.fullmatch(r"[a-z0-9_.\-]{3,30}", lg):
            raise HTTPException(422, "bad_login_format")
        o.login = lg or None
    if pw:
        if not isinstance(pw, str) or not 8 <= len(pw) <= 64:
            raise HTTPException(422, "bad_password")
        o.password_hash = hash_password(pw)
        return True
    return False


@router.get("/admin/r/{res}")
async def a_list(res: str, c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    if res not in RES:
        raise HTTPException(404)
    return [row(x) for x in (await s.scalars(select(RES[res][0]).order_by(RES[res][0].id.desc()))).all()]


@router.post("/admin/r/{res}")
async def a_create(res: str, data: dict = Body(...), c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    from .upload import save_base64_image
    if res not in RES:
        raise HTTPException(404)
    model, fields = RES[res]
    o = model(name="")

    new_image = None
    if data.get("image_data"):
        try:
            new_image = await save_base64_image(data["image_data"], f"{res}_{c.uid}")
            o.image_url = new_image
            data.pop("image_data", None)
        except ValueError as exc:
            raise HTTPException(422, "bad_image") from exc

    try:
        apply_credentials(o, res, data)
        apply(o, model, fields, data)
        if not o.name:
            raise HTTPException(422, "bad_name")
        s.add(o)
        await s.flush()
        audit(s, c, "create", res, o.id, data)
        await s.commit()
    except IntegrityError as exc:
        await s.rollback()
        if new_image:
            from .upload import delete_image
            await delete_image(new_image)
        raise HTTPException(409, "duplicate") from exc
    except Exception:
        await s.rollback()
        if new_image:
            from .upload import delete_image
            await delete_image(new_image)
        raise
    return row(o)


@router.put("/admin/r/{res}/{rid}")
async def a_update(res: str, rid: int, data: dict = Body(...), c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    from .upload import save_base64_image, delete_image
    if res not in RES:
        raise HTTPException(404)
    model, fields = RES[res]
    o = await s.get(model, rid)
    if not o:
        raise HTTPException(404)

    old_image = getattr(o, "image_url", "")
    new_image = None
    if data.get("image_data"):
        try:
            new_image = await save_base64_image(data["image_data"], f"{res}_{rid}")
        except ValueError as exc:
            raise HTTPException(422, "bad_image") from exc
        o.image_url = new_image
        data.pop("image_data", None)

    pw_changed = False
    try:
        pw_changed = apply_credentials(o, res, data)
        apply(o, model, fields, data)
    except Exception:
        if new_image:
            await delete_image(new_image)
        raise
    if pw_changed or (getattr(o, "is_active", True) is False):  # parol almashsa yoki o'chirilsa, barcha qurilmalardan chiqariladi
        await s.execute(delete(AuthToken).where(AuthToken.role == res[:-1], AuthToken.subject_id == o.id))
    audit(s, c, "update", res, o.id, {**data, **({"password": "***"} if pw_changed else {})})
    try:
        await s.commit()
    except IntegrityError as exc:
        await s.rollback()
        if new_image:
            await delete_image(new_image)
        raise HTTPException(409, "duplicate") from exc
    except Exception:
        await s.rollback()
        if new_image:
            await delete_image(new_image)
        raise
    if new_image and old_image and old_image != new_image:
        await delete_image(old_image)
    return row(o)


@router.get("/admin/audit")
async def a_audit(c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    rows = (await s.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(100))).all()
    return [row(x) for x in rows]


# ---------------------------------------------------------------- ADMIN: QO'SHIMCHA
class SettingsIn(BaseModel):
    snow: bool | None = None
    orders_paused: bool | None = None
    season: str | None = Field(None, pattern="^(auto|winter|spring|summer|autumn)$")


@router.get("/admin/settings")
async def a_settings(c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    return await get_settings(s)


@router.put("/admin/settings")
async def a_settings_put(b: SettingsIn, c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    changed = {}
    for key, val in b.model_dump(exclude_none=True).items():
        row_ = await s.get(Setting, key)
        if not row_:
            row_ = Setting(key=key)
            s.add(row_)
        row_.value = val if key == "season" else ("1" if val else "0")
        changed[key] = val
    if changed:
        audit(s, c, "settings", "settings", None, changed)
    await s.commit()
    return await get_settings(s)


class OrderEditIn(BaseModel):
    address_text: str | None = Field(None, min_length=3, max_length=300)
    phone: str | None = Field(None, min_length=7, max_length=20)
    note: str | None = Field(None, max_length=300)


@router.put("/admin/orders/{oid}")
async def a_order_edit(oid: int, b: OrderEditIn, c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    o = await load_order(s, oid)
    data = b.model_dump(exclude_none=True)
    for k_, v in data.items():
        setattr(o, k_, v.strip())
    audit(s, c, "order_edit", "order", o.id, data)
    await s.commit()
    return order_out(o, "admin", await history_of(s, oid))


# --- admin: har qanday hamkorning mahsulotlari
async def admin_save_product(s, c, p: Product, data: dict, new: bool):
    from .upload import save_base64_image, delete_image
    old_image, new_image = p.image_url, None
    if data.get("image_data"):
        try:
            new_image = await save_base64_image(data["image_data"], f"product_{p.partner_id}")
        except ValueError as exc:
            raise HTTPException(422, "bad_image") from exc
        p.image_url = new_image
    data.pop("image_data", None)
    try:
        apply(p, Product, PROD_FIELDS, data)
        if not p.name_uz or p.price <= 0:
            raise HTTPException(422, "bad_product")
        s.add(p)
        await s.flush()
        audit(s, c, "create" if new else "update", "product", p.id, data)
        await s.commit()
    except Exception:
        await s.rollback()
        if new_image:
            await delete_image(new_image)
        raise
    if new_image and old_image and old_image != new_image:
        await delete_image(old_image)
    return row(p)


@router.get("/admin/partners/{pid}/products")
async def a_products(pid: int, c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    rows = (await s.scalars(select(Product).where(Product.partner_id == pid, Product.is_deleted == False)  # noqa
                            .order_by(Product.category, Product.id))).all()
    return [row(p) for p in rows]


@router.post("/admin/partners/{pid}/products")
async def a_product_add(pid: int, data: dict = Body(...), c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    if not await s.get(Partner, pid):
        raise HTTPException(404, "partner_not_found")
    return await admin_save_product(s, c, Product(partner_id=pid, name_uz="", price=0), data, True)


@router.put("/admin/products/{prid}")
async def a_product_edit(prid: int, data: dict = Body(...), c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    p = await s.get(Product, prid)
    if not p or p.is_deleted:
        raise HTTPException(404, "product_not_found")
    return await admin_save_product(s, c, p, data, False)


@router.delete("/admin/products/{prid}")
async def a_product_del(prid: int, c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    p = await s.get(Product, prid)
    if not p or p.is_deleted:
        raise HTTPException(404, "product_not_found")
    p.is_deleted = True
    audit(s, c, "delete", "product", p.id, {"name": p.name_uz})
    await s.commit()
    return {"ok": True}


# --- admin: mijozlar
@router.get("/admin/customers")
async def a_customers(q: str = "", c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    stmt = (select(Customer, func.count(Order.id), func.coalesce(func.sum(case_spent()), 0), func.max(Order.created_at))
            .outerjoin(Order, Order.customer_tg == Customer.tg_id).group_by(Customer.tg_id)
            .order_by(Customer.created_at.desc()).limit(200))
    q = q.strip()
    if q:
        conds = [Customer.name.ilike(_like(q), escape="\\"), Customer.phone.ilike(_like(q), escape="\\")]
        if q.isdigit():
            conds.append(Customer.tg_id == int(q))
        stmt = stmt.where(or_(*conds))
    out = []
    for cu, n, spent, last in (await s.execute(stmt)).all():
        out.append({"tg_id": cu.tg_id, "name": cu.name, "phone": cu.phone, "address": cu.address, "lang": cu.lang,
                    "is_blocked": bool(cu.is_blocked), "created_at": iso(cu.created_at), "orders": int(n or 0),
                    "spent": int(spent or 0), "last_order": iso(last)})
    return out


class BlockIn(BaseModel):
    blocked: bool


@router.post("/admin/customers/{tg}/block")
async def a_customer_block(tg: int, b: BlockIn, c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    cu = await s.get(Customer, tg)
    if not cu:
        raise HTTPException(404, "customer_not_found")
    cu.is_blocked = b.blocked
    audit(s, c, "block" if b.blocked else "unblock", "customer", None, {"tg_id": tg})
    await s.commit()
    return {"is_blocked": cu.is_blocked}


class MsgIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


@router.post("/admin/customers/{tg}/message")
async def a_customer_msg(tg: int, b: MsgIn, c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    if not await s.get(Customer, tg):
        raise HTTPException(404, "customer_not_found")
    bots.spawn(bots.notify("user", tg, f"📣 {html.escape(b.text.strip())}"))
    audit(s, c, "message", "customer", None, {"tg_id": tg, "text": b.text[:200]})
    await s.commit()
    return {"ok": True}


async def _broadcast(ids: list[int], text: str):
    import asyncio
    for tg in ids:
        await bots.notify("user", tg, text)
        await asyncio.sleep(0.06)  # Telegram limitlariga tushmaslik uchun


@router.post("/admin/broadcast")
async def a_broadcast(b: MsgIn, c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    ids = [i for i in (await s.scalars(select(Customer.tg_id).where(Customer.is_blocked == False))).all()]  # noqa
    bots.spawn(_broadcast(ids, f"📣 {html.escape(b.text.strip())}"))
    audit(s, c, "broadcast", "customer", None, {"count": len(ids), "text": b.text[:200]})
    await s.commit()
    return {"count": len(ids)}


# --- admin: sharhlar
@router.get("/admin/image-check")
async def a_image_check(c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    """Rasmi yo'qolgan (serverda topilmaydigan) hamkor va mahsulotlar ro'yxati: ularni admin qayta yuklaydi."""
    from .upload import UPLOAD_DIR
    names = set((await s.scalars(select(Upload.name))).all())

    def ok(url: str) -> bool:
        if not url or not url.startswith("/static/uploads/"):
            return True  # rasm yo'q yoki tashqi (https) manzil: tekshirilmaydi
        n = url.rsplit("/", 1)[-1]
        return n in names or (UPLOAD_DIR / n).is_file()

    partners = (await s.scalars(select(Partner).order_by(Partner.id))).all()
    prods = (await s.scalars(select(Product).order_by(Product.id))).all()
    pname = {p.id: p.name for p in partners}
    missing = [{"type": "partner", "id": p.id, "name": p.name} for p in partners if not ok(p.image_url)]
    missing += [{"type": "product", "id": x.id, "name": x.name_uz, "partner_id": x.partner_id, "partner": pname.get(x.partner_id, "")}
                for x in prods if not ok(x.image_url)]
    return {"checked": sum(1 for p in partners if p.image_url) + sum(1 for x in prods if x.image_url), "missing": missing}


@router.get("/admin/reviews")
async def a_reviews(c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    rows = (await s.scalars(select(Order).where(Order.rating.is_not(None)).order_by(Order.id.desc()).limit(100))).all()
    return [{"order_id": o.id, "customer": o.customer_name, "partner": o.partner.name, "rating": o.rating,
             "review": o.review or "", "at": iso(o.created_at)} for o in rows]


# --- admin: o'chirish (faqat bog'liq buyurtmasi yo'qlar)
@router.delete("/admin/r/{res}/{rid}")
async def a_delete(res: str, rid: int, c: Ctx = Depends(auth("admin")), s: AsyncSession = Depends(get_session)):
    if res not in RES:
        raise HTTPException(404)
    model = RES[res][0]
    o = await s.get(model, rid)
    if not o:
        raise HTTPException(404)
    col = {"partners": Order.partner_id, "couriers": Order.courier_id, "zones": Order.zone_id}[res]
    if await s.scalar(select(Order.id).where(col == rid).limit(1)):
        raise HTTPException(409, "in_use")
    name = getattr(o, "name", "")
    try:
        if res in ("partners", "couriers"):
            await s.execute(delete(AuthToken).where(AuthToken.role == res[:-1], AuthToken.subject_id == rid))
        if res == "partners":
            await s.execute(delete(Product).where(Product.partner_id == rid))
        await s.delete(o)
        audit(s, c, "delete", res, rid, {"name": name})
        await s.commit()
    except IntegrityError as exc:
        await s.rollback()
        raise HTTPException(409, "in_use") from exc
    return {"ok": True}
