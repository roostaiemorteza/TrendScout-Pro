from pathlib import Path
import os

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool
from datetime import datetime, timezone


ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"


def database_path() -> Path:
    from dotenv import dotenv_values

    configured = os.environ.get("TRENDSCOUT_DATABASE_PATH") or dotenv_values(BACKEND / ".env").get("TRENDSCOUT_DATABASE_PATH")
    path = Path(configured) if configured else ROOT / "data" / "trendscout.db"
    return (BACKEND / path).resolve() if not path.is_absolute() else path.resolve()


def make_engine(url: str | None = None):
    if url is None:
        url = f"sqlite:///{database_path().as_posix()}"
    options = {"connect_args": {"check_same_thread": False, "timeout": 5}}
    if url in ("sqlite://", "sqlite:///:memory:"):
        options["poolclass"] = StaticPool
    engine = create_engine(url, **options)

    @event.listens_for(engine, "connect")
    def configure_sqlite(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        if url not in ("sqlite://", "sqlite:///:memory:"):
            cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

    return engine


class Base(DeclarativeBase):
    pass


def utcnow():
    return datetime.now(timezone.utc)


class Marketplace(Base):
    __tablename__ = "marketplaces"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String, unique=True, nullable=False)


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (UniqueConstraint("marketplace_id", "sku"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    marketplace_id: Mapped[int] = mapped_column(ForeignKey("marketplaces.id"), index=True)
    sku: Mapped[str] = mapped_column(String, index=True)
    product_name: Mapped[str] = mapped_column(String, index=True)
    category: Mapped[str] = mapped_column(String, index=True)
    selling_price_gross: Mapped[int] = mapped_column(BigInteger)
    purchase_cost_net: Mapped[int] = mapped_column(BigInteger)
    shipping_cost_net: Mapped[int] = mapped_column(BigInteger)
    packaging_cost_net: Mapped[int] = mapped_column(BigInteger)
    other_cost_net: Mapped[int] = mapped_column(BigInteger)
    vat_rate: Mapped[int] = mapped_column(BigInteger)
    commission_rate: Mapped[int] = mapped_column(BigInteger)
    target_margin: Mapped[int] = mapped_column(BigInteger)
    quantity_sold: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ImportBatch(Base):
    __tablename__ = "import_batches"
    id: Mapped[str] = mapped_column(String, primary_key=True)
    filename: Mapped[str] = mapped_column(String)
    format: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="PREVIEW")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    payload: Mapped[str] = mapped_column(Text)


class PricingScenario(Base):
    __tablename__ = "pricing_scenarios"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    snapshot: Mapped[str] = mapped_column(Text)


class AppSettings(Base):
    __tablename__ = "app_settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    payload: Mapped[str] = mapped_column(Text)


def session_factory(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)
