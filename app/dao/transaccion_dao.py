"""Data Access Object para la tabla `transacciones`.

Las INSERCIONES y los CAMBIOS DE ESTADO se realizan EXCLUSIVAMENTE mediante
procedimientos almacenados (ver procedures.sql), invocados con callproc.
Las consultas de lectura (SELECT) permanecen como consultas directas.
"""
from typing import List, Optional

from app.dao.db import get_cursor
from app.models.transaccion import Transaccion


class TransaccionDAO:

    # ------------------------------------------------------------------
    # ESCRITURAS -> procedimientos almacenados (callproc)
    # ------------------------------------------------------------------
    def insertar(self, t: Transaccion) -> int:
        """Inserta una transacción vía sp_crear_transaccion y devuelve el ID."""
        # El último argumento (0) es el parámetro OUT p_id.
        args = (
            t.id_usuario,
            t.tipo,
            t.monto,
            t.estado,
            t.destinatario_dni,
            t.destinatario_nombre,
            t.remitente_dni,
            t.remitente_nombre,
            t.cuenta_destino,
            t.comision,
            t.banco_destino,
            t.concepto,
            0,
        )
        with get_cursor(dictionary=False, commit=True) as cur:
            result = cur.callproc("sp_crear_transaccion", args)
            return int(result[-1])  # OUT p_id

    def actualizar_estado(self, id_transaccion: int, nuevo_estado: str) -> bool:
        """Cambia el estado vía sp_actualizar_estado_transaccion."""
        with get_cursor(dictionary=False, commit=True) as cur:
            result = cur.callproc(
                "sp_actualizar_estado_transaccion", (id_transaccion, nuevo_estado, 0)
            )
            return int(result[-1]) > 0  # OUT p_filas

    def actualizar_comprobante(
        self, id_transaccion: int, comprobante_url: str, nuevo_estado: Optional[str] = None
    ) -> bool:
        """Guarda la URL del comprobante (y opcionalmente el estado) vía
        sp_liquidar_transaccion."""
        with get_cursor(dictionary=False, commit=True) as cur:
            result = cur.callproc(
                "sp_liquidar_transaccion",
                (id_transaccion, comprobante_url, nuevo_estado or "", 0),
            )
            return int(result[-1]) > 0  # OUT p_filas

    # ------------------------------------------------------------------
    # LECTURAS -> consultas directas
    # ------------------------------------------------------------------
    def obtener_por_id(self, id_transaccion: int) -> Optional[Transaccion]:
        with get_cursor() as cur:
            cur.execute(
                "SELECT * FROM transacciones WHERE id = %s LIMIT 1", (id_transaccion,)
            )
            row = cur.fetchone()
            return Transaccion.from_row(row) if row else None

    def listar_todas(self) -> List[Transaccion]:
        with get_cursor() as cur:
            cur.execute("SELECT * FROM transacciones ORDER BY id DESC")
            return [Transaccion.from_row(r) for r in cur.fetchall()]

    def listar_por_usuario(self, id_usuario: int) -> List[Transaccion]:
        with get_cursor() as cur:
            cur.execute(
                "SELECT * FROM transacciones WHERE id_usuario = %s ORDER BY id DESC",
                (id_usuario,),
            )
            return [Transaccion.from_row(r) for r in cur.fetchall()]
