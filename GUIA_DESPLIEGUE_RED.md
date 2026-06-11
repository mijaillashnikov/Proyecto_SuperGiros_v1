# Guía de Despliegue en Red — SuperGiros (Topología de 3 Nodos)
camiar el puerto si es que fuera necesario, en el codigo de python la config se encuentra en lo que es el archivo config.py
Esta guía describe cómo desplegar SuperGiros en una **red de área local (LAN)**
distribuida en tres computadoras independientes:

```
   ┌────────────────────┐        ┌────────────────────┐        ┌────────────────────┐
   │  NODO 3 (Cliente)  │  HTTP  │  NODO 2 (Servidor) │  TCP   │  NODO 1 (Base de   │
   │  Navegador web     ├───────►│  Flask  :5000      ├───────►│  Datos) MySQL :3307│
   │                    │  5000  │  0.0.0.0           │  3307  │                    │
   └────────────────────┘        └────────────────────┘        └────────────────────┘
```

| Nodo | Rol | Software | Puerto |
|------|-----|----------|--------|
| Nodo 1 | Base de datos | MySQL 8.x | 3307 |
| Nodo 2 | Servidor de aplicación | Python 3 + Flask | 5000 |
| Nodo 3 | Cliente | Navegador web | — |

> **Supuesto de IPs de ejemplo** (reemplázalas por las reales de tu red):
> - Nodo 1 (BD): `192.168.1.10`
> - Nodo 2 (Servidor): `192.168.1.20`
> - Nodo 3 (Cliente): cualquier equipo de la LAN.
>
> Averigua la IP de cada equipo con `ipconfig` (Windows) o `ip addr` (Linux).

---

## NODO 1 — Base de Datos (MySQL en el puerto 3307, conexiones remotas)

### 1.1 Configurar el puerto y el bind-address
Edita el archivo de configuración de MySQL (`my.ini` en Windows, normalmente en
`C:\ProgramData\MySQL\MySQL Server 8.0\my.ini`; `my.cnf` en Linux) en la sección `[mysqld]`:

```ini
[mysqld]
port=3307
# Escuchar en todas las interfaces de red (no solo localhost)
bind-address=0.0.0.0
```

Reinicia el servicio de MySQL para aplicar los cambios:
- **Windows** (PowerShell como administrador):
  ```powershell
  Restart-Service MySQL80
  ```
- **Linux**:
  ```bash
  sudo systemctl restart mysql
  ```

### 1.2 Crear la base de datos y cargar el esquema
Copia `schema.sql` y `procedures.sql` al Nodo 1 y ejecútalos:

```bash
mysql -u root -p -P 3307 < schema.sql
mysql -u root -p -P 3307 bd_supergiros < procedures.sql
```

> `schema.sql` ejecuta `DROP DATABASE IF EXISTS bd_supergiros` al inicio: úsalo
> solo en la instalación inicial o cuando quieras reiniciar la base desde cero.

### 1.3 Crear un usuario con acceso remoto
Por seguridad, **no uses `root` en remoto**. Crea un usuario dedicado para el
Nodo 2. Conéctate (`mysql -u root -p -P 3307`) y ejecuta:

```sql
-- Reemplaza 192.168.1.20 por la IP del Nodo 2 (o '%' para cualquier host de la LAN)
CREATE USER 'supergiros'@'192.168.1.20' IDENTIFIED BY 'una_clave_fuerte';
GRANT SELECT, INSERT, UPDATE, DELETE, EXECUTE ON bd_supergiros.*
    TO 'supergiros'@'192.168.1.20';
FLUSH PRIVILEGES;
```

> `EXECUTE` es **indispensable**: el DAO invoca los procedimientos almacenados
> (`sp_crear_transaccion`, `sp_actualizar_estado_transaccion`, `sp_liquidar_transaccion`).

