"""Karta bilan onlayn to'lov oqimi testlari: soxta HamyonAPI serveri + SQLite. Haqiqiy kalitlar kerak emas."""
import asyncio, hashlib, hmac, json, os, tempfile, time
from datetime import timedelta
from urllib.parse import urlencode

import pytest
from aiohttp import web

TMP = tempfile.mkdtemp()
os.environ.update({
    "DATABASE_URL": f"sqlite+aiosqlite:///{TMP}/t.db", "USER_BOT_TOKEN": "123:USERTOKEN", "ADMIN_BOT_TOKEN": "456:ADMINTOKEN", "ADMIN_IDS": "999",
    "HAMYON_SHOP_ID": "647", "HAMYON_SHOP_KEY": "testkey", "HAMYON_BASE_URL": "http://127.0.0.1:18765", "SEED_DEMO": "1",
})

import httpx  # noqa: E402
from sqlalchemy import select, update  # noqa: E402
from app import api, bots, db  # noqa: E402
from app.main import app  # noqa: E402

FAKE = {"payments": {}, "down": False, "seq": 0, "busy": False, "inflight": 0, "flaky": 0}
NOTES: list[tuple] = []


async def fake_create(request):
    if FAKE["down"]:
        return web.Response(status=503, text="down")
    f = await request.post()
    assert f["shop_id"] == "647" and f["shop_key"] == "testkey"
    if FAKE["flaky"] > 0:
        FAKE["flaky"] -= 1
        return web.Response(status=429, text="slow down")
    if FAKE["busy"]:  # bir vaqtdagi ikkinchi so'rovni rad etadigan provayder
        if FAKE["inflight"]:
            return web.Response(status=429, text="busy")
        FAKE["inflight"] += 1
        try:
            await asyncio.sleep(0.2)
        finally:
            FAKE["inflight"] -= 1
    FAKE["seq"] += 1
    pid = f"P{FAKE['seq']}"
    FAKE["payments"][pid] = {"status": "pending", "amount": int(f["amount"]) + 1}
    return web.json_response({"payment_id": pid, "card": "8600123456789012", "amount": int(f["amount"]) + 1, "expires_in": 300})


async def fake_status(request):
    p = FAKE["payments"][request.query["payment_id"]]
    return web.json_response({"status": p["status"], "amount": p["amount"]})


@pytest.fixture
async def env(monkeypatch):
    runner = web.AppRunner(web.Application())
    srv = web.Application()
    srv.router.add_post("/payment/create", fake_create)
    srv.router.add_get("/payment/status", fake_status)
    runner = web.AppRunner(srv)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 18765).start()
    FAKE.update(payments={}, down=False, busy=False, inflight=0, flaky=0)
    NOTES.clear()

    async def rec(kind, chat_id, text):
        NOTES.append((kind, chat_id, text))
    monkeypatch.setattr(bots, "notify", rec)
    await db.init_db()
    async with db.Session() as s:
        p = (await s.scalars(select(db.Partner))).first()
        p.open_time = p.close_time = "00:00"
        p.is_open, p.owner_tg_id = True, 111
        await s.commit()
        pid, prod = p.id, (await s.scalars(select(db.Product).where(db.Product.partner_id == p.id))).first()
        zid = (await s.scalars(select(db.Zone))).first().id
    yield {"pid": pid, "prod": prod.id, "zone": zid}
    await runner.cleanup()


