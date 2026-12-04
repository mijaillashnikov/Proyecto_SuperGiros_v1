"""Pruebas de integración del SIG (Flask test client -> servicio -> DAO -> MySQL).

Cubren la frontera de seguridad (403 sin sesión admin) y la estructura de las
respuestas. No dependen de datos de demo: solo de la BD con el admin por defecto.
Los datos que crean se autolimpian vía el prefijo 9900 (ver conftest.py).
"""
import pytest

ENDPOINTS_GET = [
    "/api/admin/reportes/operativo",
    "/api/admin/reportes/tactico",
    "/api/admin/reportes/estrategico",
    "/api/admin/reportes/proyeccion",
    "/api/admin/reportes/exportar/csv",
    "/api/admin/reportes/exportar/xlsx",
    "/api/admin/reportes/exportar/pdf",
]
SIM_URL = "/api/admin/reportes/simulacion"
SIM_BODY = {"tasa_giro": 0.02, "tasa_transferencia": 0.025, "dias": 30}


@pytest.fixture()
def admin_client(client):
    r = client.post("/api/login", json={"documento": "admin", "password": "admin123"})
    assert r.status_code == 200 and r.get_json()["role"] == "admin"
    return client


# ---------------------------------------------------------------------
# Seguridad
# ---------------------------------------------------------------------
@pytest.mark.parametrize("url", ENDPOINTS_GET)
def test_get_sin_sesion_devuelve_403(client, url):
    r = client.get(url)
    assert r.status_code == 403
    assert r.get_json() == {"success": False, "message": "Acceso restringido a administradores"}


def test_simulacion_sin_sesion_devuelve_403(client):
    assert client.post(SIM_URL, json=SIM_BODY).status_code == 403


def test_dashboard_sin_sesion_devuelve_403(client):
    assert client.get("/page/dashboard").status_code == 403


def test_cliente_normal_recibe_403(client, test_cliente):
    r = client.post("/api/login", json={"documento": test_cliente["dni"], "password": test_cliente["password"]})
    assert r.status_code == 200 and r.get_json()["role"] == "user"
    for url in ENDPOINTS_GET:
        assert client.get(url).status_code == 403
    assert client.post(SIM_URL, json=SIM_BODY).status_code == 403
    assert client.get("/page/dashboard").status_code == 403


def test_logout_revoca_acceso(admin_client):
    assert admin_client.get("/api/admin/reportes/operativo").status_code == 200
    assert admin_client.post("/api/logout").get_json() == {"success": True}
    assert admin_client.get("/api/admin/reportes/operativo").status_code == 403
    assert admin_client.get("/page/dashboard").status_code == 403


def test_login_fallido_no_concede_acceso(client):
    assert client.post("/api/login", json={"documento": "admin", "password": "mala"}).status_code == 401
    assert client.get("/api/admin/reportes/operativo").status_code == 403


# ---------------------------------------------------------------------
# Acceso admin: 200 y estructura
# ---------------------------------------------------------------------
def test_dashboard_admin_200(admin_client):
    r = admin_client.get("/page/dashboard")
    assert r.status_code == 200
    assert "Centro de Inteligencia Gerencial" in r.get_data(as_text=True)


def test_operativo_admin(admin_client, test_cliente):
    # Una operación nueva (estado 'verificar', fecha de hoy) debe reflejarse en el reporte
    admin_client.post("/api/transacciones", json={
        "id_usuario": test_cliente["id"], "tipo": "giro", "monto": 100,
        "remitente_dni": test_cliente["dni"], "remitente_nombre": test_cliente["nombreCompleto"],
        "destinatario_dni": "55667788", "destinatario_nombre": "Dest", "concepto": "SIG"})
    r = admin_client.get("/api/admin/reportes/operativo")
    assert r.status_code == 200
    body = r.get_json()
    assert body["success"] is True
    d = body["data"]
    for k in ("fecha", "total_transacciones", "icb", "alerta_icb", "ccd", "distribucion_estados", "detalle"):
        assert k in d
    assert d["total_transacciones"] >= 1 and d["distribucion_estados"]["verificar"] >= 1
    assert 0.0 <= d["icb"] <= 100.0
    assert {"total", "giro", "transferencia"} <= set(d["ccd"])


def test_operativo_filtros_y_fecha_invalida(admin_client):
    assert admin_client.get("/api/admin/reportes/operativo?estado=completado&tipo=giro").status_code == 200
    assert admin_client.get("/api/admin/reportes/operativo?fecha=basura").status_code == 400


