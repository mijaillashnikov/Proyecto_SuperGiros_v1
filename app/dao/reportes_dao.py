"""Data Access Object analítico (SIG) — solo lectura.

Únicamente sentencias SELECT puras sobre las tablas existentes
(`usuarios`, `transacciones`, `configuraciones`). No usa procedimientos
almacenados ni escribe en la base de datos.
"""
from typing import List, Optional

from app.dao.db import get_cursor


class ReportesDAO:

    def obtener_transacciones_rango(
        self,
        fecha_inicio: Optional[str] = None,
        fecha_fin: Optional[str] = None,
    ) -> List[dict]:
        """Transacciones con timestamp en [fecha_inicio, fecha_fin] (ambas inclusivas).

        Las fechas son strings 'YYYY-MM-DD' (o date/datetime); None = sin límite.
        """
        sql = (
            "SELECT id, `timestamp`, id_usuario, tipo, monto, comision, estado, "
            "       remitente_dni, remitente_nombre, destinatario_dni, "
            "       destinatario_nombre, banco_destino "
            "FROM transacciones WHERE 1=1"
        )
        params: list = []
        if fecha_inicio:
            sql += " AND `timestamp` >= %s"
            params.append(fecha_inicio)
        if fecha_fin:
            # Inclusivo hasta el final del día: < (fecha_fin + 1 día)
            sql += " AND `timestamp` < DATE_ADD(%s, INTERVAL 1 DAY)"
            params.append(fecha_fin)
        sql += " ORDER BY `timestamp` ASC, id ASC"
        with get_cursor() as cur:
            cur.execute(sql, tuple(params))
            return cur.fetchall()

    def obtener_usuarios_resumen(self) -> List[dict]:
        """Resumen de usuarios (sin contraseña ni datos de contacto)."""
        sql = (
            "SELECT idUsuario, dni, nombre, apellido_paterno, apellido_materno, "
            "       rol, estado, fecha_registro "
            "FROM usuarios ORDER BY idUsuario ASC"
        )
        with get_cursor() as cur:
            cur.execute(sql)
            return cur.fetchall()

    def obtener_configuracion_actual(self) -> Optional[dict]:
        """Tasas vigentes de comisión (giro y transferencia), o None si no hay fila."""
        sql = (
            "SELECT tasa_comision_giro, tasa_comision_transferencia "
            "FROM configuraciones ORDER BY id ASC LIMIT 1"
        )
        with get_cursor() as cur:
            cur.execute(sql)
            return cur.fetchone()