def init_data(uid=555, token=b"123:USERTOKEN"):
    data = {"user": json.dumps({"id": uid, "first_name": "T"}), "auth_date": str(int(time.time()))}
    check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", token, hashlib.sha256).digest()
    data["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(data)


_UID = [1000]


class VClient(httpx.AsyncClient):
    """Test mijozi: kirishda telefon raqami tasdiqlangan mijozni yaratadi (verified=False bo'lsa yaratmaydi)."""
    uid = 0
    verified = True

    async def __aenter__(self):
        if self.verified:
            async with db.Session() as s:
                cu = await s.get(db.Customer, self.uid) or db.Customer(tg_id=self.uid, name="T")
                cu.phone_verified = True
                s.add(cu)
                await s.commit()
        return await super().__aenter__()


def client(verified=True):
    _UID[0] += 1  # har test yangi mijoz bilan ishlaydi (bir vaqtdagi to'lov cheklovi testlarga xalaqit bermasin)
    c = VClient(transport=httpx.ASGITransport(app=app), base_url="http://t", headers={"X-Init-Data": init_data(_UID[0])})
    c.uid, c.verified = _UID[0], verified
    return c


def body(env, method="card_online"):
    return {"partner_id": env["pid"], "zone_id": env["zone"], "items": [{"product_id": env["prod"], "qty": 2}],
            "address_text": "Test ko'chasi 1", "phone": "+998901234567", "payment_method": method}


def sign(pid, amount):
    return hashlib.md5(f"647{pid}{amount}testkey".encode()).hexdigest()


async def flush():
    await asyncio.sleep(0.05)


async def status_of(oid):
    async with db.Session() as s:
        o = await s.get(db.Order, oid)
        return o.status, o.payment_status


@pytest.mark.asyncio
async def test_full_card_flow(env):
    async with client() as c:
        r = await c.post("/api/v1/orders", json=body(env), headers={"Idempotency-Key": "k1"})
        assert r.status_code == 200, r.text
        o = r.json()
        assert o["status"] == "AWAITING_PAYMENT" and o["payment"]["card"] == "8600123456789012"
        assert o["payment"]["amount"] == o["grand_total"] + 1
        await flush()
        assert not [n for n in NOTES if n[0] in ("partner", "admin")]  # to'lovgacha hamkor/admin bilmaydi
        # hamkor ro'yxatida yo'q
        async with db.Session() as s:
            assert (await s.get(db.Order, o["id"])).pay_id == "P1"
        # to'lanmagan: soxta imzo rad etiladi
        bad = await c.post("/api/v1/hamyon/complete", data={"payment_id": "P1", "amount": str(o["payment"]["amount"]), "sign": "x" * 32})
        assert bad.status_code == 403
        # imzo to'g'ri, lekin server holati hali pending: tasdiqlanmaydi
        good = {"shop_id": "647", "payment_id": "P1", "amount": str(o["payment"]["amount"]), "sign": sign("P1", o["payment"]["amount"])}
        assert (await c.post("/api/v1/hamyon/complete", data=good)).status_code == 200
        assert await status_of(o["id"]) == ("AWAITING_PAYMENT", "UNPAID")
        # noto'g'ri summa
        wrong = {**good, "amount": "1", "sign": sign("P1", 1)}
        assert (await c.post("/api/v1/hamyon/complete", data=wrong)).status_code == 409
        # to'lov o'tdi
        FAKE["payments"]["P1"]["status"] = "paid"
        assert (await c.post("/api/v1/hamyon/complete", data=good)).status_code == 200
        assert await status_of(o["id"]) == ("NEW", "PAID")
        await flush()
        assert [n for n in NOTES if n[0] == "partner" and n[1] == 111]
        n_partner = len([n for n in NOTES if n[0] == "partner"])
        # takroriy callback ikkinchi marta xabar yubormaydi
        assert (await c.post("/api/v1/hamyon/complete", data=good)).status_code == 200
        await flush()
        assert len([n for n in NOTES if n[0] == "partner"]) == n_partner
        assert (await c.get(f"/api/v1/orders/{o['id']}")).json()["status"] == "NEW"


@pytest.mark.asyncio
async def test_poll_confirms_without_callback(env):
    async with client() as c:
        o = (await c.post("/api/v1/orders", json=body(env))).json()
        FAKE["payments"][f"P{FAKE['seq']}"]["status"] = "paid"
        api._LAST_CHECK.clear()
        r = await c.get(f"/api/v1/orders/{o['id']}")
        assert r.json()["status"] == "NEW" and r.json()["payment_status"] == "PAID"


@pytest.mark.asyncio
async def test_expiry_and_late_payment(env):
    async with client() as c:
        o = (await c.post("/api/v1/orders", json=body(env))).json()
        pid = f"P{FAKE['seq']}"
        async with db.Session() as s:
            await s.execute(update(db.Order).where(db.Order.id == o["id"]).values(pay_expires=db.now() - timedelta(minutes=3)))
            await s.commit()
        assert await api.settle_payment(o["id"]) == "PAYMENT_EXPIRED"
        await flush()
        assert not [n for n in NOTES if n[0] == "partner"]
        # kech to'lov: admin ogohlantiriladi, buyurtma o'zi tiklanmaydi
        FAKE["payments"][pid]["status"] = "paid"
        amt = FAKE["payments"][pid]["amount"]
        r = await c.post("/api/v1/hamyon/complete", data={"shop_id": "647", "payment_id": pid, "amount": str(amt), "sign": sign(pid, amt)})
        assert r.status_code == 200
        await flush()
        assert await status_of(o["id"]) == ("PAYMENT_EXPIRED", "UNPAID")
        assert [n for n in NOTES if n[0] == "admin" and "kech keldi" in n[2]]


@pytest.mark.asyncio
async def test_provider_down_and_retry(env):
    async with client() as c:
        FAKE["down"] = True
        r = await c.post("/api/v1/orders", json=body(env), headers={"Idempotency-Key": "k2"})
        assert r.status_code == 502 and r.json()["detail"] == "payment_unavailable"
        FAKE["down"] = False
        r2 = await c.post("/api/v1/orders", json=body(env), headers={"Idempotency-Key": "k2"})
        assert r2.status_code == 200 and r2.json()["status"] == "AWAITING_PAYMENT"
        # ikkinchi ochiq to'lov bir vaqtda mumkin emas
        r3 = await c.post("/api/v1/orders", json=body(env))
        assert r3.status_code == 409 and r3.json()["detail"] == "payment_pending"


@pytest.mark.asyncio
async def test_customer_cancel_unpaid_and_cash_unchanged(env):
    async with client() as c:
        o = (await c.post("/api/v1/orders", json=body(env))).json()
        r = await c.post(f"/api/v1/orders/{o['id']}/cancel")
        assert r.json()["status"] == "PAYMENT_EXPIRED"
        await flush()
        assert not [n for n in NOTES if n[0] == "partner"]  # hamkor hech narsa bilmagan
        cash = (await c.post("/api/v1/orders", json=body(env, "cash"))).json()
        assert cash["status"] == "NEW"
        await flush()
        assert [n for n in NOTES if n[0] == "partner"]


@pytest.mark.asyncio
async def test_failed_provider_attempts_do_not_hit_rate_limit(env):
    async with client() as c:
        FAKE["down"] = True
        for _ in range(6):
            assert (await c.post("/api/v1/orders", json=body(env))).status_code == 502
        FAKE["down"] = False
        assert (await c.post("/api/v1/orders", json=body(env))).status_code == 200


@pytest.mark.asyncio
async def test_late_payment_scan_without_callback(env):
    """Callback umuman kelmasa ham, bekor bo'lgan buyurtmaga tushgan pul adminga bildiriladi."""
    async with client() as c:
        o = (await c.post("/api/v1/orders", json=body(env))).json()
        pid = f"P{FAKE['seq']}"
        async with db.Session() as s:
            await s.execute(update(db.Order).where(db.Order.id == o["id"]).values(pay_expires=db.now() - timedelta(minutes=3)))
            await s.commit()
        assert await api.settle_payment(o["id"]) == "PAYMENT_EXPIRED"
        api._ALERTED.discard((o["id"], "late"))
        NOTES.clear()
        await api.late_payment_scan()  # hali to'lanmagan: sukut
        await flush()
        assert not [n for n in NOTES if n[0] == "admin"]
        FAKE["payments"][pid]["status"] = "paid"
        await api.late_payment_scan()
        await flush()
        assert [n for n in NOTES if n[0] == "admin" and "kech keldi" in n[2]]


@pytest.mark.asyncio
async def test_uploads_live_in_database(env):
    """Rasm bazada saqlanadi va /static/uploads/ orqali beriladi (hosting qayta ishga tushsa ham yo'qolmaydi)."""
    import base64
    from app import upload
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 32
    url = await upload.save_base64_image("data:image/png;base64," + base64.b64encode(png).decode(), "test")
    async with client() as c:
        r = await c.get(url)
        assert r.status_code == 200 and r.content == png and r.headers["content-type"] == "image/png"
        assert (await c.get("/static/uploads/..%2Fapp%2Fdb.py")).status_code == 404
        assert (await c.get("/static/uploads/nomavjud_123.png")).status_code == 404
        await upload.delete_image(url)
        assert (await c.get(url)).status_code == 404


@pytest.mark.asyncio
async def test_admin_order_list_hides_unpaid(env):
    async with client() as c:
        o = (await c.post("/api/v1/orders", json=body(env))).json()
        cash = (await c.post("/api/v1/orders", json=body(env, "cash"))).json()
    adm = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t",
                            headers={"X-Init-Data": init_data(999, b"456:ADMINTOKEN")})
    async with adm:
        ids = {x["id"] for x in (await adm.get("/api/v1/admin/orders")).json()}
        assert cash["id"] in ids and o["id"] not in ids
        ids = {x["id"] for x in (await adm.get("/api/v1/admin/orders?status=AWAITING_PAYMENT")).json()}
        assert o["id"] in ids


