"""HamyonAPI haqiqiy javobini ko'rsatadi (shop_key yashiriladi). Jonli ishga tushirishdan oldin bir marta ishga tushiring:

    python -m scripts.hamyon_probe            # 1000 so'mlik sinov to'lovi ochadi va holatini so'raydi

Kutilmagan javob kalitlari chiqsa, app/hamyon.py dagi `_pick(...)` ro'yxatlarini moslang.
"""
import asyncio
import json
import time

import aiohttp

from app import config as C


def redact(text: str) -> str:
    return text.replace(C.HAMYON_SHOP_KEY, "***") if C.HAMYON_SHOP_KEY else text


async def main():
    if not (C.HAMYON_SHOP_ID and C.HAMYON_SHOP_KEY):
        raise SystemExit("HAMYON_SHOP_ID va HAMYON_SHOP_KEY ni .env ga kiriting")
    base = C.HAMYON_BASE_URL
    auth = {"shop_id": C.HAMYON_SHOP_ID, "shop_key": C.HAMYON_SHOP_KEY}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as http:
        r = await http.post(f"{base}/payment/create", data={**auth, "amount": 1000, "order_id": f"probe-{int(time.time())}"})
        text = await r.text()
        print("CREATE", r.status, redact(text))
        try:
            pid = (lambda d: d.get("payment_id") or d.get("id") or (d.get("data") or {}).get("payment_id"))(json.loads(text))
        except Exception:
            pid = None
        if pid:
            r = await http.get(f"{base}/payment/status", params={**auth, "payment_id": pid})
            print("STATUS", r.status, redact(await r.text()))
        else:
            print("payment_id topilmadi: javob kalitlarini yuqoridan tekshiring")


asyncio.run(main())
