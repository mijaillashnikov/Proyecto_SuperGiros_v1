"""Configuración central de SuperGiros.

Valores por defecto pensados para un entorno local (XAMPP / MySQL local).
Edita estos valores según tu instalación de MySQL. También se pueden
sobreescribir mediante variables de entorno sin tocar el código.
"""
import os

# --- Conexión a la base de datos MySQL ---
DB_CONFIG = {
    "host": os.environ.get("SG_DB_HOST", "localhost"),
    "port": int(os.environ.get("SG_DB_PORT", "3307")),
    "user": os.environ.get("SG_DB_USER", "root"),
    "password": os.environ.get("SG_DB_PASSWORD", "coco1492"),
    "database": os.environ.get("SG_DB_NAME", "bd_supergiros"),
    "charset": "utf8mb4",
    "autocommit": False,
}

# --- Servidor Flask ---
SECRET_KEY = os.environ.get("SG_SECRET_KEY", "supergiros-clave-local-cambiar")
HOST = os.environ.get("SG_HOST", "0.0.0.0")   # 0.0.0.0 = accesible en la red local
PORT = int(os.environ.get("SG_PORT", "5000"))
DEBUG = os.environ.get("SG_DEBUG", "1") == "1"

# --- Almacenamiento de comprobantes PDF ---
# Carpeta local donde se guardan los recibos generados al liquidar.
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMPROBANTES_DIR = os.path.join(BASE_DIR, "comprobantes")
os.makedirs(COMPROBANTES_DIR, exist_ok=True)

# --- Valores de negocio por defecto (fallback si no hay fila en configuraciones) ---
DEFAULT_TASA_COMISION = 0.02
DEFAULT_TASA_COMISION_GIRO = 0.015
DEFAULT_TASA_COMISION_TRANSFERENCIA = 0.02
DEFAULT_WHATSAPP_ADMIN = "51933429201"