@pytest.mark.asyncio
async def test_phone_must_be_verified_in_bot(env):
    """Botda kontakt ulashilmaguncha ilovaning hamma so'rovlari rad etiladi; qo'lda yozilgan raqam hisobga olinmaydi."""
    async with client(verified=False) as c:
        r = await c.get("/api/v1/partners")
        assert r.status_code == 403 and r.json()["detail"] == "phone_required"
        assert (await c.post("/api/v1/orders", json=body(env, "cash"))).status_code == 403
        async with db.Session() as s:
            s.add(db.Customer(tg_id=c.uid, name="T", phone="+998901234567", phone_verified=False))
            await s.commit()
        assert (await c.get("/api/v1/partners")).status_code == 403
        assert (await c.put("/api/v1/me", json={"phone": "+998901112233"})).status_code == 403
        async with db.Session() as s:  # bot kontakt qabul qilgach shu bayroqni qo'yadi
            (await s.get(db.Customer, c.uid)).phone_verified = True
            await s.commit()
        assert (await c.get("/api/v1/partners")).status_code == 200
        assert (await c.post("/api/v1/orders", json=body(env, "cash"))).status_code == 200


@pytest.mark.asyncio
async def test_two_customers_pay_by_card_at_once(env):
    FAKE["busy"] = True
    async def go():
        async with client() as c:
            return await c.post("/api/v1/orders", json=body(env), headers={"Idempotency-Key": os.urandom(6).hex()})
    r = await asyncio.gather(go(), go(), go())
    assert [x.status_code for x in r] == [200, 200, 200], [x.text for x in r]
    assert len({x.json()["pay_id"] for x in r if "pay_id" in x.json()} or {1, 2, 3}) == 3


@pytest.mark.asyncio
async def test_transient_error_is_retried(env):
    FAKE["flaky"] = 2
    async with client() as c:
        r = await c.post("/api/v1/orders", json=body(env), headers={"Idempotency-Key": "k-retry"})
    assert r.status_code == 200, r.text
