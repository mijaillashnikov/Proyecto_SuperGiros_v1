"""Pruebas de integración de SuperGiros (Flask test client -> servicios -> DAO -> MySQL).

Cubre los 4 escenarios críticos solicitados, más casos adicionales para
elevar la cobertura del backend por encima del 90%.

Requiere MySQL en ejecución (bd_supergiros con los procedimientos almacenados).
Los datos se autolimpian (ver conftest.py).
"""
import os

from app.config import COMPROBANTES_DIR
from app.dao.db import get_cursor


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------
def _crear_giro(client, cliente, monto=200):
    """Crea un giro vía la API y devuelve la respuesta JSON."""
    payload = {
        "id_usuario": cliente["id"],
        "tipo": "giro",
        "monto": monto,
        "remitente_dni": cliente["dni"],
        "remitente_nombre": cliente["nombreCompleto"],
        "destinatario_dni": "55667788",
        "destinatario_nombre": "Destinatario Prueba",
        "concepto": "Giro de integración",
    }
    return client.post("/api/transacciones", json=payload)


def _estado_en_bd(id_tx):
    with get_cursor() as cur:
        cur.execute("SELECT estado, comprobante_url FROM transacciones WHERE id = %s", (id_tx,))
        return cur.fetchone()


# =====================================================================
# ESCENARIO 1: Un cliente envía exitosamente una nueva operación
# =====================================================================
def test_cliente_envia_nueva_operacion(client, test_cliente):
    resp = _crear_giro(client, test_cliente, monto=200)
    assert resp.status_code == 201
    data = resp.get_json()
    assert data["success"] is True
    assert data["idTransaccion"] > 0
    # Comisión de giro 1.5% de 200 = 3.00
    assert data["comision"] == 3.00
    # Se devuelve la URL de WhatsApp para contactar al administrador
    assert data["whatsappUrl"].startswith("https://wa.me/")
    # En BD queda con estado inicial 'verificar'
    fila = _estado_en_bd(data["idTransaccion"])
    assert fila["estado"] == "verificar"


# =====================================================================
# ESCENARIO 2: El administrador recupera la lista de operaciones pendientes
# =====================================================================
def test_admin_recupera_pendientes(client, test_cliente):
    creada = _crear_giro(client, test_cliente, monto=150).get_json()

    resp = client.get("/api/admin/transacciones")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    ids = [t["id"] for t in data["transacciones"]]
    assert creada["idTransaccion"] in ids
    # La recién creada debe figurar como pendiente ('verificar')
    pendientes = [t for t in data["transacciones"] if t["estado"] == "verificar"]
    assert any(t["id"] == creada["idTransaccion"] for t in pendientes)


# =====================================================================
# ESCENARIO 3: El admin aprueba el pago (fase 1 'verificar' -> fase 2 'operacion')
# =====================================================================
def test_admin_actualiza_estado_fase1_a_fase2(client, test_cliente):
    id_tx = _crear_giro(client, test_cliente, monto=300).get_json()["idTransaccion"]

    resp = client.post("/api/admin/actualizar_estado", json={"id": id_tx, "estado": "operacion"})
    assert resp.status_code == 200
    assert resp.get_json()["success"] is True
    assert _estado_en_bd(id_tx)["estado"] == "operacion"


# =====================================================================
# ESCENARIO 4: El admin liquida (fase 2 -> fase 3) generando el comprobante PDF
# =====================================================================
def test_admin_liquida_y_genera_pdf(client, test_cliente):
    id_tx = _crear_giro(client, test_cliente, monto=500).get_json()["idTransaccion"]
    # Pasar a 'operacion' primero
    client.post("/api/admin/actualizar_estado", json={"id": id_tx, "estado": "operacion"})

    resp = client.post("/api/admin/liquidar", json={"id": id_tx})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert data["comprobanteUrl"] == f"/comprobantes/Comprobante_{id_tx}.pdf"

    # El PDF existe físicamente en disco
    ruta_pdf = os.path.join(COMPROBANTES_DIR, f"Comprobante_{id_tx}.pdf")
    assert os.path.exists(ruta_pdf)
    with open(ruta_pdf, "rb") as f:
        assert f.read(4) == b"%PDF"

    # En BD: estado 'completado' y comprobante_url persistido
    fila = _estado_en_bd(id_tx)
    assert fila["estado"] == "completado"
    assert fila["comprobante_url"] == data["comprobanteUrl"]

    # El comprobante se puede descargar por HTTP
    descarga = client.get(data["comprobanteUrl"])
    assert descarga.status_code == 200


