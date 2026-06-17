"""Fixtures compartidas para las pruebas de integración.

Las pruebas corren contra la base de datos real (bd_supergiros) y se
AUTOLIMPIAN: todo usuario de prueba usa el prefijo de DNI '9900' y al
finalizar la sesión de pytest se eliminan esos usuarios, sus transacciones
y los PDFs de comprobante generados.
"""
import importlib.util
import os
import sys

import pytest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from app.config import COMPROBANTES_DIR  # noqa: E402
from app.dao.db import get_cursor  # noqa: E402
from app.services.usuario_service import UsuarioService  # noqa: E402

TEST_DNI = "99000001"
TEST_DNI_PREFIX = "9900"


def _eliminar_datos_prueba():
    """Borra usuarios de prueba (DNI '9900%'), sus transacciones y PDFs."""
    with get_cursor(commit=True) as cur:
        cur.execute(
            "SELECT idUsuario FROM usuarios WHERE dni LIKE %s", (TEST_DNI_PREFIX + "%",)
        )
        uids = [r["idUsuario"] for r in cur.fetchall()]
        for uid in uids:
            cur.execute("SELECT id FROM transacciones WHERE id_usuario = %s", (uid,))
            for r in cur.fetchall():
                pdf = os.path.join(COMPROBANTES_DIR, f"Comprobante_{r['id']}.pdf")
                if os.path.exists(pdf):
                    os.remove(pdf)
            cur.execute("DELETE FROM transacciones WHERE id_usuario = %s", (uid,))
        cur.execute("DELETE FROM usuarios WHERE dni LIKE %s", (TEST_DNI_PREFIX + "%",))


def _load_flask_app():
    """Carga run.py por ruta (el paquete `app/` impide `import app`)."""
    spec = importlib.util.spec_from_file_location(
        "supergiros_main", os.path.join(BASE_DIR, "run.py")
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.create_app()


@pytest.fixture(scope="session")
def flask_app():
    app = _load_flask_app()
    app.config["TESTING"] = True
    return app


@pytest.fixture()
def client(flask_app):
    return flask_app.test_client()


@pytest.fixture(scope="session")
def test_cliente():
    """Crea un usuario cliente de prueba y lo limpia al terminar la sesión."""
    _eliminar_datos_prueba()
    svc = UsuarioService()
    res = svc.registrar(
        {
            "dni": TEST_DNI,
            "nombre": "Cliente",
            "apellido_paterno": "Integracion",
            "apellido_materno": "Test",
            "email": "cliente.test@local",
            "celular": "999000001",
            "password": "testpass123",
        }
    )
    info = {
        "id": res["idUsuario"],
        "dni": TEST_DNI,
        "password": "testpass123",
        "nombreCompleto": "Cliente Integracion Test",
    }
    yield info
    _eliminar_datos_prueba()
