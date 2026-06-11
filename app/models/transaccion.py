"""Entidad de datos: Transaccion."""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class Transaccion:
    """Representa una fila de la tabla `transacciones`."""

    id_usuario: int
    tipo: str                       # 'giro' | 'transferencia'
    monto: float
    comision: float = 0.0
    estado: str = "verificar"
    destinatario_dni: Optional[str] = None
    destinatario_nombre: Optional[str] = None
    remitente_dni: Optional[str] = None
    remitente_nombre: Optional[str] = None
    cuenta_destino: Optional[str] = None
    banco_destino: Optional[str] = None
    concepto: Optional[str] = None
    comprobante_url: Optional[str] = None
    id: Optional[int] = None
    timestamp: Optional[datetime] = None
    ultima_actualizacion: Optional[datetime] = None

    @property
    def total(self) -> float:
        return round(float(self.monto) + float(self.comision), 2)

    @classmethod
    def from_row(cls, row: dict) -> "Transaccion":
        return cls(
            id=row.get("id"),
            timestamp=row.get("timestamp"),
            id_usuario=row.get("id_usuario"),
            tipo=row.get("tipo"),
            monto=float(row.get("monto") or 0),
            comision=float(row.get("comision") or 0),
            estado=row.get("estado", "verificar"),
            destinatario_dni=row.get("destinatario_dni"),
            destinatario_nombre=row.get("destinatario_nombre"),
            remitente_dni=row.get("remitente_dni"),
            remitente_nombre=row.get("remitente_nombre"),
            cuenta_destino=row.get("cuenta_destino"),
            banco_destino=row.get("banco_destino"),
            concepto=row.get("concepto"),
            comprobante_url=row.get("comprobante_url"),
            ultima_actualizacion=row.get("ultima_actualizacion"),
        )

    def to_dict(self) -> dict:
        """Serializa para enviar al frontend (claves camelCase compatibles con la UI)."""
        fecha = self.timestamp
        if isinstance(fecha, datetime):
            fecha = fecha.strftime("%d/%m/%Y %H:%M:%S")
        return {
            "id": self.id,
            "fecha": fecha,
            "tipo": self.tipo,
            "monto": round(float(self.monto), 2),
            "comision": round(float(self.comision), 2),
            "total": self.total,
            "estado": self.estado,
            "dniDestinatario": self.destinatario_dni or "",
            "nombreDestinatario": self.destinatario_nombre or "",
            "destinatario": self.destinatario_nombre or "",
            "dniRemitente": self.remitente_dni or "",
            "nombreRemitente": self.remitente_nombre or "",
            "cuentaDestino": self.cuenta_destino or "",
            "bancoDestino": self.banco_destino or "",
            "concepto": self.concepto or "",
            "comprobanteUrl": self.comprobante_url or "",
        }