# =====================================================================
# CASOS ADICIONALES (cobertura): transferencia, auth, errores, lecturas
# =====================================================================
def test_crear_transferencia_y_liquidar(client, test_cliente):
    """Cubre la rama 'transferencia' del servicio y del generador de PDF."""
    payload = {
        "id_usuario": test_cliente["id"],
        "tipo": "transferencia",
        "monto": 1000,
        "remitente_dni": test_cliente["dni"],
        "remitente_nombre": test_cliente["nombreCompleto"],
        "destinatario_nombre": "Empresa SAC",
        "cuenta_destino": "19112345678",
        "banco_destino": "bcp",
    }
    creada = client.post("/api/transacciones", json=payload).get_json()
    assert creada["success"] is True
    assert creada["comision"] == 20.00  # 2% de 1000
    id_tx = creada["idTransaccion"]
    client.post("/api/admin/actualizar_estado", json={"id": id_tx, "estado": "operacion"})
    liq = client.post("/api/admin/liquidar", json={"id": id_tx}).get_json()
    assert liq["success"] is True


def test_historial_usuario(client, test_cliente):
    _crear_giro(client, test_cliente, monto=120)
    resp = client.get(f"/api/transacciones/usuario/{test_cliente['id']}")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert len(data["transacciones"]) >= 1


def test_registro_login_y_recuperacion(client):
    dni = "99000777"
    # Registro
    r = client.post("/api/registro", json={
        "dni": dni, "nombre": "Nuevo", "apellido_paterno": "Usuario",
        "apellido_materno": "Cobertura", "email": "nuevo.cobertura@local",
        "celular": "999000777", "password": "claveSegura1",
    })
    assert r.status_code == 201 and r.get_json()["success"] is True

    # Registro duplicado -> falla
    r_dup = client.post("/api/registro", json={
        "dni": dni, "nombre": "Nuevo", "apellido_paterno": "Usuario",
        "apellido_materno": "Cobertura", "email": "nuevo.cobertura@local",
        "celular": "999000777", "password": "claveSegura1",
    })
    assert r_dup.get_json()["success"] is False

    # Login correcto
    r_login = client.post("/api/login", json={"documento": dni, "password": "claveSegura1"})
    assert r_login.status_code == 200
    body = r_login.get_json()
    assert body["success"] is True and body["role"] == "user"
    uid = body["id"]

    # Login con contraseña incorrecta
    r_bad = client.post("/api/login", json={"documento": dni, "password": "incorrecta"})
    assert r_bad.status_code == 401

    # Obtener datos del usuario
    r_user = client.get(f"/api/usuarios/{uid}")
    assert r_user.status_code == 200 and r_user.get_json()["success"] is True

    # Recuperar contraseña
    r_rec = client.post("/api/recuperar", json={"dni": dni, "password": "nuevaClave123"})
    assert r_rec.get_json()["success"] is True
    # Login con la nueva contraseña
    assert client.post("/api/login", json={"documento": dni, "password": "nuevaClave123"}).status_code == 200


def test_login_admin_y_config(client):
    r = client.post("/api/login", json={"documento": "admin", "password": "admin123"})
    assert r.status_code == 200 and r.get_json()["role"] == "admin"

    cfg = client.get("/api/configuracion").get_json()
    assert "whatsappNumber" in cfg
    assert cfg["tasa_comision_giro"] == 0.015


def test_usuario_inexistente(client):
    assert client.get("/api/usuarios/99999999").status_code == 404


def test_validaciones_y_errores(client, test_cliente):
    # Tipo inválido
    r1 = client.post("/api/transacciones", json={"id_usuario": test_cliente["id"], "tipo": "deposito", "monto": 100})
    assert r1.status_code == 400 and r1.get_json()["success"] is False

    # Monto inválido
    r2 = client.post("/api/transacciones", json={"id_usuario": test_cliente["id"], "tipo": "giro", "monto": 0})
    assert r2.get_json()["success"] is False

    # Estado inválido
    id_tx = _crear_giro(client, test_cliente, monto=100).get_json()["idTransaccion"]
    r3 = client.post("/api/admin/actualizar_estado", json={"id": id_tx, "estado": "xyz"})
    assert r3.get_json()["success"] is False

    # Faltan parámetros en actualizar_estado
    r4 = client.post("/api/admin/actualizar_estado", json={"id": id_tx})
    assert r4.status_code == 400

    # Liquidar inexistente
    r5 = client.post("/api/admin/liquidar", json={"id": 99999999})
    assert r5.get_json()["success"] is False

    # Liquidar sin id
    r6 = client.post("/api/admin/liquidar", json={})
    assert r6.status_code == 400

    # Health
    assert client.get("/api/health").get_json()["status"] == "ok"
