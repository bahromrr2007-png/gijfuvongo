# G'ijduvon Go

G'ijduvon Go — uchta asosiy Telegram WebApp (mijoz, hamkor, admin) va kuryer panelidan iborat buyurtma yetkazish tizimi. Backend FastAPI, ma'lumotlar bazasi **PostgreSQL** (SQLAlchemy + asyncpg).

| Bot / panel | Kim uchun | Web sahifa |
|---|---|---|
| Mijoz | Buyurtma beruvchilar | `/app/user` |
| Hamkor | Restoran, market, dorixona operatorlari | `/app/partner` |
| Admin | Administratorlar | `/app/admin` |
| Kuryer | Yetkazib beruvchilar | `/app/courier` |

## Lokal ishga tushirish

1. Python 3.12 va ishlayotgan PostgreSQL (14+) kerak. Baza yarating: `createdb gijduvon`.
2. `cp .env.example .env` qilib, Telegram tokenlari, `WEBAPP_URL`, `ADMIN_IDS` va `DATABASE_URL` qiymatlarini kiriting.
3. `WEBAPP_URL` Telegram WebApp uchun ommaviy **HTTPS** manzil bo'lishi kerak. Lokal sinovda `cloudflared tunnel --url http://localhost:8000` yoki ngrok ishlatish mumkin.
4. `pip install -r requirements.txt`
5. `uvicorn app.main:app --host 0.0.0.0 --port 8000`

Ilova ishga tushganda jadvallar yaratiladi, avvalgi versiyalarda qo'shilgan profil/manzil/rasm/kuryer ustunlari uchun takror bajariladigan qo'shimcha migratsiya ishlaydi va botlar tokenlari mavjud bo'lsa ishga tushadi.

## Docker orqali ishga tushirish

1. `.env.example` faylini `.env` ga nusxalang.
2. `.env` ichidagi `POSTGRES_PASSWORD` qiymatini kuchli, URL-safe (harf/raqam) parolga almashtiring. `DATABASE_URL` Docker Compose tomonidan Postgres manziliga o'rnatiladi.
3. `docker compose up -d --build`

PostgreSQL tayyor bo'lmaguncha ilova konteyneri ishga tushmaydi. Ma'lumotlar bazasi va yuklangan rasmlar alohida Docker volume'larda saqlanadi.

## SQLite'dan PostgreSQL'ga ko'chirish

