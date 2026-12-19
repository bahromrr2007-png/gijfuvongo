"""SQLite bazadagi barcha ma'lumotni PostgreSQL'ga ko'chiradi.

Ishlatish:
    python -m scripts.sqlite_to_postgres --sqlite ./gijduvon.db \
        --pg postgresql+asyncpg://gijduvon:PAROL@localhost:5432/gijduvon [--wipe]

Skript jadvallarni yaratadi, ma'lumotni tashqi kalit tartibida ko'chiradi,
ID ketma-ketliklarini (sequence) tiklaydi va qatorlar sonini solishtiradi.
Maqsad bazada ma'lumot bo'lsa, --wipe bermaguncha to'xtaydi.
"""
import argparse
import asyncio
import sys

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.db import Base, migrate_legacy_schema

# tashqi kalitlar tartibi bo'yicha
ORDER = ["customers", "partners", "couriers", "delivery_zones", "products", "orders",
         "order_items", "order_status_history", "audit_logs"]


def norm(url: str) -> str:
    for old in ("postgres://", "postgresql://"):
        if url.startswith(old):
            return "postgresql+asyncpg://" + url[len(old):]
    return url


async def main(sqlite_path: str, pg_url: str, wipe: bool) -> int:
    src = create_async_engine(f"sqlite+aiosqlite:///{sqlite_path}")
    dst = create_async_engine(norm(pg_url))
    tables = {t.name: t for t in Base.metadata.sorted_tables}
    assert set(ORDER) == set(tables), f"jadvallar ro'yxati mos emas: {set(tables) ^ set(ORDER)}"

    async with dst.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(migrate_legacy_schema)
        filled = [n for n in ORDER if (await conn.scalar(select(func.count()).select_from(tables[n]))) > 0]
        if filled and not wipe:
            print(f"XATO: maqsad bazada ma'lumot bor ({', '.join(filled)}). Tozalash uchun --wipe bering.")
            return 2
        if filled:
            await conn.execute(text("TRUNCATE " + ", ".join(reversed(ORDER)) + " RESTART IDENTITY CASCADE"))

    # SQLite'da eski ustunlar bo'lmasligi mumkin: faqat mavjud ustunlarni o'qiymiz
    async with src.connect() as s, dst.begin() as d:
        have = {r[0] for r in await s.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))}
        for name in ORDER:
            t = tables[name]
            if name not in have:
                print(f"  {name:22} -- SQLite'da yo'q, o'tkazib yuborildi")
                continue
            cols = {r[1] for r in await s.execute(text(f"PRAGMA table_info({name})"))}
            use = [c for c in t.columns if c.name in cols]
            rows = (await s.execute(select(*use))).mappings().all()
            if rows:
                for i in range(0, len(rows), 500):
                    await d.execute(t.insert(), [dict(r) for r in rows[i:i + 500]])
            print(f"  {name:22} {len(rows):6} qator ko'chirildi")
        # ID ketma-ketliklarini maksimal qiymatga moslash
        for name in ORDER:
            pk = [c for c in tables[name].primary_key.columns if c.autoincrement is not False and c.type.python_type is int
                  and name != "customers"]
            if not pk:
                continue
            col = pk[0].name
            await d.execute(text(
                f"SELECT setval(pg_get_serial_sequence('{name}', '{col}'), COALESCE((SELECT MAX({col}) FROM {name}), 0) + 1, false)"))

    # tekshiruv
    bad = 0
    async with src.connect() as s, dst.connect() as d:
        for name in ORDER:
            try:
                a = await s.scalar(text(f"SELECT COUNT(*) FROM {name}"))
            except Exception:
                a = 0
            b = await d.scalar(text(f"SELECT COUNT(*) FROM {name}"))
            flag = "OK " if a == b else "XATO"
            bad += a != b
            print(f"  [{flag}] {name:22} sqlite={a} postgres={b}")
    await src.dispose()
    await dst.dispose()
    print("Tayyor." if not bad else f"{bad} ta jadvalda farq bor!")
    return 1 if bad else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sqlite", default="./gijduvon.db")
    ap.add_argument("--pg", required=True)
    ap.add_argument("--wipe", action="store_true")
    a = ap.parse_args()
    sys.exit(asyncio.run(main(a.sqlite, a.pg, a.wipe)))
