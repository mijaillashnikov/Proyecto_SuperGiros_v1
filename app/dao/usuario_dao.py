"""Data Access Object para la tabla `usuarios`.

Contiene exclusivamente sentencias SQL (INSERT/SELECT/UPDATE).
La lógica de negocio vive en la capa de servicios.
"""
from typing import Optional

from app.dao.db import get_cursor
from app.models.usuario import Usuario


class UsuarioDAO:

    def obtener_por_dni(self, dni: str) -> Optional[Usuario]:
        with get_cursor() as cur:
            cur.execute("SELECT * FROM usuarios WHERE dni = %s LIMIT 1", (dni,))
            row = cur.fetchone()
            return Usuario.from_row(row) if row else None

    def obtener_por_id(self, id_usuario: int) -> Optional[Usuario]:
        with get_cursor() as cur:
            cur.execute(
                "SELECT * FROM usuarios WHERE idUsuario = %s LIMIT 1", (id_usuario,)
            )
            row = cur.fetchone()
            return Usuario.from_row(row) if row else None

    def obtener_por_email(self, email: str) -> Optional[Usuario]:
        with get_cursor() as cur:
            cur.execute("SELECT * FROM usuarios WHERE email = %s LIMIT 1", (email,))
            row = cur.fetchone()
            return Usuario.from_row(row) if row else None

    def existe_dni_o_email(self, dni: str, email: str) -> bool:
        with get_cursor() as cur:
            cur.execute(
                "SELECT 1 FROM usuarios WHERE dni = %s OR email = %s LIMIT 1",
                (dni, email),
            )
            return cur.fetchone() is not None

    def insertar(self, usuario: Usuario) -> int:
        sql = (
            "INSERT INTO usuarios "
            "(dni, nombre, apellido_paterno, apellido_materno, email, celular, "
            " contrasena, estado, rol) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)"
        )
        params = (
            usuario.dni,
            usuario.nombre,
            usuario.apellido_paterno,
            usuario.apellido_materno,
            usuario.email,
            usuario.celular,
            usuario.contrasena,
            usuario.estado,
            usuario.rol,
        )
        with get_cursor(commit=True) as cur:
            cur.execute(sql, params)
            return cur.lastrowid

    def actualizar_contrasena(self, dni: str, nueva_contrasena_hash: str) -> bool:
        with get_cursor(commit=True) as cur:
            cur.execute(
                "UPDATE usuarios SET contrasena = %s WHERE dni = %s",
                (nueva_contrasena_hash, dni),
            )
            return cur.rowcount > 0
