"""Lógica de negocio para la configuración global del sistema."""
from app.config import (
    DEFAULT_TASA_COMISION,
    DEFAULT_TASA_COMISION_GIRO,
    DEFAULT_TASA_COMISION_TRANSFERENCIA,
    DEFAULT_WHATSAPP_ADMIN,
)
from app.dao.configuracion_dao import ConfiguracionDAO


class ConfiguracionService:
    def __init__(self, config_dao: ConfiguracionDAO = None):
        self.config_dao = config_dao or ConfiguracionDAO()

    def obtener_config(self) -> dict:
        """Devuelve la configuración fusionada con los valores por defecto."""
        fila = self.config_dao.obtener()
        if not fila:
            return {
                "tasa_comision": DEFAULT_TASA_COMISION,
                "tasa_comision_giro": DEFAULT_TASA_COMISION_GIRO,
                "tasa_comision_transferencia": DEFAULT_TASA_COMISION_TRANSFERENCIA,
                "whatsappNumber": DEFAULT_WHATSAPP_ADMIN,
            }
        return {
            "tasa_comision": float(fila.get("tasa_comision") or DEFAULT_TASA_COMISION),
            "tasa_comision_giro": float(
                fila.get("tasa_comision_giro") or DEFAULT_TASA_COMISION_GIRO
            ),
            "tasa_comision_transferencia": float(
                fila.get("tasa_comision_transferencia")
                or DEFAULT_TASA_COMISION_TRANSFERENCIA
            ),
            "whatsappNumber": fila.get("numero_whatsapp_admin") or DEFAULT_WHATSAPP_ADMIN,
        }
