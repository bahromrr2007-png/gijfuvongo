import hashlib, hmac, json, time
from urllib.parse import parse_qsl


def validate_init_data(init_data: str, bot_token: str, max_age: int = 86400) -> dict:
    """Telegram WebApp initData imzosini tekshiradi va foydalanuvchini qaytaradi."""
    if not init_data or not bot_token:
        raise ValueError("empty")
    data = dict(parse_qsl(init_data, keep_blank_values=True))
    got = data.pop("hash", None)
    if not got:
        raise ValueError("no_hash")
    check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    calc = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc, got):
        raise ValueError("bad_hash")
    auth_date = int(data.get("auth_date", "0"))
    current_time = time.time()
    if auth_date <= 0 or current_time - auth_date > max_age or auth_date > current_time + 30:
        raise ValueError("expired")
    return json.loads(data["user"])
