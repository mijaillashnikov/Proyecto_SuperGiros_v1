"""Motor analítico del SIG (Pandas / NumPy, todo en memoria).

Capa de servicio: no contiene SQL (lo obtiene del DAO inyectado) ni lógica
HTTP. Todos los métodos son defensivos: base vacía, un único mes o divisores
en cero devuelven 0.0 / None, nunca ZeroDivisionError.
"""
from datetime import datetime
from typing import Callable, Optional

import numpy as np
import pandas as pd

from app.dao.reportes_dao import ReportesDAO
from app.services.configuracion_service import ConfiguracionService

COLUMNAS_TX = [
    "id", "timestamp", "id_usuario", "tipo", "monto", "comision", "estado",
    "remitente_dni", "remitente_nombre", "destinatario_dni",
    "destinatario_nombre", "banco_destino",
]
ESTADOS = ["verificar", "operacion", "completado", "rechazada"]
TIPOS = ["giro", "transferencia"]
MAPA_ESTADOS = {"pendiente": "verificar", "pagado": "completado"}
UMBRAL_ICB = 10.0
PERIODOS = {"dia": 1, "7d": 7, "30d": 30, "90d": 90, "historico": None}
TASA_MAX = 0.25
ALCANCES = {
    "operativo": "Operativo", "tactico": "Táctico", "estrategico": "Estratégico",
    "proyeccion": "Proyección", "consolidado": "Consolidado Ejecutivo",
}
PERIODOS_TXT = {"dia": "Día", "7d": "Últimos 7 días", "30d": "Últimos 30 días",
                "90d": "Últimos 90 días", "historico": "Histórico completo"}


def _f(valor, decimales: int = 2) -> float:
    """float seguro y redondeado (NaN/inf/None -> 0.0)."""
    try:
        v = float(valor)
    except (TypeError, ValueError):
        return 0.0
    if not np.isfinite(v):
        return 0.0
    return round(v, decimales)


def _pct(numerador, denominador) -> float:
    """Porcentaje con divisor protegido (0.0 si denominador == 0)."""
    if not denominador:
        return 0.0
    return _f(numerador / denominador * 100.0)


