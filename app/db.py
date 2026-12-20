from datetime import datetime, timezone
from sqlalchemy import BigInteger, Boolean, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text, inspect, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from .config import DATABASE_URL, IS_POSTGRES, SEED_DEMO

_pool = {"pool_size": 10, "max_overflow": 10, "pool_recycle": 1800} if IS_POSTGRES else {}
engine = create_async_engine(DATABASE_URL, pool_pre_ping=True, **_pool)
Session = async_sessionmaker(engine, expire_on_commit=False)


def now() -> datetime:  # barcha vaqtlar UTC (naive) saqlanadi
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Customer(Base):
    __tablename__ = "customers"
    tg_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(120), default="")
    phone: Mapped[str | None] = mapped_column(String(20))
    lang: Mapped[str] = mapped_column(String(2), default="uz")
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    address: Mapped[str] = mapped_column(String(300), default="")
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    phone_verified: Mapped[bool] = mapped_column(Boolean, default=False)  # raqam botda "Kontaktni ulashish" orqali tasdiqlangan
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Partner(Base):
    __tablename__ = "partners"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(20), default="restaurant")
    description: Mapped[str] = mapped_column(Text, default="")
    phone: Mapped[str | None] = mapped_column(String(20))
    login: Mapped[str | None] = mapped_column(String(40), unique=True)  # panelga kirish logini
    password_hash: Mapped[str | None] = mapped_column(String(200))
    owner_tg_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    commission: Mapped[float] = mapped_column(Float, default=7.0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_open: Mapped[bool] = mapped_column(Boolean, default=True)  # hamkorning qo'lda yoqib/o'chirishi
    open_time: Mapped[str] = mapped_column(String(5), default="09:00")   # ish vaqti, O'zbekiston vaqti (UTC+5)
    close_time: Mapped[str] = mapped_column(String(5), default="23:00")
    image_url: Mapped[str] = mapped_column(String(300), default="")
    lat: Mapped[float | None] = mapped_column(Float)  # hamkor joylashuvi (km bo'yicha tarif uchun)
    lon: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("partners.id"), index=True)
    category: Mapped[str] = mapped_column(String(60), default="")
    name_uz: Mapped[str] = mapped_column(String(160))
    name_ru: Mapped[str] = mapped_column(String(160), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    price: Mapped[int] = mapped_column(Integer)
    image_url: Mapped[str] = mapped_column(String(300), default="")
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)


class Courier(Base):
    __tablename__ = "couriers"
    id: Mapped[int] = mapped_column(primary_key=True)
    tg_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(20), default="")
    vehicle: Mapped[str] = mapped_column(String(30), default="moped")
    login: Mapped[str | None] = mapped_column(String(40), unique=True)  # panelga kirish logini
    password_hash: Mapped[str | None] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Zone(Base):
    __tablename__ = "delivery_zones"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    fee: Mapped[int] = mapped_column(Integer, default=8000)
    min_order: Mapped[int] = mapped_column(Integer, default=0)
    eta_minutes: Mapped[int] = mapped_column(Integer, default=40)
    per_km: Mapped[int] = mapped_column(Integer, default=0)  # har bir km uchun qo'shimcha narx
    note: Mapped[str] = mapped_column(String(300), default="")  # tarif matni (mijozga ko'rinadi)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    customer_tg: Mapped[int] = mapped_column(BigInteger, index=True)
    customer_name: Mapped[str] = mapped_column(String(120), default="")
    phone: Mapped[str] = mapped_column(String(20))
    partner_id: Mapped[int] = mapped_column(ForeignKey("partners.id"), index=True)
    zone_id: Mapped[int | None] = mapped_column(ForeignKey("delivery_zones.id"))
    courier_id: Mapped[int | None] = mapped_column(ForeignKey("couriers.id"))
    status: Mapped[str] = mapped_column(String(24), default="NEW", index=True)
    subtotal: Mapped[int] = mapped_column(Integer)
    discount_total: Mapped[int] = mapped_column(Integer, default=0)
    delivery_note: Mapped[str] = mapped_column(String(300), default="")  # buyurtma paytidagi zona tarif matni
    delivery_fee: Mapped[int] = mapped_column(Integer)
    grand_total: Mapped[int] = mapped_column(Integer)
    payment_method: Mapped[str] = mapped_column(String(20), default="cash")
    payment_status: Mapped[str] = mapped_column(String(12), default="UNPAID")
    pay_id: Mapped[str | None] = mapped_column(String(64), index=True)  # HamyonAPI to'lov ID (karta bilan onlayn to'lovda)
    pay_card: Mapped[str | None] = mapped_column(String(32))  # mijoz pul o'tkazadigan karta raqami
    pay_amount: Mapped[int | None] = mapped_column(Integer)  # o'tkaziladigan aniq summa (HamyonAPI o'zgartirgan bo'lishi mumkin)
    pay_expires: Mapped[datetime | None] = mapped_column(DateTime)
    address_text: Mapped[str] = mapped_column(String(300))
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    note: Mapped[str] = mapped_column(String(300), default="")
    idem_key: Mapped[str | None] = mapped_column(String(80), unique=True)
    rating: Mapped[int | None] = mapped_column(Integer)
    review: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)

    partner = relationship(Partner, lazy="joined")
    courier = relationship(Courier, lazy="joined")
    items = relationship("OrderItem", lazy="selectin", order_by="OrderItem.id")


