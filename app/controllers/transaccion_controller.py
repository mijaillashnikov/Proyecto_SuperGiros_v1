"""Controlador de transacciones (endpoints públicos del cliente)."""
from flask import Blueprint, jsonify, request

from app.services.transaccion_service import TransaccionService

transaccion_bp = Blueprint("transacciones", __name__, url_prefix="/api")
_service = TransaccionService()


@transaccion_bp.route("/transacciones", methods=["POST"])
def crear_transaccion():
    """Inicia una solicitud de giro/transferencia.

    Calcula la comisión, persiste con estado 'verificar' y retorna la
    URL de WhatsApp para contactar al administrador.
    """
    datos = request.get_json(silent=True) or {}
    resultado = _service.crear_transaccion(datos)
    status = 201 if resultado.get("success") else 400
    return jsonify(resultado), status


@transaccion_bp.route("/transacciones/usuario/<int:id_usuario>", methods=["GET"])
def historial_usuario(id_usuario):
    """Devuelve el historial de transacciones de un usuario."""
    transacciones = _service.listar_por_usuario(id_usuario)
    return jsonify({"success": True, "transacciones": transacciones})
