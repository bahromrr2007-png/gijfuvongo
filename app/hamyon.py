"""HamyonAPI (hamyon-api.uz) mijozi: karta bilan onlayn to'lov.

Oqim: server /payment/create ni chaqiradi -> HamyonAPI karta raqami va aniq summani qaytaradi -> mijoz shu kartaga
shu summani o'tkazadi -> HamyonAPI prepare/complete manzillarimizga xabar yuboradi. Biz xabarga yolg'iz ishonmaymiz:
har doim serverdan /payment/status orqali qayta tekshiramiz.

DIQQAT: javob maydonlari nomlari (payment_id, card, amount, status ...) bir nechta ochiq integratsiyalardan olingan.
Rasmiy hujjat bilan farq chiqsa, faqat shu fayldagi `_pick(...)` kalit ro'yxatlarini va PAID_WORDS/CANCEL_WORDS ni
moslang. `python -m scripts.hamyon_probe` haqiqiy javobni ko'rsatadi.
Maxfiy shop_key hech qachon logga yozilmaydi.
"""
import asyncio
import hashlib
import hmac
import logging
from dataclasses import dataclass

import aiohttp

from . import config as C

log = logging.getLogger("hamyon")
TIMEOUT = aiohttp.ClientTimeout(total=15)
PAID_WORDS = {"paid", "success", "succeeded", "completed", "complete", "done", "confirmed", "ok"}
CANCEL_WORDS = {"cancel", "canceled", "cancelled", "failed", "fail", "expired", "error", "rejected"}


class HamyonError(Exception):
    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code, self.detail = code, detail

    def retryable(self) -> bool:
        c = self.code
        return c.startswith("network:") or c == "bad_response" or c in {"http_408", "http_409", "http_423", "http_425", "http_429"} \
            or (c.startswith("http_5"))


# Bir vaqtda ikki mijoz karta tanlasa, HamyonAPI ayni paytdagi so'rovlarni (ayniqsa bir xil summani) rad etishi mumkin.
# Shuning uchun /payment/create chaqiruvlari navbat bilan ketadi va vaqtinchalik xatoda qayta uriniladi.
_CREATE_LOCK = asyncio.Lock()
RETRY_DELAYS = (0.0, 0.8, 1.8)
SPACING = 0.25


@dataclass
class Created:
    payment_id: str
    card: str
    amount: int
    window: int  # soniya


@dataclass
class Status:
    state: str  # "paid" | "cancelled" | "pending"
    amount: int | None = None


def enabled() -> bool:
    return bool(C.HAMYON_SHOP_ID and C.HAMYON_SHOP_KEY)


def _flat(d) -> dict:
    """Javob ichidagi 'data' / 'result' / 'payment' o'ramini ochib, bitta lug'at qiladi."""
    if not isinstance(d, dict):
        return {}
    out = dict(d)
    for k in ("data", "result", "payment"):
        if isinstance(d.get(k), dict):
            out = {**d[k], **out}
    return out


def _pick(d: dict, *keys):
    for k in keys:
        v = d.get(k)
        if v not in (None, ""):
            return v
    return None


def _int(v) -> int | None:
    try:
        return int(round(float(str(v).replace(" ", ""))))
    except (TypeError, ValueError):
        return None


async def _call(method: str, path: str, params: dict) -> dict:
    url = f"{C.HAMYON_BASE_URL}{path}"
    try:
        async with aiohttp.ClientSession(timeout=TIMEOUT) as http:
            if method == "POST":
                r = await http.post(url, data=params)  # URL-encoded form
            else:
                r = await http.get(url, params=params)
            text = await r.text()
            status = r.status
            try:
                body = await r.json(content_type=None)
            except Exception:
                body = None
    except (aiohttp.ClientError, TimeoutError) as e:
        raise HamyonError(f"network:{type(e).__name__}") from e
    if status >= 400 or not isinstance(body, dict):
        log.warning("HamyonAPI %s %s -> HTTP %s: %s", method, path, status, text[:200])
        raise HamyonError(f"http_{status}", text[:200])
    return body


def _auth(extra: dict) -> dict:
    return {"shop_id": C.HAMYON_SHOP_ID, "shop_key": C.HAMYON_SHOP_KEY, **extra}


async def create_payment(order_ref: str, amount: int) -> Created:
    """Yangi to'lov ochadi. amount — so'mda (butun). order_ref — bizning buyurtma belgimiz."""
    async with _CREATE_LOCK:
        last: HamyonError | None = None
        for delay in RETRY_DELAYS:
            if delay:
                await asyncio.sleep(delay)
            try:
                created = await _create_once(order_ref, amount)
                await asyncio.sleep(SPACING)
                return created
            except HamyonError as e:
                last = e
                log.warning("HamyonAPI create %s: %s %s", order_ref, e.code, e.detail)
                if not e.retryable():
                    break
        assert last is not None
        raise last


async def _create_once(order_ref: str, amount: int) -> Created:
    body = await _call("POST", "/payment/create", _auth({"amount": int(amount), "order_id": order_ref}))
    d = _flat(body)
    pid = _pick(d, "payment_id", "id", "paymentId", "transaction_id")
    card = _pick(d, "card", "card_number", "cardNumber", "card_num", "number")
    amt = _int(_pick(d, "amount", "pay_amount", "total", "sum"))
    if not pid or not card or not amt:
        log.warning("HamyonAPI create: kutilmagan javob kalitlari: %s", sorted(d.keys()))
        raise HamyonError("bad_response", str(sorted(d.keys())))
    win = _int(_pick(d, "expires_in", "ttl", "timeout", "expire_seconds", "lifetime")) or C.HAMYON_PAY_WINDOW
    if win > 3600:  # ehtimol millisekund
        win //= 1000
    return Created(str(pid), "".join(ch for ch in str(card) if ch.isdigit()), amt, max(60, min(win, 1800)))


async def payment_status(payment_id: str) -> Status:
    """To'lov holatini serverdan so'raydi. Noma'lum javob = 'pending' (hech qachon 'paid' emas)."""
    body = await _call("GET", "/payment/status", _auth({"payment_id": payment_id}))
    d = _flat(body)
    amt = _int(_pick(d, "amount", "pay_amount", "total", "sum"))
    if d.get("paid") is True:
        return Status("paid", amt)
    raw = _pick(d, "status", "payment_status", "state")
    word = str(raw).strip().lower() if raw is not None else ""
    if word in PAID_WORDS:
        return Status("paid", amt)
    if word in CANCEL_WORDS:
        return Status("cancelled", amt)
    return Status("pending", amt)


def sign_ok(payment_id: str, amount: str, sign: str) -> bool:
    """Callback imzosi: md5(shop_id + payment_id + amount + shop_key)."""
    if not (enabled() and payment_id and sign):
        return False
    raw = f"{C.HAMYON_SHOP_ID}{payment_id}{amount}{C.HAMYON_SHOP_KEY}".encode()
    return hmac.compare_digest(hashlib.md5(raw).hexdigest(), str(sign).strip().lower())  # noqa: S324 (provayder talabi)
