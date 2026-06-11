"""Entidad de datos: Usuario."""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Usuario:
    """Representa una fila de la tabla `usuarios`."""

    dni: str
    nombre: str
    contrasena: str
    apellido_paterno: str = ""
    apellido_materno: str = ""
    email: Optional[str] = None
    celular: Optional[str] = None
    estado: str = "activo"
    rol: str = "cliente"
    idUsuario: Optional[int] = None
    fecha_registro: Optional[datetime] = None
    ultima_actualizacion: Optional[datetime] = None

    @property
    def nombre_completo(self) -> str:
        partes = [self.nombre, self.apellido_paterno, self.apellido_materno]
        return " ".join(p for p in partes if p).strip()

    @classmethod
    def from_row(cls, row: dict) -> "Usuario":
        """Construye un Usuario a partir de un dict (fila de cursor diccionario)."""
        return cls(
            idUsuario=row.get("idUsuario"),
            dni=row.get("dni"),
            nombre=row.get("nombre"),
            apellido_paterno=row.get("apellido_paterno") or "",
            apellido_materno=row.get("apellido_materno") or "",
            email=row.get("email"),
            celular=row.get("celular"),
            contrasena=row.get("contrasena"),
            estado=row.get("estado", "activo"),
            rol=row.get("rol", "cliente"),
            fecha_registro=row.get("fecha_registro"),
            ultima_actualizacion=row.get("ultima_actualizacion"),
        )

    def to_public_dict(self) -> dict:
        """Datos seguros para enviar al cliente (sin contraseña)."""
        fecha = self.fecha_registro
        if isinstance(fecha, datetime):
            fecha = fecha.strftime("%d/%m/%Y")
        return {
            "id": self.idUsuario,
            "dni": self.dni,
            "nombre": self.nombre,
            "nombreCompleto": self.nombre_completo,
            "email": self.email,
            "celular": self.celular,
            "estado": self.estado,
            "rol": self.rol,
            "fechaRegistro": fecha,
        }
