"""SuperGiros - Punto de entrada del servidor Flask.

Arquitectura por capas (patrón DAO):
    controllers -> services -> dao -> MySQL

Ejecutar:
    python run.py
"""
from flask import Flask, abort, jsonify, render_template, send_from_directory, session

from app import config
from app.controllers.admin_controller import admin_bp
from app.controllers.reportes_controller import reportes_bp
from app.controllers.transaccion_controller import transaccion_bp
from app.controllers.usuario_controller import usuario_bp


def create_app() -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["SECRET_KEY"] = config.SECRET_KEY

    # Registro de blueprints (controladores)
    app.register_blueprint(usuario_bp)
    app.register_blueprint(transaccion_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(reportes_bp)

    # --- Vista principal: shell de la SPA ---
    @app.route("/")
    def index():
        return render_template("index.html")

    # --- Fragmentos de página servidos a la SPA (vía fetch) ---
    PAGINAS_VALIDAS = {
        "index-content", "sesion", "registro",
        "mi-cuenta", "transferencias", "giros", "admin",
        "dashboard",
    }

    @app.route("/page/<page>")
    def page_fragment(page):
        if page in ("", "index"):
            page = "index-content"
        if page not in PAGINAS_VALIDAS:
            abort(404)
        # El fragmento del SIG solo se sirve a administradores autenticados
        if page == "dashboard" and session.get("role") != "admin":
            abort(403)
        return render_template(f"pages/{page}.html")

    # --- Comprobantes PDF generados localmente ---
    @app.route("/comprobantes/<path:nombre>")
    def comprobante(nombre):
        return send_from_directory(config.COMPROBANTES_DIR, nombre)

    # --- Healthcheck ---
    @app.route("/api/health")
    def health():
        return jsonify({"status": "ok", "service": "SuperGiros"})

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host=config.HOST, port=config.PORT, debug=config.DEBUG)
