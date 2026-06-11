"""Controlador del panel administrativo."""
from flask import Blueprint, jsonify, request

from app.services.transaccion_service import TransaccionService

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")
_service = TransaccionService()


@admin_bp.route("/transacciones", methods=["GET"])
def listar_transacciones():
    """Retorna el listado completo de transacciones para el panel admin."""
    transacciones = _service.listar_todas()
    return jsonify({"success": True, "transacciones": transacciones})


@admin_bp.route("/actualizar_estado", methods=["POST"])
def actualizar_estado():
    """Modifica la fase (estado) de una operación.

    Body JSON: { "id": <int>, "estado": "<nuevo_estado>" }
    """
    datos = request.get_json(silent=True) or {}
    id_transaccion = datos.get("id") or datos.get("idTransaccion")
    nuevo_estado = datos.get("estado") or datos.get("nuevoEstado")
    if not id_transaccion or not nuevo_estado:
        return jsonify({"success": False, "message": "Faltan parámetros (id, estado)."}), 400

    resultado = _service.actualizar_estado(int(id_transaccion), nuevo_estado)
    status = 200 if resultado.get("success") else 400
    return jsonify(resultado), status


@admin_bp.route("/liquidar", methods=["POST"])
def liquidar():
    """Finaliza la operación: genera el comprobante PDF, lo almacena y
    actualiza el campo comprobante_url marcando la transacción como 'completado'.

    Body JSON: { "id": <int> }
    """
    datos = request.get_json(silent=True) or {}
    id_transaccion = datos.get("id") or datos.get("idTransaccion")
    if not id_transaccion:
        return jsonify({"success": False, "message": "Falta el parámetro id."}), 400

    resultado = _service.liquidar(int(id_transaccion))
    status = 200 if resultado.get("success") else 400
    return jsonify(resultado), status
