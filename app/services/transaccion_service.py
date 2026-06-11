"""Lógica de negocio de transacciones (giros y transferencias).

Responsabilidades:
  - Calcular la comisión según el tipo de operación y las tasas configuradas.
  - Construir la URL dinámica de WhatsApp (wa.me/NUMERO?text=...).
  - Orquestar la persistencia a través del DAO.
  - Cambiar estados y liquidar (generar comprobante PDF).
"""
from urllib.parse import quote

from app.config import (
    DEFAULT_TASA_COMISION_GIRO,
    DEFAULT_TASA_COMISION_TRANSFERENCIA,
)
from app.dao.transaccion_dao import TransaccionDAO
from app.models.transaccion import Transaccion
from app.services.configuracion_service import ConfiguracionService
from app.services.pdf_service import generar_comprobante_pdf

TIPO_GIRO = "giro"
TIPO_TRANSFERENCIA = "transferencia"

# Flujo de estados permitido.
ESTADOS_VALIDOS = {"pendiente", "verificar", "operacion", "pagado", "completado", "rechazada"}


def calcular_comision(monto: float, tipo: str, tasa_giro: float, tasa_transferencia: float) -> float:
    """Calcula la comisión de una operación.

    Función pura (sin dependencias externas) para facilitar las pruebas unitarias.

    Args:
        monto: monto base de la operación (> 0).
        tipo: 'giro' o 'transferencia'.
        tasa_giro: tasa aplicable a giros (ej. 0.015).
        tasa_transferencia: tasa aplicable a transferencias (ej. 0.02).

    Returns:
        La comisión redondeada a 2 decimales.

    Raises:
        ValueError: si el monto es negativo o el tipo es desconocido.
    """
    if monto is None or float(monto) < 0:
        raise ValueError("El monto debe ser un número positivo.")
    tipo_norm = (tipo or "").strip().lower()
    if tipo_norm == TIPO_GIRO:
        tasa = tasa_giro
    elif tipo_norm == TIPO_TRANSFERENCIA:
        tasa = tasa_transferencia
    else:
        raise ValueError(f"Tipo de transacción desconocido: {tipo!r}")
    return round(float(monto) * float(tasa), 2)


