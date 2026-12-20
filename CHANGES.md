# O'zgarishlar va tuzatishlar


## v13 — Bir vaqtda ikki kishi karta bilan to'lasa
- `hamyon.create_payment`: so'rovlar navbat bilan (lock) ketadi, orasida 0.25 s; vaqtinchalik xatoda (tarmoq, 408/409/423/425/429/5xx, noto'g'ri javob) 3 martagacha qayta uriniladi.
- Xato tafsiloti (`HamyonError.detail`) logga yoziladi; to'lov ochilmasa adminga sababi bilan xabar boradi (5 daqiqada 1 ta).
- Testlar: 3 ta bir vaqtdagi to'lov, vaqtinchalik 429 qayta urinish.

## v12: rasmlarni tekshirish

- Admin → Sozlama → "Rasmlarni tekshirish": serverda topilmaydigan (hosting qayta ishga tushganda o'chib ketgan eski) hamkor va mahsulot rasmlarini ro'yxatlaydi, bosilsa tegishli bo'limga o'tadi, rasmni qayta yuklash mumkin. `GET /admin/image-check`.

## v11: rasm yuklash tuzatildi

- Rasm endi yuklashdan oldin brauzerda avtomatik kichraytiriladi (eng uzun tomon 1280 px, JPEG): telefon rasmlari (3-12 MB) avval "5 MB dan oshmasligi kerak" xatosi bilan rad etilardi. Endi 40 MB gacha rasm tanlash mumkin, serverga ~200-500 KB ketadi.
- EXIF yo'nalishi hisobga olinadi (telefonda tik olingan rasm yonboshlab qolmaydi), shaffof PNG oq fonga qo'yiladi.
- Fayl tanlagich `image/*` ga o'tdi (Android Telegram'da galereya to'liq ochiladi). Tanlanganda aylanma indikator ko'rinadi; ochilmaydigan fayl (masalan HEIC) uchun aniq xabar chiqadi. Cache-busting: `common.js?v=41`.

## v10: umumiy kod tekshiruvi va tuzatishlar

- **Rasmlar endi bazada saqlanadi** (`uploads` jadvali) va `/static/uploads/...` orqali beriladi. Render kabi hosting'larda fayl tizimi har deploy/qayta ishga tushishda tozalanadi, shuning uchun mahsulot rasmlari 404 qaytarardi. Eski diskdagi rasmlar ham ishlashda davom etadi. Yangi jadval ilova ishga tushganda avtomatik yaratiladi. Eslatma: avval yo'qolgan rasmlarni admin paneldan qayta yuklash kerak.
- **Kech kelgan to'lov callback'siz ham topiladi:** `payment_watcher` har ~2 daqiqada oxirgi 45 daqiqadagi bekor bo'lgan (`PAYMENT_EXPIRED`) buyurtmalarni HamyonAPI'dan tekshiradi va pul tushgan bo'lsa adminga xabar beradi (avval faqat callback kelganda).
- **Mijoz ilovasi:** buyurtma sahifasi va buyurtmalar ro'yxati Telegram'ga (yoki bank ilovasidan) qaytganda darhol yangilanadi; avval taymer to'xtab qolgani uchun eski holat ko'rinib turardi.
- **Admin:** "Hammasi" ro'yxatida to'lanmagan onlayn buyurtmalar (`AWAITING_PAYMENT`, `PAYMENT_EXPIRED`) ko'rinmaydi (README'dagi qoidaga mos). Kerak bo'lsa holat filtri bilan alohida so'raladi.
- **Botlar:** polling xato bilan to'xtasa, 5 soniyadan so'ng qayta ishga tushadi; noto'g'ri token aniq logga yoziladi va qayta urinish takrorlanmaydi.
- **Telefon raqami botda tasdiqlanishi shart:** mijoz botda `/start` bosgach faqat "Raqamni tasdiqlash" (kontakt ulashish) tugmasini ko'radi, ilovani ochish tugmasi raqam tasdiqlangandan keyingina chiqadi. Server ham tekshiradi (`customers.phone_verified`): tasdiqlanmagan mijozning barcha so'rovlari `403 phone_required` bilan rad etiladi (menyu tugmasi orqali ochilsa ham), ilovada esa "Botga qaytib /start bosing" ekrani chiqadi. Qo'lda yozilgan raqam hisobga olinmaydi, faqat o'z kontaktini ulashgan raqam. Eslatma: mavjud mijozlardan ham bir marta raqamni tasdiqlash so'raladi. Yangi ustun avtomatik qo'shiladi. Cache-busting: `common.js?v=40`.
- **Matn xatosi:** parol xabarida "kamida 6 ta belgi" deyilgan, aslida server 8–64 belgini talab qiladi: to'g'rilandi.
- Ishlatilmagan import olib tashlandi; yangi testlar qo'shildi (kech to'lovni skanerlash, rasmlar bazadan berilishi, admin ro'yxati). Cache-busting: `common.js?v=39`.

