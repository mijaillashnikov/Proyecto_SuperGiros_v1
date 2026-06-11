"""Utilidades de seguridad: hashing de contraseñas.

Se mantiene SHA-256 en hexadecimal para conservar compatibilidad con
las contraseñas migradas del sistema histórico (Google Apps Script).
"""
import hashlib


def hash_password(password: str) -> str:
    """Devuelve el hash SHA-256 (hex) de la contraseña."""
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def verificar_password(password_plano: str, hash_almacenado: str) -> bool:
    """Compara una contraseña en texto plano contra su hash almacenado."""
    return hash_password(password_plano) == (hash_almacenado or "")
