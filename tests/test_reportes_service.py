"""Pruebas unitarias puras del motor analítico del SIG (sin MySQL).

El DAO se sustituye por un doble en memoria y el reloj se fija a
2026-06-15 12:00 para que los cálculos sean deterministas.
"""
from datetime import datetime
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from app.services.reportes_service import ReportesService

AHORA = datetime(2026, 6, 15, 12, 0, 0)


class FakeDAO:
    """Doble del ReportesDAO: filtra por rango de fechas como lo haría el SQL."""

    def __init__(self, tx=None, usuarios=None):
        self.tx = tx or []
        self.usuarios = usuarios or []

    def obtener_transacciones_rango(self, fecha_inicio=None, fecha_fin=None):
        filas = []
        for t in self.tx:
            d = str(t["timestamp"])[:10]
            if fecha_inicio and d < fecha_inicio:
                continue
            if fecha_fin and d > fecha_fin:
                continue
            filas.append(dict(t))
        return filas

    def obtener_usuarios_resumen(self):
        return [dict(u) for u in self.usuarios]


def _tx(id_, ts, uid, tipo, monto, com, estado):
    return {
        "id": id_, "timestamp": ts, "id_usuario": uid, "tipo": tipo,
        "monto": Decimal(str(monto)), "comision": Decimal(str(com)), "estado": estado,
        "remitente_dni": f"8800{uid:04d}", "remitente_nombre": f"Cliente {uid}",
        "destinatario_dni": "55667788", "destinatario_nombre": "Dest",
        "banco_destino": "bcp",
    }


def _usuario(uid, rol="cliente"):
    return {"idUsuario": uid, "dni": f"8800{uid:04d}", "nombre": f"Cliente{uid}",
            "apellido_paterno": "Ap", "apellido_materno": "Am", "rol": rol,
            "estado": "activo", "fecha_registro": datetime(2026, 1, 1)}


def _servicio(tx=None, usuarios=None):
    return ReportesService(FakeDAO(tx, usuarios), MagicMock(), reloj=lambda: AHORA)


@pytest.fixture()
def svc():
    hoy = datetime(2026, 6, 15, 9, 0)
    tx = [
        # --- hoy (2026-06-15): 7 transacciones únicas ---
        _tx(1, hoy, 1, "giro", 100, 1.5, "completado"),
        _tx(2, hoy, 1, "transferencia", 150, 3, "completado"),
        _tx(3, hoy, 2, "giro", 50, 0.75, "verificar"),
        _tx(4, hoy, 2, "transferencia", 100, 2, "operacion"),
        _tx(5, hoy, 3, "giro", 300, 4.5, "pagado"),        # legado -> completado
        _tx(6, hoy, 3, "giro", 10, 0.15, "pendiente"),     # legado -> verificar
        _tx(7, hoy, 3, "giro", 10, 0.15, "rechazada"),
        _tx(1, hoy, 1, "giro", 100, 1.5, "completado"),    # duplicado exacto por id
        # --- histórico ---
        _tx(10, datetime(2026, 6, 1, 10), 4, "giro", 400, 6, "completado"),
        _tx(11, datetime(2026, 4, 1, 10), 4, "giro", 1000, 15, "completado"),
        _tx(12, datetime(2026, 5, 10, 10), 1, "giro", 1000, 10, "completado"),
    ]
    usuarios = [_usuario(i) for i in range(1, 6)] + [_usuario(6, rol="admin")]
    return _servicio(tx, usuarios)


# ---------------------------------------------------------------------
# Pipeline de limpieza
# ---------------------------------------------------------------------
def test_normaliza_estados_heredados_y_deduplica(svc):
    df = svc._preparar_dataframe_transacciones(svc.reportes_dao.obtener_transacciones_rango())
    estados = df.set_index("id")["estado_norm"]
    assert estados[5] == "completado"   # pagado
    assert estados[6] == "verificar"    # pendiente
    assert estados[3] == "verificar"
    assert df["id"].is_unique
    assert df["monto"].dtype == float