## v9: karta bilan onlayn to'lov (HamyonAPI)

- **Yangi to'lov turi `card_online`:** mijoz checkout'da "Naqd" yoki "Karta bilan onlayn" tanlaydi. Karta tanlansa buyurtma `AWAITING_PAYMENT` holatida yaratiladi, ilova karta raqami, **aniq summa** va taymerni ko'rsatadi. HamyonAPI band summa uchun 1-100 so'm qo'shishi mumkin, shuning uchun har doim ko'rsatilgan summani o'tkazish kerak.
- **To'lov tasdiqlanmaguncha hamkor, admin va kuryer buyurtmani ko'rmaydi** va xabar olmaydi; hisobotlarga ham kirmaydi. Tasdiqdan keyin `NEW` holatiga o'tadi va odatdagi oqim boshlanadi.
- **Tasdiqlash faqat serverdan:** `/api/v1/hamyon/prepare` va `/complete` callback'lari imzo (`md5(shop_id+payment_id+amount+shop_key)`) va summa bo'yicha tekshiriladi, lekin buyurtma faqat HamyonAPI `/payment/status` javobi "to'langan" desa tasdiqlanadi. Takroriy callback qayta xabar yubormaydi.
- **Callback yo'qolsa:** fon vazifasi har 15 soniyada kutilayotgan to'lovlarni tekshiradi; mijoz sahifasi ochiq bo'lsa har ~3 soniyada.
- **Muddati o'tsa:** to'lov oynasi + 90 soniya o'tgach buyurtma `PAYMENT_EXPIRED` bo'ladi. HamyonAPI javob bermayotgan bo'lsa 10 daqiqagacha kutiladi (pul o'tgan bo'lishi mumkin). Kech kelgan to'lovda adminga ogohlantirish yuboriladi (qo'lda qaytarish kerak).
- Bir mijozda bir vaqtda bitta to'lanmagan onlayn buyurtma bo'lishi mumkin; mijoz uni bekor qilishi mumkin.
- Karta to'lovi `HAMYON_SHOP_ID`/`HAMYON_SHOP_KEY` bo'sh bo'lsa avtomatik o'chiq (faqat naqd).
- `orders` jadvaliga `pay_id`, `pay_card`, `pay_amount`, `pay_expires` ustunlari (avtomatik migratsiya). `scripts/hamyon_probe.py` va `tests/test_card_payment.py` qo'shildi.
- Cache-busting: `common.js?v=38`, `common.css?v=39`.

## v8: ish vaqti va hamkor huquqlari

- **Ish vaqti:** har bir hamkorda `open_time` / `close_time` (O'zbekiston vaqti, UTC+5). Mavjud hamkorlarga avtomatik 09:00-23:00 qo'yiladi. Yarim tundan o'tadigan jadval (22:00-02:00) ishlaydi, ochilish va yopilish bir xil bo'lsa 24 soat. Admin paneli Hamkorlar bo'limida o'zgartiriladi.
- **Ochiq/yopiq:** hamkor ish vaqti ichida VA qo'lda yoqilgan bo'lsagina buyurtma qabul qiladi. Mijoz ilovasida ish vaqti ko'rinadi.
- **Hamkor huquqlari:** hamkor mahsulotning nomi, narxi, rasmini o'zgartira, mahsulot qo'sha yoki o'chira olmaydi (faqat admin). Hamkor mahsulotni yoqib-o'chira oladi (`PUT /partner/products/{id}` faqat `is_available`).

## v7: admin paneli kengaytirildi

- **Admin sozlamalari:** qor yog'ishini yoqish/o'chirish (mijoz ilovasiga darhol ta'sir qiladi) va yangi buyurtmalarni vaqtincha to'xtatish. `settings` jadvali, `GET/PUT /admin/settings`, mijozlar uchun `GET /settings`.
- **Mijozlar bo'limi:** qidiruv, buyurtmalar soni va sarflangan summa, bloklash/blokdan chiqarish (`customers.is_blocked`), bitta mijozga xabar va hammaga xabar yuborish.
- **Menyu bo'limi:** istalgan hamkorning mahsulotlarini qo'shish, tahrirlash, rasm yuklash, mavjudligini almashtirish va o'chirish.
- **Buyurtmalar:** raqam/telefon/ism bo'yicha qidiruv, hamkor bo'yicha filtr, manzil/telefon/izohni tahrirlash, baho va sharh ko'rinishi.
- **O'chirish:** hamkor, kuryer va zonani buyurtmalarda ishlatilmagan bo'lsa o'chirish (aks holda faolsizlantirish).
- **Dashboard:** mijozlar soni, o'rtacha baho, yangi dizayn. Sharhlar ro'yxati. Admin paneli suzuvchi pastki menyu va yumaloq kartalar bilan yangilandi.

## v6: Savatcha va Rasmiylashtirish

- Savatchadan pastki panel (yetkazib berish yozuvi va yashil "Keyingisi" tugmasi) va "Tozalash" olib tashlandi; rasmiylashtirishga o'tish ro'yxat ichidagi oddiy qator orqali.

- **Savatcha** yangi ko'rinishda: katta rasmli qatorlar, miqdor tugmalari, "Yana biror narsa kerakmi?" tavsiyalari (+ bilan qo'shiladi), pastda "Yetkazib berish bepul / narxi" va "Keyingisi • summa" tugmasi, "Tozalash".
- **Rasmiylashtirish** alohida sahifa (`#/checkout`): Qachon? (hudud bo'yicha taxminiy vaqt), hudud tanlash, manzil + GPS tugmasi, Uy / Podyezd / Qavat / Domofon, izoh, qabul qiluvchi telefoni, to'lov turi (hozircha faqat Naqd), jami va "Tasdiqlash".
- Uy/podyezd/qavat/domofon manzil matniga qo'shib yuboriladi (baza o'zgarmadi).
- Savat sahifalarida pastki menyu yashiriladi, Telegram "Orqaga" tugmasi bosqichma-bosqich ishlaydi.

## v5: mahsulot oynasi, o'z illyustratsiyalarim, sozlamalar

- **Mahsulot tafsilot oynasi** (Yandex Go uslubida): mahsulot kartasini bossangiz katta rasm, nom, tavsif, "Sizga yoqishi mumkin" tavsiyalari (+ bilan darhol savatga), miqdor almashtirgich va "Savatga qo'shish" tugmasi ochiladi. Savatda bor mahsulotda tugma "Savatni yangilash" bo'ladi, miqdor 0 bo'lsa "Savatdan olib tashlash".
- **Profil:** "Mening ma'lumotlarim" va "Ko'rinish" profildan olib tashlandi, endi faqat Sozlamalar oynasida (profil va bosh sahifadagi tugma orqali).
- **Emoji o'rniga o'z ikonkalarim:** rasmi yo'q mahsulot/hamkor uchun o'zim chizgan illyustratsiyalar (taom, savat, dori, do'kon, quti), yetkazish skuteri, holat nishonlari va hamkor/kuryer panelidagi barcha belgilar SVG. Bot xabarlaridagi emojilar o'z holicha qoldi.
- PostgreSQL 18.7 da ham sinovdan o'tdi.

## v4: hamkor paneli, mijoz ilovasi va bot xabarlari

- **Hamkor paneli bo'sh turishining sababi tuzatildi:** `common.js` va `partner.html` ikkalasida `const KIND` e'lon qilingan edi, brauzer butun skriptni rad etardi. Umumiy o'zgaruvchi `APP_KIND` ga o'zgartirildi.
- **Qorong'u rejim va fon:** mijoz sahifasida fon `#fff` ga qattiq yozilgan edi. Barcha ranglar CSS o'zgaruvchilariga o'tkazildi; rejim (Avto / Yorug' / Qorong'u) hamma panelda ishlaydi, Telegram sarlavhasi va pastki paneli ham moslanadi.
- **Yangi ikonkalar to'plami:** o'zimiz chizgan SVG ikonkalar (chiziq + yumshoq to'ldirish).
- **Mijoz ilovasi:** sarlavhada rejim va sozlamalar tugmalari; sozlamalar oynasi (mavzu, til, ma'lumotlarni tahrirlash); zamonaviy profil (statistika, bosib tahrirlanadigan qatorlar, GPS); hamkorlar ro'yxati har ochilganda yangilanadi; minimal buyurtma va yopiq hamkor ogohlantirishi; Telegram "Orqaga" tugmasi; xatoda "Qayta urinish"; yulduzli baholash.
- **Hamkor paneli:** do'kon ma'lumotlarini tahrirlash (nom, tavsif, telefon, rasm), mahsulot qidiruvi, yangi buyurtma bildirishnomasi, sessiya tugaganda ogohlantirish, narxdagi bo'shliqlarni qabul qilish.
- **Backend:** `PUT /partner/me`; `/me` javobida `stats`; kuryer biriktirilganda kuryerga va hamkorga xabar (avval kuryerga xabar bormas edi); bot xabarlarida HTML-escape.
- **Bot xabarlari:** xabarlar, tugmalar va buyruqlar emoji bilan; yangi buyurtma xabarida mahsulotlar ro'yxati.
- Cache-busting `v=4`.
- **PostgreSQL:** asosiy baza endi PostgreSQL (asyncpg). `postgres://` va `postgresql://` manzillari avtomatik moslanadi, ulanishlar havzasi sozlandi, `scripts/sqlite_to_postgres.py` ko'chirish skripti, `.env.example` va zaxira nusxa qo'llanmasi qo'shildi.

## Oldingi versiya: ushbu ko'rib chiqishda tuzatilgan

- Mijoz profiliga ism-familiya, telefon, manzil va GPS joylashuvini tahrirlash/saqlash qo'shildi.
- Profil manzili va telefoni checkout formasida standart qiymat bo'lib chiqadi; buyurtma berilganda kiritilgan manzil mijoz profiliga qayta saqlanadi.
- Koordinata `0` bo'lgan holat ham to'g'ri saqlanadi; noto'liq yoki diapazondan tashqari koordinatalar rad etiladi.
- Kuryer `COURIER_ASSIGNED → PICKED_UP → DELIVERED` amallarini bajarishi uchun status ruxsatlari tuzatildi.
- Admin panelda kuryer Telegram ID maydoni paydo bo'ldi; deaktiv qilingan kuryer `/active` buyrug'i orqali buyurtma ma'lumotlarini ololmaydi.
- Mahsulot va hamkor rasmlari uchun haqiqiy file input, preview va Base64 yuborish qo'shildi.
- Rasm yuklash PNG/JPEG/WebP bilan cheklangan, 5 MB limit va kontent imzosi tekshiruvi qo'shilgan; noto'g'ri rasm xatosi yashirilmaydi.
- Eski bazalarga customer manzil/koordinata, partner rasm va courier Telegram ID ustunlarini takror bajariladigan migratsiya qo'shildi.
- Admin/hamkor formalarida boolean qiymatlarni qat'iy tahlil qilish va tasvir URLlarini tekshirish qo'shildi.
- Telegram `initData` vaqt tamg'asida eskirgan va kelajakdagi vaqtlarni rad etish qo'shildi.
- `.env.example`, `.gitignore`, Docker Compose DB healthcheck va rasmlar uchun doimiy volume yaratildi.
- Mijoz ilovasining bosh sahifasi yangi storefront dizayniga o'tkazildi: katta hamkor foto-kartalari, tur bo'yicha filtr, qidiruv va sevimlilar qo'shildi.
- Hamkor menyusi qayta ishlanib, katta muqova rasmi, kategoriya bo'yicha sticky navigatsiya va 2 ustunli mahsulot katalogi yaratildi.
- Mahsulot qo'shish tugmalari, miqdor boshqaruvi va pastki suzuvchi savat paneli yangilandi; savatdagi mahsulot rasmlari ham ko'rsatiladi.
- Buyurtma, profil va mijoz navigatsiyasining ko'rinishi umumiy yashil brend uslubiga moslashtirildi.
- Mobil qurilmalar uchun kichik ekran qoidalari va cache-busting `v=3` barcha WebApp sahifalariga qo'shildi.

## Tekshiruv

- Python fayllari `compileall` orqali sintaksis tekshiruvidan o'tkazildi.
- Barcha HTML sahifalardagi inline JavaScript `node --check` orqali tekshirildi.
- To'liq FastAPI/Telegram/SQLite integratsion testni bu ish muhitida ishga tushirib bo'lmadi: `aiogram` va `aiosqlite` paketlari o'rnatilmagan, paket omboriga tarmoq ulanishi mavjud emas edi. Deploydan oldin `.env` qiymatlari bilan ilovani ishga tushirib, Telegram botlar va Postgres/SQLite bazada qo'lda smoke-test o'tkazing.

## Hali MVP doirasidan tashqarida

Onlayn to'lov webhooklari, avtomatik kuryer taqsimoti, jonli GPS kuzatuvi, WebSocket/SSE va Alembic migratsiya tizimi alohida ish sifatida qoladi.

## v9 — Login / parol (Telegram ID shart emas)
- Admin hamkor va kuryerga **login + parol** beradi (Hamkorlar/Kuryerlar → tahrirlash; "Parol yaratish" tugmasi). Parol bo'sh qoldirilsa o'zgarmaydi.
- Hamkor/kuryer paneli birinchi kirishda login so'raydi, keyin qurilmada 90 kun eslab qoladi ("Chiqish" tugmasi bor).
- Parol PBKDF2 bilan saqlanadi; sessiya tokenlari hash qilib saqlanadi; noto'g'ri urinishlar cheklanadi (429).
- Parol o'zgarsa yoki hisob o'chirilsa/bloklansa, eski sessiyalar bekor bo'ladi.
- Telegram ichida kirilsa, bot xabarnomalari uchun Telegram ID avtomatik bog'lanadi (ixtiyoriy).
- Admin menyu: mahsulotlar ixcham qatorlar (rasm, nom, narx, yoqish/tahrirlash/o'chirish) ko'rinishida.

## v10 — Joylashuv, buyurtma xatolari, km bo'yicha tarif
- Joylashuv tugmasi: manzil aniqlanadi (OpenStreetMap) va "Siz shu yerdamisiz?" so'raladi: Ha / Tahrirlash / Yo'q. "Ha" bosilsa manzil va GPS profilga saqlanadi (checkout va profilda).
- Buyurtma berishda aniq xabar: "Manzilni kiriting" / "Telefon raqamini kiriting", kerakli maydon belgilanadi va fokus beriladi. Telefon maydoni izohdan yuqoriga chiqarildi. /me da telefon ixtiyoriy.
- Tarif zonalari: boshlang'ich narx + har km uchun narx + tarif matni. Hamkorga joylashuv (lat/lon) kiritiladi; narx = boshlang'ich + km x tarif (500 so'mgacha yaxlitlanadi). Server hisoblaydi (/quote), buyurtmada ham shu narx.

## v11 — Skeleton va animatsiyalar
- Shaklga mos skeletonlar (hamkor kartasi, hamkor sahifasi, buyurtma, savat, checkout) — yorug' va qorong'u mavzuda.
- Sahifaga kirganda kartalar ketma-ket silliq paydo bo'ladi; savatga qo'shilganda hisoblagich "pop" qiladi, "Savatni ko'rish" tugmasi pastdan chiqadi; tugmalar bosilganda siqiladi; oynalar (sheet) silliq ochiladi. "Harakatni kamaytirish" sozlamasi hurmat qilinadi.
- Savat sahifasida pastki menyu endi yo'qolmaydi; "Keyingisi" paneli menyu ustida turadi (checkout sahifasida menyu yashirin).
- Yandex Maps marshrut: kuryer va admin buyurtmasida 'Yandex xarita' va 'Navigator' tugmalari (hamkorga yo'l -> mijozga yo'l). GPS bo'lmasa manzil matni bo'yicha qidiradi.
- Savat paneli ixcham: chapda yetkazib berish narxi/zona (bosilsa zona tanlanadi), o'ngda 'Keyingisi'. Km tarifli zonada 'bepul' o'rniga '2 000 so'm/km' ko'rinadi.

## v12 — Fasl effektlari
- 4 fasl: Qish (qor parchasi), Bahor (gilos gul bargi), Yoz (yaltiroq yulduzcha), Kuz (xazon barglar). Yorug' va qorong'u mavzuda ishlaydi.
- Admin → Sozlama: effektni yoqish/o'chirish va fasl tanlash (Avto = O'zbekiston sanasiga qarab: dek-fev qish, mar-may bahor, iyun-avg yoz, sen-noy kuz).
- Bahor effekti: yomg'ir (tomchilar va yerga tushganda to'lqincha).
- Narx 0 va km narxi 0 bo'lsa 'bepul' o'rniga zonaning tarif matni ko'rinadi.
- Savat: yetkazib berish bloki — zona nomi, narx va tarif matni birga, qulay joylashuvda.
- 'Bepul' yozuvi hamma joydan olib tashlandi: narx 0 bo'lsa zona tarif matni (yoki '—') ko'rinadi. Buyurtmada tarif matni saqlanadi (delivery_note), eski buyurtmalar zonadan to'ldiriladi.
- Bosh sahifa banneri: skuter o'rniga rangli burger va stakan illyustratsiyasi (yengil suzish va miltillash animatsiyasi bilan).
