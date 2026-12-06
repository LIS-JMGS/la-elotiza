from collections.abc import Callable, Iterator
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.schema import CreateSchema, DropSchema

from la_elotiza_api.config import Settings
from la_elotiza_api.db import Base, make_engine, normalizar_url
from la_elotiza_api.main import create_app
from la_elotiza_api.semilla import cargar_menu_inicial

ADMIN = {"nombre": "Rafa", "pin": "1234"}


def pytest_addoption(parser):
    parser.addoption(
        "--postgres-url",
        help="PostgreSQL de pruebas; cada prueba crea y elimina su propio esquema.",
    )


@pytest.fixture
def settings(request) -> Iterator[Settings]:
    """SQLite en memoria o un esquema PostgreSQL aislado por prueba."""
    postgres_url = request.config.getoption("--postgres-url")
    if not postgres_url:
        yield Settings(
            database_url="sqlite://",
            admin_nombre=ADMIN["nombre"],
            admin_pin=ADMIN["pin"],
        )
        return

    url = normalizar_url(postgres_url)
    if url.get_backend_name() != "postgresql":
        raise ValueError("--postgres-url requiere una URL de PostgreSQL")
    schema = f"test_{uuid4().hex}"
    engine = make_engine(postgres_url)
    with engine.begin() as conn:
        conn.execute(CreateSchema(schema))
    try:
        options = url.query.get("options", "")
        test_url = url.update_query_dict(
            {"options": f"{options} -csearch_path={schema}".strip()}
        ).render_as_string(hide_password=False)
        config = Config("alembic.ini")
        config.set_main_option("sqlalchemy.url", test_url.replace("%", "%%"))
        command.upgrade(config, "head")
        yield Settings(
            database_url=test_url,
            admin_nombre=ADMIN["nombre"],
            admin_pin=ADMIN["pin"],
        )
    finally:
        with engine.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))
        engine.dispose()


@pytest.fixture
def app(settings: Settings) -> Iterator[FastAPI]:
    app = create_app(settings)
    if app.state.engine.dialect.name == "sqlite":
        Base.metadata.create_all(app.state.engine)
    with app.state.sessionmaker() as db:
        cargar_menu_inicial(db)
    try:
        yield app
    finally:
        app.state.engine.dispose()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


def id_de(client: TestClient, nombre: str) -> int:
    usuarios = client.get("/auth/usuarios").json()
    return next(u["id"] for u in usuarios if u["nombre"] == nombre)


@pytest.fixture
def login(client: TestClient) -> Callable[[str, str], dict[str, str]]:
    """Inicia sesión y devuelve los headers de autorización."""

    def _login(nombre: str, pin: str) -> dict[str, str]:
        r = client.post(
            "/auth/login", json={"usuario_id": id_de(client, nombre), "pin": pin}
        )
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['token']}"}

    return _login


@pytest.fixture
def admin(login) -> dict[str, str]:
    """Headers del encargado inicial."""
    return login(ADMIN["nombre"], ADMIN["pin"])


@pytest.fixture
def cajero(client: TestClient, admin, login) -> dict[str, str]:
    """Headers de un cajero dado de alta por el encargado."""
    r = client.post(
        "/equipo",
        json={"nombre": "Lupita", "pin": "1111", "rol": "cajero"},
        headers=admin,
    )
    assert r.status_code == 201, r.text
    return login("Lupita", "1111")


@pytest.fixture
def menu(client: TestClient, admin) -> dict[str, dict]:
    """Productos del menú (semilla) indexados por nombre."""
    categorias = client.get("/menu", headers=admin).json()
    return {p["nombre"]: p for c in categorias for p in c["productos"]}


@pytest.fixture
def item(menu) -> Callable[..., dict]:
    """Arma el cuerpo de un producto por nombres en vez de ids.

    `mods` son pares (etiqueta del grupo, opción), p. ej. ("Sabrita", "Takis").
    """

    def _item(
        producto: str,
        presentacion: str | None = None,
        mods: list[tuple[str, str]] = (),
        cantidad: int = 1,
        nota: str = "",
    ) -> dict:
        p = menu[producto]
        pres_id = next(
            (x["id"] for x in p["presentaciones"] if x["nombre"] == presentacion),
            None,
        )
        ids = []
        for etiqueta, opcion in mods:
            liga = next(
                g
                for g in p["grupos"]
                if g["etiqueta"] == etiqueta and g["presentacion_id"] in (None, pres_id)
            )
            ids.append(next(o["id"] for o in liga["opciones"] if o["nombre"] == opcion))
        cuerpo = {
            "producto_id": p["id"],
            "presentacion_id": pres_id,
            "modificadores": ids,
            "cantidad": cantidad,
        }
        if nota:  # `nota` solo existe al agregar a una orden, no al cotizar
            cuerpo["nota"] = nota
        return cuerpo

    return _item


@pytest.fixture
def turno(client: TestClient, cajero) -> dict:
    """Turno abierto con $500 de fondo."""
    r = client.post("/turnos", json={"fondo": 500}, headers=cajero)
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture
def nueva_orden(client: TestClient, cajero, turno, item) -> Callable[..., dict]:
    """Crea una orden con productos y opcionalmente la confirma."""

    def _nueva(
        cliente: str = "Karla",
        items: list[dict] | None = None,
        confirmar: bool = True,
    ) -> dict:
        orden = client.post("/ordenes", json={"cliente": cliente}, headers=cajero)
        assert orden.status_code == 201, orden.text
        oid = orden.json()["id"]
        for item_ in items or [item("Coca-Cola", cantidad=2)]:
            r = client.post(f"/ordenes/{oid}/items", json=item_, headers=cajero)
            assert r.status_code == 201, r.text
        if confirmar:
            r = client.post(f"/ordenes/{oid}/confirmar", headers=cajero)
            assert r.status_code == 200, r.text
        return client.get(f"/ordenes/{oid}", headers=cajero).json()

    return _nueva
