"""Pruebas unitarias de la lógica de cálculo de comisiones (capa de servicios).

No requieren conexión a la base de datos: prueban la función pura
`calcular_comision` y un TransaccionService con DAO/Config simulados (mocks).
"""
import os
import sys

import pytest

# Permitir importar el paquete `app` al ejecutar pytest desde la raíz.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services.transaccion_service import (  # noqa: E402
    TransaccionService,
    calcular_comision,
)

TASA_GIRO = 0.015
TASA_TRANSFERENCIA = 0.02


# ---------------------------------------------------------------------------
# Función pura calcular_comision
# ---------------------------------------------------------------------------
def test_comision_transferencia_dos_por_ciento():
    # 1000 * 2% = 20.00
    comision = calcular_comision(1000, "transferencia", TASA_GIRO, TASA_TRANSFERENCIA)
    assert comision == 20.00


def test_comision_giro_uno_punto_cinco_por_ciento():
    # 1000 * 1.5% = 15.00
    comision = calcular_comision(1000, "giro", TASA_GIRO, TASA_TRANSFERENCIA)
    assert comision == 15.00


def test_comision_redondea_a_dos_decimales():
    # 333.33 * 2% = 6.6666 -> 6.67
    comision = calcular_comision(333.33, "transferencia", TASA_GIRO, TASA_TRANSFERENCIA)
    assert comision == 6.67


def test_comision_monto_cero():
    assert calcular_comision(0, "giro", TASA_GIRO, TASA_TRANSFERENCIA) == 0.0


def test_comision_tipo_invalido_lanza_error():
    with pytest.raises(ValueError):
        calcular_comision(100, "deposito", TASA_GIRO, TASA_TRANSFERENCIA)


def test_comision_monto_negativo_lanza_error():
    with pytest.raises(ValueError):
        calcular_comision(-50, "giro", TASA_GIRO, TASA_TRANSFERENCIA)


# ---------------------------------------------------------------------------
# TransaccionService.calcular_comision_vigente (con dependencias simuladas)
# ---------------------------------------------------------------------------
class _ConfigServiceFake:
    def obtener_config(self):
        return {
            "tasa_comision": 0.02,
            "tasa_comision_giro": TASA_GIRO,
            "tasa_comision_transferencia": TASA_TRANSFERENCIA,
            "whatsappNumber": "51999999999",
        }


def test_service_calcula_comision_vigente_giro():
    service = TransaccionService(
        transaccion_dao=None, config_service=_ConfigServiceFake()
    )
    assert service.calcular_comision_vigente(2000, "giro") == 30.00


def test_service_calcula_comision_vigente_transferencia():
    service = TransaccionService(
        transaccion_dao=None, config_service=_ConfigServiceFake()
    )
    assert service.calcular_comision_vigente(2000, "transferencia") == 40.00


def test_service_construye_url_whatsapp_codificada():
    service = TransaccionService(
        transaccion_dao=None, config_service=_ConfigServiceFake()
    )
    url = service.construir_url_whatsapp("51999999999", "Hola Mundo & Test")
    assert url.startswith("https://wa.me/51999999999?text=")
    # Los espacios y símbolos deben ir codificados para URL.
    assert " " not in url
    assert "%20" in url or "Hola%20Mundo" in url