### 1.4 Abrir el puerto 3307 en el firewall
- **Windows** (PowerShell como administrador):
  ```powershell
  New-NetFirewallRule -DisplayName "MySQL 3307" -Direction Inbound `
      -Protocol TCP -LocalPort 3307 -Action Allow
  ```
- **Linux (ufw)**:
  ```bash
  sudo ufw allow 3307/tcp
  ```

### 1.5 Verificar
Desde el Nodo 2, prueba la conexión:
```bash
mysql -h 192.168.1.10 -P 3307 -u supergiros -p bd_supergiros -e "SHOW TABLES;"
```

---

## NODO 2 — Servidor Flask (expuesto en la IP local)

### 2.1 Instalar dependencias
Copia el proyecto al Nodo 2. Instala Python 3.10+ y las dependencias:

```bash
cd C:\Proyecto_SuperGiros
pip install -r requirements.txt
```

### 2.2 Apuntar las credenciales al Nodo 1
La configuración (`app/config.py`) lee variables de entorno con prefijo `SG_`.
**No edites el código**: define las variables apuntando al Nodo 1.

- **Windows** (PowerShell):
  ```powershell
  $env:SG_DB_HOST = "192.168.1.10"      # IP del Nodo 1
  $env:SG_DB_PORT = "3307"
  $env:SG_DB_USER = "supergiros"
  $env:SG_DB_PASSWORD = "una_clave_fuerte"
  $env:SG_DB_NAME = "bd_supergiros"
  $env:SG_HOST = "0.0.0.0"              # exponer en toda la red
  $env:SG_PORT = "5000"
  $env:SG_DEBUG = "0"                   # producción: desactivar debug
  ```
  Para que persistan entre reinicios, usa `setx` o configúralas como variables
  de entorno del sistema.

- **Linux**:
  ```bash
  export SG_DB_HOST=192.168.1.10 SG_DB_PORT=3307 SG_DB_USER=supergiros \
         SG_DB_PASSWORD='una_clave_fuerte' SG_DB_NAME=bd_supergiros \
         SG_HOST=0.0.0.0 SG_PORT=5000 SG_DEBUG=0
  ```

### 2.3 Iniciar el servidor

**Opción A — Servidor de desarrollo (rápido para pruebas):**
```bash
python app.py
```
`app.py` ya arranca con `host=0.0.0.0`, por lo que queda accesible en la red.

**Opción B — Servidor de producción (recomendado):**
El servidor de desarrollo de Flask no es apto para producción. Usa **waitress**
(multiplataforma, ideal en Windows):
```bash
pip install waitress
waitress-serve --host=0.0.0.0 --port=5000 --call app:create_app
```
En Linux también puedes usar gunicorn:
```bash
pip install gunicorn
gunicorn --bind 0.0.0.0:5000 "app:create_app()"
```

### 2.4 Abrir el puerto 5000 en el firewall
- **Windows** (PowerShell como administrador):
  ```powershell
  New-NetFirewallRule -DisplayName "Flask SuperGiros 5000" -Direction Inbound `
      -Protocol TCP -LocalPort 5000 -Action Allow
  ```
- **Linux (ufw)**:
  ```bash
  sudo ufw allow 5000/tcp
  ```

### 2.5 Verificar
Desde el propio Nodo 2:
```bash
curl http://localhost:5000/api/health
# -> {"service":"SuperGiros","status":"ok"}
```
La carpeta `comprobantes/` debe tener permisos de escritura (ahí se guardan los PDFs).

---

## NODO 3 — Cliente (acceso por navegador)

No requiere instalación. Desde cualquier equipo de la LAN, abre un navegador
(Chrome, Edge, Firefox) y visita la **IP del Nodo 2**:

```
http://192.168.1.20:5000
```

Credenciales de prueba precargadas:
- **Administrador:** documento `admin` / contraseña `admin123`
- **Cliente:** DNI `12345678` / contraseña `cliente123`

> El frontend (SPA) consume la API del mismo Nodo 2 mediante rutas relativas
> (`/api/...`), por lo que **no requiere configuración adicional** en el cliente.

---

## Solución de Problemas

| Síntoma | Causa probable | Solución |
|---------|----------------|----------|
| `Can't connect to MySQL server` desde Nodo 2 | Firewall/bind-address/puerto | Revisa 1.1 y 1.4; confirma `bind-address=0.0.0.0` y el puerto 3307 abierto |
| `Access denied for user` | Grant ligado a otra IP/host | Revisa 1.3: el host del `CREATE USER` debe coincidir con la IP del Nodo 2 |
| `PROCEDURE ... does not exist` | No se cargó `procedures.sql` | Ejecuta el paso 1.2 (carga de procedimientos) |
| El cliente no abre la página | Firewall del Nodo 2 o servidor caído | Revisa 2.3 y 2.4; prueba `http://localhost:5000` en el propio Nodo 2 |
| Comprobantes PDF no se generan | Permisos de `comprobantes/` | Da permisos de escritura a esa carpeta en el Nodo 2 |
| El WhatsApp abre número equivocado | Configuración en BD | Actualiza `numero_whatsapp_admin` en la tabla `configuraciones` |

---

## Checklist de Despliegue

- [ ] Nodo 1: MySQL escucha en `0.0.0.0:3307` y el servicio está reiniciado.
- [ ] Nodo 1: `schema.sql` y `procedures.sql` cargados en `bd_supergiros`.
- [ ] Nodo 1: usuario remoto `supergiros` creado con permiso `EXECUTE`.
- [ ] Nodo 1: puerto 3307 abierto en el firewall.
- [ ] Nodo 2: dependencias instaladas (`requirements.txt`).
- [ ] Nodo 2: variables `SG_*` apuntando al Nodo 1.
- [ ] Nodo 2: servidor corriendo en `0.0.0.0:5000` (waitress/gunicorn en producción).
- [ ] Nodo 2: puerto 5000 abierto en el firewall.
- [ ] Nodo 3: acceso confirmado vía `http://<IP_NODO_2>:5000`.