def test_pipeline_descarta_fechas_invalidas_y_normaliza_tipo():
    s = _servicio()
    sucia = {**_tx(2, datetime(2026, 6, 15), 1, " Giro ", 0, 0, "Completado"), "monto": "abc", "comision": None}
    filas = [_tx(1, "no-es-fecha", 1, "GIRO", 10, 0.15, "completado"), sucia]
    df = s._preparar_dataframe_transacciones(filas)
    assert list(df["id"]) == [2]
    assert df.loc[0, "tipo"] == "giro"
    assert df.loc[0, "monto"] == 0.0 and df.loc[0, "comision"] == 0.0
    assert df.loc[0, "estado_norm"] == "completado"


# ---------------------------------------------------------------------
# KPIs operativos: ICB y CCD
# ---------------------------------------------------------------------
def test_icb_y_alerta(svc):
    r = svc.obtener_reporte_operativo()
    assert r["total_transacciones"] == 7
    assert r["icb"] == 28.57          # 2 verificar / 7
    assert r["alerta_icb"] is True
    assert r["distribucion_estados"] == {
        "verificar": 2, "operacion": 1, "completado": 3, "rechazada": 1}


def test_icb_bajo_meta_sin_alerta():
    hoy = datetime(2026, 6, 15, 9)
    tx = [_tx(i, hoy, 1, "giro", 10, 0.15, "completado") for i in range(1, 10)]
    tx.append(_tx(99, hoy, 1, "giro", 10, 0.15, "verificar"))
    r = _servicio(tx).obtener_reporte_operativo()
    assert r["icb"] == 10.0 and r["alerta_icb"] is True   # el umbral es >= 10
    tx.append(_tx(100, hoy, 1, "giro", 10, 0.15, "completado"))
    r = _servicio(tx).obtener_reporte_operativo()
    assert r["icb"] == 9.09 and r["alerta_icb"] is False


def test_ccd_total_y_desglose(svc):
    ccd = svc.obtener_reporte_operativo()["ccd"]
    assert ccd["giro"] == {"monto": 400.0, "comision": 6.0, "total": 406.0, "cantidad": 2}
    assert ccd["transferencia"] == {"monto": 150.0, "comision": 3.0, "total": 153.0, "cantidad": 1}
    assert ccd["total"] == 559.0


def test_filtro_estado_solo_afecta_detalle(svc):
    r = svc.obtener_reporte_operativo(estado="verificar")
    assert {d["id"] for d in r["detalle"]} == {3, 6}
    assert r["icb"] == 28.57 and r["total_transacciones"] == 7


def test_operativo_fecha_invalida(svc):
    with pytest.raises(ValueError):
        svc.obtener_reporte_operativo(fecha="no-es-fecha")


# ---------------------------------------------------------------------
# KPIs tácticos: MCS, TPT, ICC
# ---------------------------------------------------------------------
def test_mcs_tpt_y_pareto(svc):
    r = svc.obtener_reporte_tactico(dias=30)
    # Completados en 30 días: ids 1, 2, 5, 10 (el id 11 de abril queda fuera)
    assert r["total_operaciones"] == 4
    assert r["mcs"]["giro"] == {"monto": 800.0, "comision": 12.0, "cantidad": 3}
    assert r["mcs"]["transferencia"] == {"monto": 150.0, "comision": 3.0, "cantidad": 1}
    assert r["tpt"] == 237.5
    assert r["icc"] == 100.0          # solo 3 clientes activos: el Top 10 abarca todo
    top = r["top_clientes"]
    assert [c["id_usuario"] for c in top] == [4, 3, 1]
    assert [c["total_monto"] for c in top] == [400.0, 300.0, 250.0]
    assert [c["porcentaje_acumulado"] for c in top] == [42.11, 73.68, 100.0]
    assert top[0]["dni"] == "88000004" and top[0]["cantidad_tx"] == 1


def test_icc_top10_con_mas_de_diez_clientes():
    hoy = datetime(2026, 6, 15, 9)
    tx = [_tx(i, hoy, i, "giro", 100, 1.5, "completado") for i in range(1, 13)]
    r = _servicio(tx, [_usuario(i) for i in range(1, 13)]).obtener_reporte_tactico(30)
    assert len(r["top_clientes"]) == 10
    assert r["icc"] == 83.33          # 1000 / 1200


