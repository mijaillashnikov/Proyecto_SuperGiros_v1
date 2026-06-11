"""Lógica de negocio de usuarios: registro, autenticación y recuperación."""
from app.dao.usuario_dao import UsuarioDAO
from app.models.usuario import Usuario
from app.services.seguridad import hash_password, verificar_password


class UsuarioService:
    def __init__(self, usuario_dao: UsuarioDAO = None):
        self.dao = usuario_dao or UsuarioDAO()

    # ------------------------------------------------------------------
    # Registro
    # ------------------------------------------------------------------
    def registrar(self, datos: dict) -> dict:
        dni = (datos.get("dni") or "").strip()
        email = (datos.get("email") or "").strip()
        password = datos.get("password") or ""

        if not dni or not datos.get("nombre") or not password:
            return {"success": False, "message": "Faltan datos obligatorios."}
        if len(password) < 8:
            return {"success": False, "message": "La contraseña debe tener al menos 8 caracteres."}

        if self.dao.existe_dni_o_email(dni, email):
            return {"success": False, "message": "Ya existe un usuario con ese email o DNI."}

        usuario = Usuario(
            dni=dni,
            nombre=datos.get("nombre"),
            apellido_paterno=datos.get("apellido_paterno") or "",
            apellido_materno=datos.get("apellido_materno") or "",
            email=email or None,
            celular=datos.get("celular"),
            contrasena=hash_password(password),
            estado="activo",
            rol="cliente",
        )
        nuevo_id = self.dao.insertar(usuario)
        return {
            "success": True,
            "message": "Usuario registrado con éxito.",
            "idUsuario": nuevo_id,
        }

    # ------------------------------------------------------------------
    # Autenticación
    # ------------------------------------------------------------------
    def iniciar_sesion(self, documento: str, password: str) -> dict:
        documento = (documento or "").strip()
        usuario = self.dao.obtener_por_dni(documento)
        if not usuario:
            return {"success": False, "message": "Documento o contraseña incorrectos."}
        if not verificar_password(password, usuario.contrasena):
            return {"success": False, "message": "Documento o contraseña incorrectos."}

        data = usuario.to_public_dict()
        # 'role' compatible con la UI: 'admin' o 'user'
        data["role"] = "admin" if usuario.rol == "admin" else "user"
        data["success"] = True
        data["message"] = (
            "Bienvenido, Administrador." if usuario.rol == "admin"
            else f"Bienvenido, {usuario.nombre}."
        )
        return data

    def obtener_datos_usuario(self, id_usuario: int) -> dict:
        usuario = self.dao.obtener_por_id(id_usuario)
        if not usuario:
            return {"success": False, "message": "Usuario no encontrado."}
        data = usuario.to_public_dict()
        data["success"] = True
        return data

    # ------------------------------------------------------------------
    # Cambio de contraseña (recuperación)
    # ------------------------------------------------------------------
    def cambiar_contrasena(self, dni: str, nueva_password: str) -> dict:
        if len(nueva_password or "") < 8:
            return {"success": False, "message": "La contraseña debe tener al menos 8 caracteres."}
        ok = self.dao.actualizar_contrasena(dni, hash_password(nueva_password))
        if not ok:
            return {"success": False, "message": "No se pudo actualizar la contraseña."}
        return {"success": True, "message": "Contraseña actualizada con éxito."}
