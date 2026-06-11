"""Data Access Object para la tabla `configuraciones`.

Solo sentencias SQL puras.
"""
from typing import Optional

from app.dao.db import get_cursor


class ConfiguracionDAO:

    def obtener(self) -> Optional[dict]:
        """Devuelve la fila de configuración (la primera) como dict, o None."""
        with get_cursor() as cur:
            cur.execute("SELECT * FROM configuraciones ORDER BY id ASC LIMIT 1")
            return cur.fetchone()

    def actualizar(
        self,
        tasa_comision: float,
        tasa_comision_giro: float,
        tasa_comision_transferencia: float,
        numero_whatsapp_admin: str,
    ) -> bool:
        sql = (
            "UPDATE configuraciones "
            "SET tasa_comision = %s, tasa_comision_giro = %s, "
            "    tasa_comision_transferencia = %s, numero_whatsapp_admin = %s "
            "WHERE id = (SELECT id FROM (SELECT MIN(id) AS id FROM configuraciones) t)"
        )
        params = (
            tasa_comision,
            tasa_comision_giro,
            tasa_comision_transferencia,
            numero_whatsapp_admin,
        )
        with get_cursor(commit=True) as cur:
            cur.execute(sql, params)
            return cur.rowcount > 0