def test_tactico_monto_min_y_tipo(svc):
    r = svc.obtener_reporte_tactico(dias=30, monto_min=200)
    assert r["total_operaciones"] == 2 and r["tpt"] == 350.0
    r = svc.obtener_reporte_tactico(dias=30, tipo="transferencia")
    assert r["total_operaciones"] == 1 and r["tpt"] == 150.0
    assert svc.obtener_reporte_tactico(dias=90)["total_operaciones"] == 6  # incluye abril y mayo


@pytest.mark.parametrize("dias", [0, -5, "abc", None])
def test_tactico_dias_invalidos(svc, dias):
    with pytest.raises(ValueError):
        svc.obtener_reporte_tactico(dias=dias)


# ---------------------------------------------------------------------
# KPIs estratégicos: variación mensual y TAU
# ---------------------------------------------------------------------
def test_variacion_mensual_y_serie(svc):
    r = svc.obtener_reporte_estrategico()
    assert r["mes_actual"] == "2026-06"
    assert [(m["mes"], m["comisiones"]) for m in r["serie_mensual"]] == [
        ("2026-04", 15.0), ("2026-05", 10.0), ("2026-06", 15.0)]
    assert r["variacion_ingresos_pct"] == 50.0   # MTD: 1-15 jun (15) vs 1-15 may (10)
    assert r["rango_comparado"] == {
        "actual": {"desde": "2026-06-01", "hasta": "2026-06-15"},
        "anterior": {"desde": "2026-05-01", "hasta": "2026-05-15"}}


def test_variacion_mtd_ignora_dias_posteriores_del_mes_anterior():
    tx = [
        _tx(1, datetime(2026, 6, 10, 9), 1, "giro", 100, 10, "completado"),
        _tx(2, datetime(2026, 5, 12, 9), 1, "giro", 100, 5, "completado"),    # dentro del tramo 1-15
        _tx(3, datetime(2026, 5, 20, 9), 1, "giro", 1000, 90, "completado"),  # fuera: no cuenta
    ]
    r = _servicio(tx, [_usuario(1)]).obtener_reporte_estrategico()
    assert r["variacion_ingresos_pct"] == 100.0   # (10 - 5) / 5


def test_variacion_mtd_ajusta_al_ultimo_dia_del_mes_anterior():
    tx = [
        _tx(1, datetime(2026, 3, 31, 9), 1, "giro", 100, 6, "completado"),
        _tx(2, datetime(2026, 2, 28, 9), 1, "giro", 100, 4, "completado"),
    ]
    s = ReportesService(FakeDAO(tx, [_usuario(1)]), MagicMock(), reloj=lambda: datetime(2026, 3, 31, 12))
    r = s.obtener_reporte_estrategico()
    assert r["rango_comparado"]["anterior"] == {"desde": "2026-02-01", "hasta": "2026-02-28"}
    assert r["variacion_ingresos_pct"] == 50.0


def test_tau_solo_cuenta_clientes(svc):
    r = svc.obtener_reporte_estrategico()
    # 5 clientes (el admin no cuenta); activos con >= 1 completado: 1, 3, 4
    assert r["clientes_registrados"] == 5 and r["clientes_activos"] == 3
    assert r["tau"] == 60.0


def test_variacion_nula_con_un_solo_mes_o_mes_previo_sin_ventas():
    hoy = datetime(2026, 6, 15, 9)
    r = _servicio([_tx(1, hoy, 1, "giro", 100, 1.5, "completado")], [_usuario(1)]).obtener_reporte_estrategico()
    assert r["variacion_ingresos_pct"] is None
    assert r["tau"] == 100.0


# ---------------------------------------------------------------------
# Proyección de liquidez (suavizado exponencial + media móvil)
# ---------------------------------------------------------------------
def test_suavizado_exponencial_formula():
    niveles = ReportesService._suavizado_exponencial([100, 200, 300], 0.3)
    assert niveles == pytest.approx([100.0, 130.0, 181.0])   # L^1 = L1; a*L + (1-a)*L^