class TransaccionService:
    def __init__(
        self,
        transaccion_dao: TransaccionDAO = None,
        config_service: ConfiguracionService = None,
    ):
        self.dao = transaccion_dao or TransaccionDAO()
        self.config_service = config_service or ConfiguracionService()

    # ------------------------------------------------------------------
    # Cálculo de comisión usando las tasas vigentes en BD
    # ------------------------------------------------------------------
    def calcular_comision_vigente(self, monto: float, tipo: str) -> float:
        cfg = self.config_service.obtener_config()
        return calcular_comision(
            monto,
            tipo,
            cfg.get("tasa_comision_giro", DEFAULT_TASA_COMISION_GIRO),
            cfg.get("tasa_comision_transferencia", DEFAULT_TASA_COMISION_TRANSFERENCIA),
        )

    # ------------------------------------------------------------------
    # URL dinámica de WhatsApp
    # ------------------------------------------------------------------
    def construir_url_whatsapp(self, numero: str, mensaje: str) -> str:
        """Construye la URL wa.me con el mensaje codificado para URL."""
        return f"https://wa.me/{numero}?text={quote(mensaje)}"

    def _mensaje_whatsapp(self, t: Transaccion) -> str:
        if t.tipo == TIPO_GIRO:
            destino = f"{t.destinatario_nombre} (DNI {t.destinatario_dni})"
            encabezado = f"Hola SuperGiros, solicito un *Giro* (ID #{t.id}):"
        else:
            destino = (
                f"{t.destinatario_nombre} | Banco: {t.banco_destino} | "
                f"Cuenta: {t.cuenta_destino}"
            )
            encabezado = f"Hola SuperGiros, solicito una *Transferencia* (ID #{t.id}):"
        return (
            f"{encabezado}\n\n"
            f"*Para:* {destino}\n"
            f"*Monto:* S/ {t.monto:.2f}\n"
            f"*Comisión:* S/ {t.comision:.2f}\n"
            f"*Total a pagar:* S/ {t.total:.2f}\n\n"
            f"*Espero la información de pago.*"
        )

    # ------------------------------------------------------------------
    # Crear una transacción (giro o transferencia)
    # ------------------------------------------------------------------
    def crear_transaccion(self, datos: dict) -> dict:
        """Registra una transacción con estado inicial 'verificar' y devuelve
        la URL de WhatsApp para que el cliente contacte al administrador.

        `datos` espera al menos:
            id_usuario, tipo, monto, remitente_dni, remitente_nombre
            (giro)          destinatario_dni, destinatario_nombre
            (transferencia) destinatario_nombre, cuenta_destino, banco_destino
            concepto (opcional)
        """
        tipo = (datos.get("tipo") or "").strip().lower()
        if tipo not in (TIPO_GIRO, TIPO_TRANSFERENCIA):
            return {"success": False, "message": "Tipo de transacción inválido."}

        try:
            monto = float(datos.get("monto"))
        except (TypeError, ValueError):
            return {"success": False, "message": "Monto inválido."}
        if monto <= 0:
            return {"success": False, "message": "El monto debe ser mayor a 0."}

        if not datos.get("id_usuario"):
            return {"success": False, "message": "Usuario no identificado."}

        comision = self.calcular_comision_vigente(monto, tipo)

        t = Transaccion(
            id_usuario=int(datos["id_usuario"]),
            tipo=tipo,
            monto=round(monto, 2),
            comision=comision,
            estado="verificar",
            destinatario_dni=datos.get("destinatario_dni") or datos.get("dniDestinatario"),
            destinatario_nombre=datos.get("destinatario_nombre")
            or datos.get("nombreDestinatario"),
            remitente_dni=datos.get("remitente_dni") or datos.get("dniRemitente"),
            remitente_nombre=datos.get("remitente_nombre") or datos.get("nombreRemitente"),
            cuenta_destino=datos.get("cuenta_destino") or datos.get("cuentaDestino"),
            banco_destino=datos.get("banco_destino") or datos.get("bancoDestino"),
            concepto=datos.get("concepto")
            or ("Giro SuperGiros" if tipo == TIPO_GIRO else "Transferencia SuperGiros"),
        )

        nuevo_id = self.dao.insertar(t)
        t.id = nuevo_id

        cfg = self.config_service.obtener_config()
        url_whatsapp = self.construir_url_whatsapp(
            cfg.get("whatsappNumber"), self._mensaje_whatsapp(t)
        )

        return {
            "success": True,
            "message": "Transacción registrada con éxito. Estado: verificar.",
            "idTransaccion": nuevo_id,
            "comision": comision,
            "total": t.total,
            "whatsappUrl": url_whatsapp,
        }

    # ------------------------------------------------------------------
    # Listados
    # ------------------------------------------------------------------
    def listar_todas(self) -> list:
        return [t.to_dict() for t in self.dao.listar_todas()]

    def listar_por_usuario(self, id_usuario: int) -> list:
        return [t.to_dict() for t in self.dao.listar_por_usuario(id_usuario)]

    # ------------------------------------------------------------------
    # Cambio de estado
    # ------------------------------------------------------------------
    def actualizar_estado(self, id_transaccion: int, nuevo_estado: str) -> dict:
        estado = (nuevo_estado or "").strip().lower()
        if estado not in ESTADOS_VALIDOS:
            return {"success": False, "message": f"Estado inválido: {nuevo_estado}"}
        if not self.dao.obtener_por_id(id_transaccion):
            return {"success": False, "message": "Transacción no encontrada."}
        ok = self.dao.actualizar_estado(id_transaccion, estado)
        if not ok:
            return {"success": False, "message": "No se pudo actualizar el estado."}
        return {
            "success": True,
            "message": f"Transacción #{id_transaccion} actualizada a: {estado.upper()}",
        }

    # ------------------------------------------------------------------
    # Liquidar: marca como 'completado', genera el PDF y guarda la URL
    # ------------------------------------------------------------------
    def liquidar(self, id_transaccion: int) -> dict:
        t = self.dao.obtener_por_id(id_transaccion)
        if not t:
            return {"success": False, "message": "Transacción no encontrada."}

        try:
            ruta_pdf = generar_comprobante_pdf(t)
        except Exception as exc:  # noqa: BLE001 - reportamos cualquier fallo de PDF
            return {
                "success": False,
                "message": f"No se pudo generar el comprobante PDF: {exc}",
            }

        # URL relativa servible por Flask (ver controlador de comprobantes).
        import os

        nombre_archivo = os.path.basename(ruta_pdf)
        comprobante_url = f"/comprobantes/{nombre_archivo}"

        self.dao.actualizar_comprobante(id_transaccion, comprobante_url, nuevo_estado="completado")

        return {
            "success": True,
            "message": f"Transacción #{id_transaccion} liquidada y completada.",
            "comprobanteUrl": comprobante_url,
        }