def test_tactico_admin(admin_client):
    for dias in (30, 60, 90):
        r = admin_client.get(f"/api/admin/reportes/tactico?dias={dias}&monto_min=0")
        assert r.status_code == 200
        d = r.get_json()["data"]
        assert d["dias"] == dias
        for k in ("mcs", "tpt", "icc", "top_clientes"):
            assert k in d
        assert {"giro", "transferencia"} <= set(d["mcs"])
    assert admin_client.get("/api/admin/reportes/tactico?dias=abc").status_code == 400


def test_estrategico_admin(admin_client):
    r = admin_client.get("/api/admin/reportes/estrategico")
    assert r.status_code == 200
    d = r.get_json()["data"]
    for k in ("variacion_ingresos_pct", "serie_mensual", "tau"):
        assert k in d
    assert 0.0 <= d["tau"] <= 100.0


def test_proyeccion_admin(admin_client):
    r = admin_client.get("/api/admin/reportes/proyeccion?alpha=0.5&ventana_ma=2")
    assert r.status_code == 200
    d = r.get_json()["data"]
    for k in ("semanas", "historico", "suavizado", "media_movil", "proyeccion_siguiente_semana"):
        assert k in d
    assert d["alpha"] == 0.5
    assert admin_client.get("/api/admin/reportes/proyeccion?alpha=5").status_code == 400


def test_simulacion_admin(admin_client):
    r = admin_client.post(SIM_URL, json=SIM_BODY)
    assert r.status_code == 200
    d = r.get_json()["data"]
    for k in ("ingreso_actual", "ingreso_proyectado", "delta_soles", "delta_pct", "canales"):
        assert k in d
    assert {"giro", "transferencia"} <= set(d["canales"])
    assert admin_client.post(SIM_URL, json={**SIM_BODY, "tasa_giro": 0.9}).status_code == 400


# ---------------------------------------------------------------------
# Exportación
# ---------------------------------------------------------------------
def test_exportar_csv(admin_client):
    r = admin_client.get("/api/admin/reportes/exportar/csv?dias=30")
    assert r.status_code == 200
    assert r.headers["Content-Type"].startswith("text/csv")
    assert ".csv" in r.headers["Content-Disposition"] and "attachment" in r.headers["Content-Disposition"]
    assert r.data.startswith(b"\xef\xbb\xbf")   # BOM UTF-8 para Excel


def test_exportar_xlsx(admin_client):
    r = admin_client.get("/api/admin/reportes/exportar/xlsx?dias=30")
    assert r.status_code == 200
    assert "spreadsheetml" in r.headers["Content-Type"]
    assert ".xlsx" in r.headers["Content-Disposition"]
    assert r.data[:2] == b"PK"


def test_exportar_pdf(admin_client):
    r = admin_client.get("/api/admin/reportes/exportar/pdf?dias=30")
    assert r.status_code == 200
    assert r.headers["Content-Type"] == "application/pdf"
    assert ".pdf" in r.headers["Content-Disposition"]
    assert r.data.startswith(b"%PDF")


def test_exportar_formato_invalido(admin_client):
    assert admin_client.get("/api/admin/reportes/exportar/zip").status_code == 400


@pytest.mark.parametrize("periodo", ["dia", "7d", "30d", "90d", "historico"])
def test_operativo_periodo_admin(admin_client, periodo):
    r = admin_client.get(f"/api/admin/reportes/operativo?periodo={periodo}")
    assert r.status_code == 200
    d = r.get_json()["data"]
    assert d["periodo"] == periodo
    assert {"icb", "ccd", "distribucion_estados", "fecha_inicio", "fecha_fin"} <= set(d)


def test_operativo_periodo_amplio_no_reduce_el_total(admin_client):
    dia = admin_client.get("/api/admin/reportes/operativo").get_json()["data"]["total_transacciones"]
    hist = admin_client.get("/api/admin/reportes/operativo?periodo=historico&tipo=").get_json()["data"]
    assert hist["total_transacciones"] >= dia


def test_operativo_periodo_invalido_400(admin_client):
    assert admin_client.get("/api/admin/reportes/operativo?periodo=1y").status_code == 400


def test_exportar_xlsx_operativo_nombre_dinamico(admin_client):
    r = admin_client.get("/api/admin/reportes/exportar/xlsx?alcance=operativo&periodo=7d&estado=verificar")
    assert r.status_code == 200
    assert r.data[:2] == b"PK"
    cd = r.headers["Content-Disposition"]
    assert "Operativo" in cd and "7d" in cd


def test_exportar_pdf_tactico_nombre_dinamico(admin_client):
    r = admin_client.get("/api/admin/reportes/exportar/pdf?alcance=tactico&dias=60&tipo=giro")
    assert r.status_code == 200
    assert r.data.startswith(b"%PDF-")
    cd = r.headers["Content-Disposition"]
    assert "Tactico" in cd and "60d" in cd