def test_proyeccion_semanal_y_media_movil():
    tx = [_tx(1, datetime(2026, 6, 1, 10), 1, "giro", 100, 1.5, "completado"),
          _tx(2, datetime(2026, 6, 8, 10), 1, "giro", 200, 3, "completado"),
          _tx(3, datetime(2026, 6, 15, 10), 1, "giro", 300, 4.5, "completado"),
          _tx(4, datetime(2026, 6, 15, 11), 1, "giro", 999, 9, "rechazada")]   # no cuenta
    r = _servicio(tx).obtener_proyeccion_liquidez(alpha=0.3, ventana_ma=3)
    assert r["historico"] == [100.0, 200.0, 300.0]
    assert r["suavizado"] == [100.0, 130.0, 181.0]
    assert r["media_movil"] == [None, None, 200.0]
    assert r["proyeccion_siguiente_semana"] == 181.0


def test_proyeccion_rellena_semanas_sin_movimiento():
    tx = [_tx(1, datetime(2026, 6, 1, 10), 1, "giro", 100, 1.5, "completado"),
          _tx(2, datetime(2026, 6, 15, 10), 1, "giro", 300, 4.5, "completado")]
    r = _servicio(tx).obtener_proyeccion_liquidez(alpha=0.5, ventana_ma=2)
    assert r["historico"] == [100.0, 0.0, 300.0]
    assert r["suavizado"] == [100.0, 50.0, 175.0]


@pytest.mark.parametrize("alpha,ventana", [(0, 3), (1, 3), (1.5, 3), (-0.1, 3), ("x", 3), (0.3, 0), (0.3, "y")])
def test_proyeccion_parametros_invalidos(svc, alpha, ventana):
    with pytest.raises(ValueError):
        svc.obtener_proyeccion_liquidez(alpha=alpha, ventana_ma=ventana)


# ---------------------------------------------------------------------
# Simulador de sensibilidad tarifaria
# ---------------------------------------------------------------------
def test_simulacion_tarifaria(svc):
    r = svc.simular_sensibilidad_tarifaria(0.02, 0.01, dias=30)
    giro, transf = r["canales"]["giro"], r["canales"]["transferencia"]
    assert (giro["ingreso_actual"], giro["ingreso_proyectado"]) == (12.0, 16.0)
    assert (giro["delta_soles"], giro["delta_pct"]) == (4.0, 33.33)
    assert (transf["ingreso_actual"], transf["ingreso_proyectado"]) == (3.0, 1.5)
    assert (transf["delta_soles"], transf["delta_pct"]) == (-1.5, -50.0)
    assert (r["ingreso_actual"], r["ingreso_proyectado"]) == (15.0, 17.5)
    assert (r["delta_soles"], r["delta_pct"]) == (2.5, 16.67)


@pytest.mark.parametrize("giro,transf", [(-0.01, 0.02), (0.3, 0.02), (0.02, 0.26), ("a", 0.02), (float("nan"), 0.02)])
def test_simulacion_tasas_invalidas(svc, giro, transf):
    with pytest.raises(ValueError):
        svc.simular_sensibilidad_tarifaria(giro, transf)


# ---------------------------------------------------------------------
# Casos borde: base vacía y divisores en cero
# ---------------------------------------------------------------------
def test_base_vacia_no_lanza_y_devuelve_ceros():
    s = _servicio()
    op = s.obtener_reporte_operativo()
    assert op["icb"] == 0.0 and op["alerta_icb"] is False and op["ccd"]["total"] == 0.0
    assert op["detalle"] == [] and sum(op["distribucion_estados"].values()) == 0

    tac = s.obtener_reporte_tactico()
    assert tac["tpt"] == 0.0 and tac["icc"] == 0.0 and tac["top_clientes"] == []

    est = s.obtener_reporte_estrategico()
    assert est["tau"] == 0.0 and est["variacion_ingresos_pct"] is None and est["serie_mensual"] == []

    proy = s.obtener_proyeccion_liquidez()
    assert proy["proyeccion_siguiente_semana"] is None and proy["historico"] == []

    sim = s.simular_sensibilidad_tarifaria(0.015, 0.02)
    assert sim["ingreso_actual"] == 0.0 and sim["delta_pct"] is None
    assert s.obtener_detalle_transacciones() == []
    assert s.obtener_datos_exportacion()["detalle"] == []