class OrderItem(Base):
    __tablename__ = "order_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    product_id: Mapped[int] = mapped_column(Integer)
    name_uz: Mapped[str] = mapped_column(String(160))  # narx va nom buyurtma paytida "muzlatiladi"
    name_ru: Mapped[str] = mapped_column(String(160), default="")
    unit_price: Mapped[int] = mapped_column(Integer)
    qty: Mapped[int] = mapped_column(Integer)
    line_total: Mapped[int] = mapped_column(Integer)


class StatusHistory(Base):
    __tablename__ = "order_status_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    old_status: Mapped[str | None] = mapped_column(String(24))
    new_status: Mapped[str] = mapped_column(String(24))
    actor: Mapped[str] = mapped_column(String(20))
    actor_tg: Mapped[int | None] = mapped_column(BigInteger)
    note: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Setting(Base):
    """Admin boshqaradigan global sozlamalar (kalit -> qiymat)."""
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[str] = mapped_column(String(500), default="")


class Upload(Base):
    """Yuklangan rasmlar. Render kabi hosting'larda fayl tizimi har deploy'da tozalanadi, shuning uchun rasm bazada saqlanadi."""
    __tablename__ = "uploads"
    name: Mapped[str] = mapped_column(String(80), primary_key=True)
    mime: Mapped[str] = mapped_column(String(20))
    data: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class AuthToken(Base):
    """Hamkor/kuryer panelida "eslab qolish" uchun uzoq muddatli kirish tokenlari (faqat xeshi saqlanadi)."""
    __tablename__ = "auth_tokens"
    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    role: Mapped[str] = mapped_column(String(10))
    subject_id: Mapped[int] = mapped_column(index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    last_used: Mapped[datetime] = mapped_column(DateTime, default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor_tg: Mapped[int] = mapped_column(BigInteger)
    action: Mapped[str] = mapped_column(String(40))
    entity: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[int | None] = mapped_column(Integer)
    meta: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


def migrate_legacy_schema(conn):
    """Additive, repeatable migrations for columns introduced after the first release."""
    additions = {
        "customers": {
            "lat": "DOUBLE PRECISION" if IS_POSTGRES else "FLOAT",
            "lon": "DOUBLE PRECISION" if IS_POSTGRES else "FLOAT",
            "address": "VARCHAR(300) NOT NULL DEFAULT ''",
            "is_blocked": "BOOLEAN NOT NULL DEFAULT FALSE" if IS_POSTGRES else "BOOLEAN NOT NULL DEFAULT 0",
            "phone_verified": "BOOLEAN NOT NULL DEFAULT FALSE" if IS_POSTGRES else "BOOLEAN NOT NULL DEFAULT 0",
        },
        "partners": {
            "image_url": "VARCHAR(300) NOT NULL DEFAULT ''",
            "open_time": "VARCHAR(5) NOT NULL DEFAULT '09:00'",
            "close_time": "VARCHAR(5) NOT NULL DEFAULT '23:00'",
            "login": "VARCHAR(40)",
            "password_hash": "VARCHAR(200)",
            "lat": "DOUBLE PRECISION" if IS_POSTGRES else "FLOAT",
            "lon": "DOUBLE PRECISION" if IS_POSTGRES else "FLOAT",
        },
        "orders": {
            "delivery_note": "VARCHAR(300) NOT NULL DEFAULT ''",
            "pay_id": "VARCHAR(64)",
            "pay_card": "VARCHAR(32)",
            "pay_amount": "INTEGER",
            "pay_expires": "TIMESTAMP",
        },
        "delivery_zones": {
            "per_km": "INTEGER NOT NULL DEFAULT 0",
            "note": "VARCHAR(300) NOT NULL DEFAULT ''",
        },
        "couriers": {
            "tg_id": "BIGINT",
            "login": "VARCHAR(40)",
            "password_hash": "VARCHAR(200)",
        },
    }
    inspector = inspect(conn)
    tables = set(inspector.get_table_names())
    for table, columns in additions.items():
        if table not in tables:
            continue
        existing = {column["name"] for column in inspector.get_columns(table)}
        for column, ddl in columns.items():
            if column not in existing:
                conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
                existing.add(column)
    if "orders" in tables and "delivery_zones" in tables:  # eski buyurtmalar uchun tarif matnini zonadan to'ldirish
        conn.exec_driver_sql("UPDATE orders SET delivery_note = COALESCE((SELECT note FROM delivery_zones z WHERE z.id = orders.zone_id), '') WHERE delivery_note = '' AND delivery_fee = 0")
    if "orders" in tables:
        conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS ix_orders_pay_id ON orders (pay_id)")
    for table in ("partners", "couriers"):  # login takrorlanmasin (NULL lar bir necha marta bo'lishi mumkin)
        if table in tables:
            conn.exec_driver_sql(f"CREATE UNIQUE INDEX IF NOT EXISTS ix_{table}_login ON {table} (login)")
    if "couriers" in tables:
        unique_constraints = inspector.get_unique_constraints("couriers")
        unique_indexes = inspector.get_indexes("couriers")
        tg_id_is_unique = any(item.get("column_names") == ["tg_id"] for item in unique_constraints)
        tg_id_is_unique = tg_id_is_unique or any(
            item.get("unique") and item.get("column_names") == ["tg_id"] for item in unique_indexes
        )
        if not tg_id_is_unique:
            conn.exec_driver_sql(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_couriers_tg_id ON couriers (tg_id)"
            )


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(migrate_legacy_schema)
    async with Session() as s:
        if not await s.scalar(select(Zone.id).limit(1)):
            s.add(Zone(name="G'ijduvon shahri", fee=8000, min_order=20000, eta_minutes=40))
            s.add(Zone(name="Yaqin qishloqlar", fee=15000, min_order=50000, eta_minutes=60))
        if SEED_DEMO and not await s.scalar(select(Partner.id).limit(1)):
            a = Partner(name="G'ijduvon Oshxonasi", kind="restaurant", description="Milliy taomlar", commission=7)
            b = Partner(name="Baraka Market", kind="market", description="Kundalik mahsulotlar", commission=5)
            s.add_all([a, b])
            await s.flush()
            for p in [
                (a.id, "Osh", "Плов", 45000), (a.id, "Lag'mon", "Лагман", 32000),
                (a.id, "Somsa", "Самса", 9000), (a.id, "Choy", "Чай", 6000),
                (b.id, "Non", "Хлеб", 4000), (b.id, "Sut 1 l", "Молоко 1 л", 12000), (b.id, "O'simlik yog'i", "Масло", 38000),
            ]:
                s.add(Product(partner_id=p[0], category="Asosiy" if p[0] == a.id else "Oziq-ovqat",
                              name_uz=p[1], name_ru=p[2], price=p[3]))
        await s.commit()