class ReportesService:
    def __init__(
        self,
        reportes_dao: Optional[ReportesDAO] = None,
        config_service: Optional[ConfiguracionService] = None,
        reloj: Callable[[], datetime] = datetime.now,
    ):
        self.reportes_dao = reportes_dao or ReportesDAO()
        self.config_service = config_service or ConfiguracionService()
        self._reloj = reloj  # inyectable para pruebas deterministas

    # ------------------------------------------------------------------
    # Pipeline de limpieza (CRISP-DM: preparación de datos)
    # ------------------------------------------------------------------
    def _preparar_dataframe_transacciones(self, filas) -> pd.DataFrame:
        df = pd.DataFrame(list(filas or []))
        if df.empty:
            df = pd.DataFrame(columns=COLUMNAS_TX)
        for c in COLUMNAS_TX:
            if c not in df.columns:
                df[c] = None

        df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
        df = df.dropna(subset=["timestamp"]).copy()
        for c in ("monto", "comision"):
            df[c] = pd.to_numeric(df[c].astype(object), errors="coerce").fillna(0.0).astype(float)
        df["tipo"] = df["tipo"].astype(str).str.strip().str.lower()
        estado = df["estado"].astype(str).str.strip().str.lower()
        df["estado_norm"] = estado.replace(MAPA_ESTADOS)
        df = df.drop_duplicates(subset="id", keep="first").copy()
        df["id_usuario"] = pd.to_numeric(df["id_usuario"], errors="coerce")
        df["fecha"] = df["timestamp"].dt.normalize()
        return df.reset_index(drop=True)

    def _cargar_tx(self, fecha_inicio=None, fecha_fin=None) -> pd.DataFrame:
        return self._preparar_dataframe_transacciones(
            self.reportes_dao.obtener_transacciones_rango(fecha_inicio, fecha_fin)
        )

    def _hoy(self) -> pd.Timestamp:
        return pd.Timestamp(self._reloj()).normalize()

    @staticmethod
    def _filtrar_tipo(df: pd.DataFrame, tipo: Optional[str]) -> pd.DataFrame:
        if tipo:
            return df[df["tipo"] == str(tipo).strip().lower()]
        return df

    def _completados_ventana(self, dias: int, tipo=None, monto_min=0.0) -> pd.DataFrame:
        hoy = self._hoy()
        inicio = hoy - pd.Timedelta(days=dias)
        df = self._cargar_tx(inicio.strftime("%Y-%m-%d"), hoy.strftime("%Y-%m-%d"))
        df = self._filtrar_tipo(df, tipo)
        return df[(df["estado_norm"] == "completado") & (df["monto"] >= float(monto_min or 0))]

    @staticmethod
    def _validar_dias(dias) -> int:
        try:
            dias = int(dias)
        except (TypeError, ValueError):
            raise ValueError("'dias' debe ser un entero")
        if dias <= 0:
            raise ValueError("'dias' debe ser mayor a 0")
        return dias

    def _df_operativo(self, periodo, fecha, tipo):
        """DataFrame operativo ya filtrado por periodo/fecha/tipo (todos los estados)."""
        periodo = str(periodo or "dia").strip().lower()
        if periodo not in PERIODOS:
            raise ValueError("'periodo' debe ser: " + ", ".join(PERIODOS))
        fecha = fecha or self._hoy().strftime("%Y-%m-%d")
        try:
            dia = pd.Timestamp(fecha).normalize()
        except (ValueError, TypeError):
            raise ValueError("'fecha' debe tener formato YYYY-MM-DD")
        fecha = dia.strftime("%Y-%m-%d")

        if periodo == "dia":
            desde = hasta = fecha
            df = self._cargar_tx(fecha, fecha)
            df = df[df["fecha"] == dia]
        else:
            # Rango [hoy-(n-1), hoy] (n días calendario) o todo el histórico.
            hoy = self._hoy()
            n = PERIODOS[periodo]
            desde = (hoy - pd.Timedelta(days=n - 1)).strftime("%Y-%m-%d") if n else None
            hasta = hoy.strftime("%Y-%m-%d") if n else None
            df = self._cargar_tx(desde, hasta)
        return self._filtrar_tipo(df, tipo), fecha, periodo, desde, hasta

    # ------------------------------------------------------------------
    # Nivel operativo: ICB, CCD, distribución de estados
    # ------------------------------------------------------------------
    def obtener_reporte_operativo(self, fecha=None, estado=None, tipo=None, periodo="dia") -> dict:
        df, fecha, periodo, desde, hasta = self._df_operativo(periodo, fecha, tipo)

        total = len(df)
        verificar = int((df["estado_norm"] == "verificar").sum())
        icb = _pct(verificar, total)

        comp = df[df["estado_norm"] == "completado"]
        desglose = {}
        for t in TIPOS:
            sub = comp[comp["tipo"] == t]
            monto, com = _f(sub["monto"].sum()), _f(sub["comision"].sum())
            desglose[t] = {"monto": monto, "comision": com, "total": _f(monto + com), "cantidad": len(sub)}
        ccd_total = _f(sum(d["total"] for d in desglose.values()))

        distribucion = {e: int((df["estado_norm"] == e).sum()) for e in ESTADOS}

        detalle_df = df if not estado else df[df["estado_norm"] == str(estado).strip().lower()]
        detalle = [
            {
                "id": int(r.id), "timestamp": r.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                "tipo": r.tipo, "monto": _f(r.monto), "comision": _f(r.comision),
                "estado": r.estado_norm,
            }
            for r in detalle_df.itertuples()
        ]
        return {
            "fecha": fecha,
            "periodo": periodo,
            "fecha_inicio": desde,
            "fecha_fin": hasta,
            "total_transacciones": total,
            "icb": icb,
            "alerta_icb": icb >= UMBRAL_ICB,
            "meta_icb": UMBRAL_ICB,
            "ccd": {"total": ccd_total, **desglose},
            "distribucion_estados": distribucion,
            "detalle": detalle,
        }

    # ------------------------------------------------------------------
    # Nivel táctico: MCS, TPT, ICC (Top 10 / Pareto)
    # ------------------------------------------------------------------
    def obtener_reporte_tactico(self, dias=30, tipo=None, monto_min=0) -> dict:
        dias = self._validar_dias(dias)
        try:
            monto_min = float(monto_min or 0)
        except (TypeError, ValueError):
            raise ValueError("'monto_min' debe ser numérico")
        df = self._completados_ventana(dias, tipo, monto_min)

        mcs = {}
        for t in TIPOS:
            sub = df[df["tipo"] == t]
            mcs[t] = {
                "monto": _f(sub["monto"].sum()),
                "comision": _f(sub["comision"].sum()),
                "cantidad": len(sub),
            }

        n = len(df)
        tpt = _f(df["monto"].sum() / n) if n else 0.0

        total_monto = float(df["monto"].sum())
        top = []
        icc = 0.0
        if n:
            g = (
                df.groupby("id_usuario")
                .agg(total_monto=("monto", "sum"), cantidad_tx=("id", "count"),
                     nombre_tx=("remitente_nombre", "first"), dni_tx=("remitente_dni", "first"))
                .sort_values("total_monto", ascending=False)
                .head(10)
            )
            usuarios = self._mapa_usuarios()
            acumulado = g["total_monto"].cumsum()
            for (uid, r), acum in zip(g.iterrows(), acumulado):
                u = usuarios.get(int(uid), {})
                top.append({
                    "id_usuario": int(uid),
                    "nombre": u.get("nombre") or (r["nombre_tx"] if isinstance(r["nombre_tx"], str) else ""),
                    "dni": u.get("dni") or (r["dni_tx"] if isinstance(r["dni_tx"], str) else ""),
                    "total_monto": _f(r["total_monto"]),
                    "cantidad_tx": int(r["cantidad_tx"]),
                    "porcentaje_acumulado": _pct(acum, total_monto),
                })
            icc = _pct(float(g["total_monto"].sum()), total_monto)

        return {
            "dias": dias,
            "mcs": mcs,
            "tpt": tpt,
            "total_operaciones": n,
            "total_monto": _f(total_monto),
            "icc": icc,
            "top_clientes": top,
        }

    def _mapa_usuarios(self) -> dict:
        mapa = {}
        for u in self.reportes_dao.obtener_usuarios_resumen() or []:
            partes = [u.get("nombre"), u.get("apellido_paterno"), u.get("apellido_materno")]
            mapa[int(u["idUsuario"])] = {
                "nombre": " ".join(p.strip() for p in partes if p and str(p).strip()),
                "dni": u.get("dni") or "",
            }
        return mapa

    # ------------------------------------------------------------------
    # Nivel estratégico: variación mensual de comisiones y TAU
    # ------------------------------------------------------------------
    def obtener_reporte_estrategico(self) -> dict:
        df = self._cargar_tx()
        comp = df[df["estado_norm"] == "completado"]
        mes_actual = self._hoy().to_period("M")

        serie = []
        variacion = None
        rango_comparado = None
        if not comp.empty:
            mensual = comp.groupby(comp["timestamp"].dt.to_period("M")).agg(
                comisiones=("comision", "sum"), volumen=("monto", "sum"), cantidad=("id", "count")
            )
            rango = pd.period_range(mensual.index.min(), max(mensual.index.max(), mes_actual), freq="M")
            mensual = mensual.reindex(rango, fill_value=0.0)
            serie = [
                {"mes": str(p), "comisiones": _f(r.comisiones), "volumen": _f(r.volumen),
                 "cantidad": int(r.cantidad)}
                for p, r in mensual.iterrows()
            ]
            # Month-to-Date: día 1..hoy del mes actual vs día 1..mismo día del mes anterior
            # (acotado al último día del mes anterior si este tiene menos días).
            hoy = self._hoy()
            previo = mes_actual - 1
            dia_corte = min(hoy.day, previo.days_in_month)
            ini_act, fin_act = mes_actual.start_time.normalize(), hoy
            ini_prev = previo.start_time.normalize()
            fin_prev = ini_prev + pd.Timedelta(days=dia_corte - 1)
            rango_comparado = {
                "actual": {"desde": ini_act.strftime("%Y-%m-%d"), "hasta": fin_act.strftime("%Y-%m-%d")},
                "anterior": {"desde": ini_prev.strftime("%Y-%m-%d"), "hasta": fin_prev.strftime("%Y-%m-%d")},
            }
            act = float(comp.loc[(comp["fecha"] >= ini_act) & (comp["fecha"] <= fin_act), "comision"].sum())
            ant = float(comp.loc[(comp["fecha"] >= ini_prev) & (comp["fecha"] <= fin_prev), "comision"].sum())
            if ant > 0:
                variacion = _f((act - ant) / ant * 100)

        clientes = [u for u in (self.reportes_dao.obtener_usuarios_resumen() or [])
                    if str(u.get("rol", "")).strip().lower() == "cliente"]
        ids_clientes = {int(u["idUsuario"]) for u in clientes}
        activos = ids_clientes & {int(x) for x in comp["id_usuario"].dropna().unique()}
        return {
            "mes_actual": str(mes_actual),
            "variacion_ingresos_pct": variacion,
            "rango_comparado": rango_comparado,
            "serie_mensual": serie,
            "tau": _pct(len(activos), len(ids_clientes)),
            "clientes_registrados": len(ids_clientes),
            "clientes_activos": len(activos),
        }

    # ------------------------------------------------------------------
    # Consolidado para exportación (CSV / XLSX / PDF)
    # ------------------------------------------------------------------
    def obtener_detalle_transacciones(self, dias=30) -> list:
        """Todas las transacciones (cualquier estado) de la ventana [hoy-dias, hoy]."""
        dias = self._validar_dias(dias)
        hoy = self._hoy()
        df = self._cargar_tx((hoy - pd.Timedelta(days=dias)).strftime("%Y-%m-%d"),
                             hoy.strftime("%Y-%m-%d"))
        return [
            {
                "id": int(r.id), "timestamp": r.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                "tipo": r.tipo, "estado": r.estado_norm, "monto": _f(r.monto),
                "comision": _f(r.comision), "remitente_dni": r.remitente_dni or "",
                "remitente_nombre": r.remitente_nombre or "",
                "destinatario_dni": r.destinatario_dni or "",
                "destinatario_nombre": r.destinatario_nombre or "",
                "banco_destino": r.banco_destino or "",
            }
            for r in df.itertuples()
        ]

    @staticmethod
    def _detalle_desde_df(df) -> list:
        return [
            {
                "id": int(r.id), "timestamp": r.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                "tipo": r.tipo, "estado": r.estado_norm, "monto": _f(r.monto),
                "comision": _f(r.comision), "remitente_dni": r.remitente_dni or "",
                "remitente_nombre": r.remitente_nombre or "",
                "destinatario_dni": r.destinatario_dni or "",
                "destinatario_nombre": r.destinatario_nombre or "",
                "banco_destino": r.banco_destino or "",
            }
            for r in df.itertuples()
        ]

    def obtener_datos_exportacion(self, dias=30, alcance="consolidado", periodo="dia", fecha=None,
                                  tipo=None, estado=None, monto_min=0, incluir_detalle=True) -> dict:
        alcance = str(alcance or "consolidado").strip().lower()
        if alcance not in ALCANCES:
            raise ValueError("'alcance' debe ser: " + ", ".join(ALCANCES))
        dias = self._validar_dias(dias)
        tipo = str(tipo).strip().lower() if tipo else None
        if tipo and tipo not in TIPOS:
            raise ValueError("'tipo' debe ser: " + ", ".join(TIPOS))
        estado = str(estado).strip().lower() if estado else None
        if estado and estado not in ESTADOS:
            raise ValueError("'estado' debe ser: " + ", ".join(ESTADOS))
        try:
            monto_min = float(monto_min or 0)
        except (TypeError, ValueError):
            raise ValueError("'monto_min' debe ser numérico")
        periodo = str(periodo or "dia").strip().lower()

        datos = {
            "generado": self._reloj().strftime("%Y-%m-%d %H:%M:%S"),
            "dias": dias,
            "alcance_key": alcance,
            "incluir_detalle": bool(incluir_detalle),
        }
        filtros = {}
        detalle_df = None
        if alcance in ("operativo", "consolidado"):
            datos["operativo"] = self.obtener_reporte_operativo(
                fecha=fecha, tipo=tipo, periodo=periodo,
                estado=estado if alcance == "operativo" else None)
            op = datos["operativo"]
            if alcance == "operativo":
                filtros["Periodo"] = (f"Día {op['fecha']}" if op["periodo"] == "dia"
                                      else PERIODOS_TXT[op["periodo"]])
                filtros["Tipo"] = tipo.capitalize() if tipo else "Todos"
                filtros["Estado"] = estado.capitalize() if estado else "Todos"
                if incluir_detalle:
                    detalle_df, *_ = self._df_operativo(periodo, fecha, tipo)
                    if estado:
                        detalle_df = detalle_df[detalle_df["estado_norm"] == estado]
        if alcance in ("tactico", "consolidado"):
            datos["tactico"] = self.obtener_reporte_tactico(
                dias=dias, tipo=tipo, monto_min=monto_min if alcance == "tactico" else 0)
            if alcance == "tactico":
                filtros["Periodo"] = f"Últimos {dias} días"
                filtros["Tipo"] = tipo.capitalize() if tipo else "Todos"
                filtros["Monto mínimo"] = f"S/ {monto_min:,.2f}"
                if incluir_detalle:
                    detalle_df = self._completados_ventana(dias, tipo, monto_min)
        if alcance in ("estrategico", "consolidado"):
            datos["estrategico"] = self.obtener_reporte_estrategico()
        if alcance in ("proyeccion", "consolidado"):
            datos["proyeccion"] = self.obtener_proyeccion_liquidez()
        if alcance == "consolidado":
            op = datos["operativo"]
            filtros["Operativo"] = (f"Día {op['fecha']}" if op["periodo"] == "dia"
                                    else PERIODOS_TXT[op["periodo"]])
            filtros["Táctico"] = f"Últimos {dias} días"
            filtros["Tipo"] = tipo.capitalize() if tipo else "Todos"
            if estado:
                filtros["Estado"] = estado.capitalize()
            if incluir_detalle:
                hoy = self._hoy()
                detalle_df = self._cargar_tx((hoy - pd.Timedelta(days=dias)).strftime("%Y-%m-%d"),
                                             hoy.strftime("%Y-%m-%d"))
                detalle_df = self._filtrar_tipo(detalle_df, tipo)
                if estado:
                    detalle_df = detalle_df[detalle_df["estado_norm"] == estado]
        if alcance in ("estrategico", "proyeccion"):
            filtros["Periodo"] = "Histórico completo"

        datos["detalle"] = self._detalle_desde_df(detalle_df) if detalle_df is not None else []
        datos["metadatos"] = {
            "fecha_generacion": self._reloj().strftime("%d/%m/%Y %H:%M"),
            "alcance": ALCANCES[alcance],
            "filtros_aplicados": filtros,
            "total_registros_detalle": len(datos["detalle"]),
        }
        return datos

    # ------------------------------------------------------------------
    # Analítica predictiva
    # ------------------------------------------------------------------
    @staticmethod
    def _suavizado_exponencial(serie, alpha: float) -> list:
        """nivel_1 = L_1; nivel_t = a*L_t + (1-a)*nivel_{t-1}.

        nivel_t equivale a L^_{t+1}; el último nivel es la proyección.
        """
        niveles = []
        for i, valor in enumerate(serie):
            niveles.append(float(valor) if i == 0 else alpha * float(valor) + (1 - alpha) * niveles[-1])
        return niveles

    def obtener_proyeccion_liquidez(self, alpha=0.3, ventana_ma=3) -> dict:
        try:
            alpha = float(alpha)
            ventana_ma = int(ventana_ma)
        except (TypeError, ValueError):
            raise ValueError("'alpha' debe ser numérico y 'ventana_ma' entero")
        if not 0 < alpha < 1:
            raise ValueError("'alpha' debe estar en el intervalo (0, 1)")
        if ventana_ma < 1:
            raise ValueError("'ventana_ma' debe ser >= 1")

        df = self._cargar_tx()
        comp = df[df["estado_norm"] == "completado"]
        base = {"alpha": alpha, "ventana_ma": ventana_ma}
        if comp.empty:
            return {**base, "semanas": [], "historico": [], "suavizado": [],
                    "media_movil": [], "proyeccion_siguiente_semana": None}

        semanal = comp.set_index("timestamp")["monto"].resample("W").sum()  # semanas vacías = 0
        niveles = self._suavizado_exponencial(semanal.values, alpha)
        ma = semanal.rolling(window=ventana_ma).mean()
        return {
            **base,
            "semanas": [d.strftime("%Y-%m-%d") for d in semanal.index],
            "historico": [_f(v) for v in semanal.values],
            "suavizado": [_f(v) for v in niveles],
            "media_movil": [None if pd.isna(v) else _f(v) for v in ma.values],
            "proyeccion_siguiente_semana": _f(niveles[-1]),
        }

    def simular_sensibilidad_tarifaria(self, tasa_giro, tasa_transferencia, dias=30) -> dict:
        try:
            tasa_giro, tasa_transferencia = float(tasa_giro), float(tasa_transferencia)
        except (TypeError, ValueError):
            raise ValueError("Las tasas deben ser numéricas")
        for t in (tasa_giro, tasa_transferencia):
            if not (0 <= t <= TASA_MAX):  # también rechaza NaN
                raise ValueError(f"Las tasas deben estar entre 0 y {TASA_MAX}")
        dias = self._validar_dias(dias)

        df = self._completados_ventana(dias)
        nuevas = {"giro": tasa_giro, "transferencia": tasa_transferencia}
        canales = {}
        for t in TIPOS:
            sub = df[df["tipo"] == t]
            actual = _f(sub["comision"].sum())
            proyectado = _f(sub["monto"].sum() * nuevas[t])
            canales[t] = {
                "tasa_nueva": nuevas[t], "ingreso_actual": actual,
                "ingreso_proyectado": proyectado,
                "delta_soles": _f(proyectado - actual),
                "delta_pct": _pct(proyectado - actual, actual) if actual else None,
            }
        actual_t = _f(sum(c["ingreso_actual"] for c in canales.values()))
        proy_t = _f(sum(c["ingreso_proyectado"] for c in canales.values()))
        return {
            "dias": dias,
            "tasas_nuevas": nuevas,
            "ingreso_actual": actual_t,
            "ingreso_proyectado": proy_t,
            "delta_soles": _f(proy_t - actual_t),
            "delta_pct": _pct(proy_t - actual_t, actual_t) if actual_t else None,
            "canales": canales,
        }
