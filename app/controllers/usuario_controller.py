"""Controlador de usuarios: registro, autenticación, recuperación y config."""
from flask import Blueprint, jsonify, request, session

from app.services.configuracion_service import ConfiguracionService
from app.services.usuario_service import UsuarioService

usuario_bp = Blueprint("usuarios", __name__, url_prefix="/api")
_usuario_service = UsuarioService()
_config_service = ConfiguracionService()


@usuario_bp.route("/registro", methods=["POST"])
def registro():
    datos = request.get_json(silent=True) or {}
    resultado = _usuario_service.registrar(datos)
    status = 201 if resultado.get("success") else 400
    return jsonify(resultado), status


@usuario_bp.route("/login", methods=["POST"])
def login():
    datos = request.get_json(silent=True) or {}
    documento = datos.get("documento") or datos.get("dni")
    password = datos.get("password")
    resultado = _usuario_service.iniciar_sesion(documento, password)
    if resultado.get("success"):
        # Sesión ligera para proteger /api/admin/reportes/* (no altera el JSON de la v1)
        session["user_id"] = resultado.get("id")
        session["role"] = resultado.get("role")
    status = 200 if resultado.get("success") else 401
    return jsonify(resultado), status


@usuario_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"success": True})


@usuario_bp.route("/usuarios/<int:id_usuario>", methods=["GET"])
def obtener_usuario(id_usuario):
    resultado = _usuario_service.obtener_datos_usuario(id_usuario)
    status = 200 if resultado.get("success") else 404
    return jsonify(resultado), status


@usuario_bp.route("/recuperar", methods=["POST"])
def recuperar():
    """Establece una nueva contraseña dado el DNI (recuperación simplificada)."""
    datos = request.get_json(silent=True) or {}
    dni = datos.get("dni")
    nueva_password = datos.get("password") or datos.get("newPassword")
    if not dni or not nueva_password:
        return jsonify({"success": False, "message": "Faltan parámetros (dni, password)."}), 400
    resultado = _usuario_service.cambiar_contrasena(dni, nueva_password)
    status = 200 if resultado.get("success") else 400
    return jsonify(resultado), status


@usuario_bp.route("/configuracion", methods=["GET"])
def configuracion():
    """Devuelve tasas de comisión y número de WhatsApp del administrador."""
    return jsonify(_config_service.obtener_config())
