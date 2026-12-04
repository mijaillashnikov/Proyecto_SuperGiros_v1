"""Controlador REST del SIG: /api/admin/reportes/* (solo rol admin)."""
import re
from datetime import datetime
from functools import wraps

from flask import Blueprint, Response, jsonify, request, session

from app.services.exportacion_service import ExportacionService
from app.services.reportes_service import ALCANCES, ReportesService

reportes_bp = Blueprint("reportes", __name__, url_prefix="/api/admin/reportes")
_reportes = ReportesService()
_exportacion = ExportacionService()


def admin_required(f):
    """Exige sesión Flask con rol admin; si no, 403."""
    @wraps(f)
    def envoltura(*args, **kwargs):
        if session.get("role") != "admin":
            return jsonify({"success": False, "message": "Acceso restringido a administradores"}), 403
        return f(*args, **kwargs)
    return envoltura


def _responder(funcion, **kwargs):
    """Ejecuta una consulta del servicio: ValueError -> 400, éxito -> 200."""
    try:
        return jsonify({"success": True, "data": funcion(**kwargs)})
    except ValueError as e:
        return jsonify({"success": False, "message": str(e)}), 400


@reportes_bp.route("/operativo", methods=["GET"])
@admin_required
def operativo():
    return _responder(
        _reportes.obtener_reporte_operativo,
        fecha=request.args.get("fecha") or None,
        estado=request.args.get("estado") or None,
        tipo=request.args.get("tipo") or None,
        periodo=request.args.get("periodo") or "dia",
    )


@reportes_bp.route("/tactico", methods=["GET"])
@admin_required
def tactico():
    return _responder(
        _reportes.obtener_reporte_tactico,
        dias=request.args.get("dias", 30),
        tipo=request.args.get("tipo") or None,
        monto_min=request.args.get("monto_min", 0),
    )


@reportes_bp.route("/estrategico", methods=["GET"])
@admin_required
def estrategico():
    return _responder(_reportes.obtener_reporte_estrategico)


@reportes_bp.route("/proyeccion", methods=["GET"])
@admin_required
def proyeccion():
    return _responder(
        _reportes.obtener_proyeccion_liquidez,
        alpha=request.args.get("alpha", 0.3),
        ventana_ma=request.args.get("ventana_ma", 3),
    )


@reportes_bp.route("/simulacion", methods=["POST"])
@admin_required
def simulacion():
    datos = request.get_json(silent=True) or {}
    return _responder(
        _reportes.simular_sensibilidad_tarifaria,
        tasa_giro=datos.get("tasa_giro"),
        tasa_transferencia=datos.get("tasa_transferencia"),
        dias=datos.get("dias", 30),
    )


_FORMATOS = {
    "csv": ("text/csv", "generar_csv"),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "generar_xlsx"),
    "pdf": ("application/pdf", "generar_pdf_ejecutivo"),
}


def _limpio(valor) -> str:
    """Segmento seguro para nombre de archivo (sin espacios ni caracteres raros)."""
    return re.sub(r"[^A-Za-z0-9._-]", "", str(valor))


def _nombre_archivo(formato, datos, p) -> str:
    alcance = p["alcance"]
    partes = ["SuperGiros", "SIG", _limpio(ALCANCES[alcance].split()[0]
                                            .replace("á", "a").replace("é", "e").replace("ó", "o"))]
    if alcance == "operativo":
        op = datos["operativo"]
        partes.append("Dia_" + op["fecha"] if op["periodo"] == "dia" else op["periodo"])
    elif alcance in ("tactico", "consolidado"):
        partes.append(f"{datos['dias']}d")
    if p["tipo"] and alcance in ("operativo", "tactico"):
        partes.append(p["tipo"].capitalize())
    if p["estado"] and alcance == "operativo":
        partes.append(p["estado"].capitalize())
    if not (alcance == "operativo" and datos["operativo"]["periodo"] == "dia"):
        partes.append(datetime.now().strftime("%Y%m%d"))
    return _limpio("_".join(partes)) + "." + formato


@reportes_bp.route("/exportar/<formato>", methods=["GET"])
@admin_required
def exportar(formato):
    formato = formato.lower()
    if formato not in _FORMATOS:
        return jsonify({"success": False, "message": "Formato no soportado (csv, xlsx, pdf)"}), 400
    a = request.args
    p = {
        "alcance": (a.get("alcance") or "consolidado").strip().lower(),
        "tipo": (a.get("tipo") or "").strip().lower() or None,
        "estado": (a.get("estado") or "").strip().lower() or None,
    }
    try:
        datos = _reportes.obtener_datos_exportacion(
            dias=a.get("dias", 30), alcance=p["alcance"],
            periodo=a.get("periodo") or "dia", fecha=a.get("fecha") or None,
            tipo=p["tipo"], estado=p["estado"], monto_min=a.get("monto_min", 0),
            incluir_detalle=a.get("incluir_detalle", "true").strip().lower() not in ("0", "false", "no"),
        )
    except ValueError as e:
        return jsonify({"success": False, "message": str(e)}), 400
    mimetype, metodo = _FORMATOS[formato]
    contenido = getattr(_exportacion, metodo)(datos)
    nombre = _nombre_archivo(formato, datos, p)
    return Response(
        contenido, mimetype=mimetype,
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
    )