def test_tau_sin_clientes_registrados():
    r = _servicio([], [_usuario(1, rol="admin")]).obtener_reporte_estrategico()
    assert r["tau"] == 0.0 and r["clientes_registrados"] == 0


# ---------------------------------------------------------------------
# Operativo con parámetro `periodo` (dia / 7d / 30d / 90d / historico)
# ---------------------------------------------------------------------
def test_periodo_dia_es_el_comportamiento_por_defecto(svc):
    r = svc.obtener_reporte_operativo(periodo="dia")
    assert r["total_transacciones"] == 7 and r["icb"] == 28.57
    assert r["periodo"] == "dia" and r["fecha_inicio"] == r["fecha_fin"] == "2026-06-15"


def test_periodo_7d_solo_incluye_la_ultima_semana(svc):
    r = svc.obtener_reporte_operativo(periodo="7d")
    assert r["total_transacciones"] == 7          # 01/06 queda fuera
    assert (r["fecha_inicio"], r["fecha_fin"]) == ("2026-06-09", "2026-06-15")


def test_periodo_30d_amplia_distribucion_icb_y_ccd(svc):
    r = svc.obtener_reporte_operativo(periodo="30d")
    assert r["total_transacciones"] == 8          # suma el id 10 (01/06); 10/05 queda fuera
    assert r["distribucion_estados"] == {"verificar": 2, "operacion": 1, "completado": 4, "rechazada": 1}
    assert r["icb"] == 25.0                       # 2 / 8
    assert r["ccd"]["giro"]["total"] == 406.0 + 406.0   # 400 + 6 de hoy y del 01/06
    assert r["ccd"]["total"] == 965.0


def test_periodo_90d_y_historico(svc):
    r90 = svc.obtener_reporte_operativo(periodo="90d")
    assert r90["total_transacciones"] == 10 and r90["fecha_inicio"] == "2026-03-18"
    rh = svc.obtener_reporte_operativo(periodo="historico")
    assert rh["total_transacciones"] == 10
    assert rh["fecha_inicio"] is None and rh["fecha_fin"] is None
    assert rh["distribucion_estados"]["completado"] == 6      # incluye 01/04 y 10/05


def test_periodo_conserva_filtros_de_tipo_y_estado(svc):
    r = svc.obtener_reporte_operativo(periodo="30d", tipo="transferencia", estado="operacion")
    assert r["total_transacciones"] == 2
    assert [d["id"] for d in r["detalle"]] == [4]


def test_periodo_invalido_lanza_valueerror(svc):
    with pytest.raises(ValueError):
        svc.obtener_reporte_operativo(periodo="1y")


def test_periodo_historico_con_base_vacia():
    r = _servicio().obtener_reporte_operativo(periodo="historico")
    assert r["total_transacciones"] == 0 and r["icb"] == 0.0 and r["ccd"]["total"] == 0.0


# ---------------------------------------------------------------------
# Exportación por alcance (Fase 4)
# ---------------------------------------------------------------------
def test_exportacion_operativo_7d_incluye_todos_los_estados(svc):
    d = svc.obtener_datos_exportacion(alcance="operativo", periodo="7d")
    assert {"verificar", "operacion", "completado", "rechazada"} <= {t["estado"] for t in d["detalle"]}


def test_exportacion_filtra_por_estado_verificar(svc):
    d = svc.obtener_datos_exportacion(alcance="operativo", periodo="7d", estado="verificar")
    assert d["detalle"] and {t["estado"] for t in d["detalle"]} == {"verificar"}


@pytest.mark.parametrize("alcance", ["operativo", "tactico", "consolidado"])
@pytest.mark.parametrize("detalle", [True, False])
def test_generadores_producen_archivos_validos(svc, alcance, detalle):
    from app.services.exportacion_service import ExportacionService
    datos = svc.obtener_datos_exportacion(alcance=alcance, periodo="7d", incluir_detalle=detalle)
    exp = ExportacionService()
    assert exp.generar_xlsx(datos)[:2] == b"PK"
    assert exp.generar_pdf_ejecutivo(datos).startswith(b"%PDF")
    assert exp.generar_csv(datos).startswith(b"\xef\xbb\xbf")
    if not detalle:
        assert datos["detalle"] == []
