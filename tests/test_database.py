"""URLs de proveedores y configuración de conexión sin acceder a la red."""

import pytest
from alembic import command
from alembic.config import Config

from la_elotiza_api.config import Settings
from la_elotiza_api.db import make_engine, normalizar_url


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+psycopg"])
def test_url_proveedor_preserva_credenciales_y_ssl(scheme):
    url = normalizar_url(
        f"{scheme}://postgres.ref:p%40ss%25word@host:5432/postgres?sslmode=require"
    )
    assert url.drivername == "postgresql+psycopg"
    assert url.username == "postgres.ref"
    assert url.password == "p@ss%word"
    assert url.query["sslmode"] == "require"
    engine = make_engine(url.render_as_string(hide_password=False))
    assert engine.dialect.driver == "psycopg"
    engine.dispose()


def test_database_url_del_hosting_y_prioridad(monkeypatch):
    monkeypatch.delenv("LA_ELOTIZA_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@host/db")
    assert Settings.from_env().database_url == "postgresql://user:pass@host/db"
    monkeypatch.setenv("LA_ELOTIZA_DATABASE_URL", "sqlite://")
    assert Settings.from_env().database_url == "sqlite://"


def test_migraciones_coinciden_con_modelos_y_son_reversibles(settings, tmp_path):
    url = settings.database_url
    if normalizar_url(url).get_backend_name() == "sqlite":
        url = f"sqlite:///{tmp_path / 'migraciones.db'}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    command.upgrade(config, "head")
    command.check(config)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    command.check(config)
