import hashlib, hmac, json, os, secrets, time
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


# ---- login / parol (hamkor va kuryer paneli)
PBKDF2_ITER = 200_000


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITER)
    return f"pbkdf2${PBKDF2_ITER}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    try:
        _, it, salt, dk = (stored or "").split("$")
        calc = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(calc.hex(), dk)
    except Exception:
        hashlib.pbkdf2_hmac("sha256", password.encode(), b"x" * 16, PBKDF2_ITER)  # vaqt bo'yicha farqni yashirish
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
