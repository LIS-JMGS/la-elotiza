"""Motor y sesiones de SQLAlchemy."""

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL, Engine, make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    """Base de todos los modelos."""


def normalizar_url(url: str | URL) -> URL:
    """Usa Psycopg 3 también con las URLs que entregan los proveedores."""
    parsed = make_url(url)
    if parsed.drivername in ("postgres", "postgresql"):
        parsed = parsed.set(drivername="postgresql+psycopg")
    return parsed


def make_engine(url: str | URL) -> Engine:
    parsed = normalizar_url(url)
    sqlite = parsed.get_backend_name() == "sqlite"
    kwargs: dict = {}
    if sqlite:
        # FastAPI atiende peticiones en varios hilos.
        kwargs["connect_args"] = {"check_same_thread": False}
        if parsed.database in (None, "", ":memory:"):
            # En memoria: todas las conexiones deben ver la misma base.
            kwargs["poolclass"] = StaticPool
    elif parsed.get_backend_name() == "postgresql":
        # Recupera conexiones cerradas por el proveedor y limita el pool por proceso.
        kwargs.update(pool_pre_ping=True, pool_size=5, max_overflow=5)
    engine = create_engine(parsed, **kwargs)

    if sqlite:

        @event.listens_for(engine, "connect")
        def _activar_llaves_foraneas(dbapi_conn, _record) -> None:
            # SQLite ignora las llaves foráneas si no se activan por conexión.
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()

    return engine


def make_sessionmaker(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


def get_db(request: Request) -> Iterator[Session]:
    """Dependencia de FastAPI: una sesión por petición."""
    with request.app.state.sessionmaker() as db:
        yield db
