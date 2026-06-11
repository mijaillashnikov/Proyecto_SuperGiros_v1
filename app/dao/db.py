"""Gestión de conexiones a MySQL para la capa DAO.

Centraliza la creación de conexiones usando mysql-connector-python y
expone un context manager para obtener cursores con manejo de
commit/rollback automático.
"""
from contextlib import contextmanager

import mysql.connector
from mysql.connector import Error

from app.config import DB_CONFIG


def get_connection():
    """Devuelve una nueva conexión MySQL configurada."""
    return mysql.connector.connect(**DB_CONFIG)


@contextmanager
def get_cursor(dictionary: bool = True, commit: bool = False):
    """Context manager que entrega un cursor y cierra la conexión.

    Args:
        dictionary: si True, las filas se devuelven como dict.
        commit: si True, hace commit al finalizar sin errores.

    Hace rollback automático si ocurre una excepción.
    """
    conn = get_connection()
    cursor = conn.cursor(dictionary=dictionary)
    try:
        yield cursor
        if commit:
            conn.commit()
    except Error:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()