Eski `gijduvon.db` dagi ma'lumotlarni ko'chirish uchun (ilovani to'xtatib turing):

```bash
# Docker: bazani ko'taring, so'ng ko'chiring
docker compose up -d db
docker compose run --rm -v "$PWD/gijduvon.db:/srv/gijduvon.db" app \
  sh -c 'python -m scripts.sqlite_to_postgres --sqlite /srv/gijduvon.db --pg "$DATABASE_URL"'
# Docker'siz
python -m scripts.sqlite_to_postgres --sqlite ./gijduvon.db --pg postgresql://gijduvon:PAROL@localhost:5432/gijduvon
```

Skript jadvallarni yaratadi, ma'lumotni tashqi kalit tartibida ko'chiradi, ID ketma-ketliklarini tiklaydi va qatorlar sonini solishtiradi. Maqsad bazada ma'lumot bo'lsa to'xtaydi; qayta ko'chirish uchun `--wipe` bering. Eski `web/uploads` papkasidagi rasmlar bazaga ko'chmaydi (yangi yuklanganlar bazada saqlanadi), ularni alohida nusxalang.

## Zaxira nusxa

```bash
docker compose exec db pg_dump -U gijduvon gijduvon | gzip > backup_$(date +%F).sql.gz
gunzip -c backup_2026-01-01.sql.gz | docker compose exec -T db psql -U gijduvon gijduvon   # tiklash
```

## Birinchi sozlash

1. Admin botga `/id` yuboring va qaytgan Telegram ID'ni `.env` dagi `ADMIN_IDS` ga kiriting. Bir nechta ID vergul bilan ajratiladi.
2. Admin paneldagi **Hamkorlar** bo'limida hamkor qo'shing; operator ID'sini hamkor botdagi `/id` orqali oling.
3. Admin paneldagi **Kuryerlar** bo'limida kuryer qo'shing; Telegram ID'sini kuryer botdagi `/id` orqali kiriting.
4. Hamkor botidan mahsulotlar va menyuni sozlang. Admin panelda tarif zonalarini yarating.

## Karta bilan onlayn to'lov (HamyonAPI)

1. HamyonAPI panelidan `shop_id` va `shop_key` oling, `.env` ga `HAMYON_SHOP_ID`, `HAMYON_SHOP_KEY` yozing (kalitni hech qayerga yubormang). Ular bo'sh bo'lsa karta to'lovi o'chiq.
2. HamyonAPI do'kon sozlamalarida callback manzillarini kiriting (ommaviy HTTPS):
   - `prepare_url` = `https://DOMEN/api/v1/hamyon/prepare`
   - `complete_url` = `https://DOMEN/api/v1/hamyon/complete`
3. Jonli ishga tushirishdan oldin `docker compose run --rm app python -m scripts.hamyon_probe` bilan haqiqiy javob formatini tekshiring va kichik summa bilan sinab ko'ring.

Mijoz karta raqami va aniq summani ko'radi, o'tkazadi, to'lov avtomatik tekshiriladi va buyurtma hamkorga ketadi. To'lov kelmasa buyurtma muddati o'tgach bekor bo'ladi. Karta bilan to'langan buyurtmani bekor qilish/qaytarish hozircha qo'lda (HamyonAPI orqali pul qaytarish integratsiyasi yo'q). Testlar: `pytest -q tests`.

## Buyurtma jarayoni

`NEW → ACCEPTED → PREPARING → READY_FOR_PICKUP → COURIER_ASSIGNED → PICKED_UP → DELIVERED`.
Qo'shimcha yakuniy holatlar: `REJECTED`, `CANCELLED`, `DELIVERY_FAILED`, `REFUNDED`. Karta bilan onlayn to'lovda buyurtma `AWAITING_PAYMENT` bilan boshlanadi: to'lov tasdiqlansa `NEW`, bo'lmasa `PAYMENT_EXPIRED`. Ruxsat etilgan o'tishlar `app/services.py` da belgilanadi va har bir o'zgarish `order_status_history` jadvaliga yoziladi.

## Profil va fayllar

Mijoz profili ism, telefon, manzil va GPS koordinatalarini saqlaydi. Buyurtma paytidagi manzil ham profilning keyingi buyurtmalar uchun standart manzili sifatida yangilanadi. Rasmlar PNG, JPEG yoki WebP formatida, 5 MB gacha qabul qilinadi va bazada (`uploads` jadvali) saqlanadi, shuning uchun hosting qayta ishga tushsa ham yo'qolmaydi.

## Xavfsizlik eslatmalari

- Telegram `initData` imzosi har bir API so'rovida tegishli bot tokeni bilan tekshiriladi.
- Mijoz ilovasi faqat botda telefon raqami (kontakt ulashish orqali) tasdiqlangandan keyin ishlaydi.
- Admin panelga faqat `ADMIN_IDS` ro'yxatidagi ID'lar kira oladi.
- Hamkor faqat o'z buyurtmalari va mahsulotlarini ko'radi; mijozning telefoni va aniq manzili hamkorga uzatilmaydi.
- Narx backendda qayta hisoblanadi; `Idempotency-Key` takroriy buyurtmalarni kamaytiradi.
- `DEV_MODE=1` faqat lokal sinov uchun va faqat to'g'ridan-to'g'ri loopback so'rovlarda ishlaydi (tunnel/proksi orqali kelganda rad etiladi); productionda baribir `0` qoldiring.
- Proksi ortida bo'lsangiz `.env` da `TRUST_PROXY=1` qiling, aks holda `0` qoldiring.
- API hujjatlari (`/docs`, `/openapi.json`) o'chirilgan; so'rov hajmi 8 MB bilan cheklangan; CSP va boshqa xavfsizlik sarlavhalari qo'shilgan.
- Login: IP, (IP+login) va login bo'yicha urinishlar cheklanadi; hisob boshiga ko'pi bilan 10 ta qurilma tokeni saqlanadi.
- Buyurtma: 10 daqiqada 5 tadan va 3 tadan ortiq kutilayotgan buyurtma rad etiladi; km tarifli zonada GPS majburiy.
- Mahalliy API/Docker portini internetga to'g'ridan-to'g'ri ochmang: HTTPS proksi orqali foydalaning (`APP_BIND=127.0.0.1`).
- HTTPS, tokenlar va DB parolini deploymentdan oldin sozlang. Avtomatik kuryer taqsimoti va jonli GPS kuzatuvi bu MVP tarkibiga kirmaydi.

## Mijoz ilovasi dizayni

Mijoz WebApp (`/app/user`) mobil-first dizaynda ishlaydi: hamkorlarning katta rasmli kartalari, qidiruv, tur bo'yicha filtrlar, sevimlilar, kategoriya navigatsiyasi, ikki ustunli mahsulot kartalari va savatga tezkor qo'shish mavjud. Hamkor va mahsulot rasmlari admin/hamkor panelidan yuklanadi; rasm biriktirilmagan bo'lsa, ilova vizual placeholder ko'rsatadi. Reyting va chegirma foizi backend ma'lumotlarida mavjud bo'lmagani sababli mijoz interfeysi ularni soxta qiymat sifatida ko'rsatmaydi.
