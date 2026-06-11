-- =====================================================================
-- SuperGiros - Script de Base de Datos (Fase 1)
-- Motor: MySQL 5.7+ / 8.x
-- Codificación: utf8mb4
--
-- Este script crea la base de datos bd_supergiros y sus tablas,
-- respetando las columnas derivadas del sistema histórico (Google Sheets).
-- Migra la antigua hoja "administrador" como un registro dentro de
-- la tabla usuarios con rol = 'admin'.
-- =====================================================================

DROP DATABASE IF EXISTS bd_supergiros;
CREATE DATABASE bd_supergiros
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;
USE bd_supergiros;

-- ---------------------------------------------------------------------
-- Tabla: usuarios
-- Unifica clientes y administradores (campo rol).
-- ---------------------------------------------------------------------
CREATE TABLE usuarios (
    idUsuario           INT AUTO_INCREMENT PRIMARY KEY,
    dni                 VARCHAR(20)  NOT NULL,
    nombre              VARCHAR(100) NOT NULL,
    apellido_paterno    VARCHAR(100) DEFAULT NULL,
    apellido_materno    VARCHAR(100) DEFAULT NULL,
    email               VARCHAR(150) DEFAULT NULL,
    celular             VARCHAR(20)  DEFAULT NULL,
    contrasena          VARCHAR(255) NOT NULL,          -- SHA-256 hex (compatibilidad histórica)
    fecha_registro      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    estado              VARCHAR(20)  NOT NULL DEFAULT 'activo',
    rol                 VARCHAR(20)  NOT NULL DEFAULT 'cliente',
    ultima_actualizacion DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_usuarios_dni (dni),
    UNIQUE KEY uq_usuarios_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- Tabla: transacciones
-- Registra giros y transferencias. Estado inicial: 'verificar'.
-- Flujo de estados: verificar -> operacion -> completado | rechazada
-- (se admiten también 'pendiente' y 'pagado' del esquema base).
-- ---------------------------------------------------------------------
CREATE TABLE transacciones (
    id                  INT AUTO_INCREMENT PRIMARY KEY,
    `timestamp`         DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    id_usuario          INT          NOT NULL,
    tipo                ENUM('giro','transferencia') NOT NULL,
    monto               DECIMAL(12,2) NOT NULL,
    estado              VARCHAR(20)  NOT NULL DEFAULT 'verificar',
    destinatario_dni    VARCHAR(20)  DEFAULT NULL,
    destinatario_nombre VARCHAR(150) DEFAULT NULL,
    remitente_dni       VARCHAR(20)  DEFAULT NULL,
    remitente_nombre    VARCHAR(150) DEFAULT NULL,
    cuenta_destino      VARCHAR(50)  DEFAULT NULL,
    comprobante_url     VARCHAR(255) DEFAULT NULL,
    comision            DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    banco_destino       VARCHAR(50)  DEFAULT NULL,
    concepto            VARCHAR(255) DEFAULT NULL,       -- preservado del flujo histórico
    ultima_actualizacion DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_transacciones_usuario
        FOREIGN KEY (id_usuario) REFERENCES usuarios (idUsuario)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    KEY idx_transacciones_estado (estado),
    KEY idx_transacciones_usuario (id_usuario)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- Tabla: configuraciones
-- Parámetros globales del sistema (una sola fila).
-- tasa_comision es la requerida por el esquema base; se conservan las
-- tasas diferenciadas por tipo del sistema histórico (giro/transferencia).
-- ---------------------------------------------------------------------
CREATE TABLE configuraciones (
    id                          INT AUTO_INCREMENT PRIMARY KEY,
    tasa_comision               DECIMAL(6,4) NOT NULL DEFAULT 0.0200,
    tasa_comision_giro          DECIMAL(6,4) NOT NULL DEFAULT 0.0150,
    tasa_comision_transferencia DECIMAL(6,4) NOT NULL DEFAULT 0.0200,
    numero_whatsapp_admin       VARCHAR(20)  NOT NULL DEFAULT '51933429201'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- =====================================================================
-- DATOS INICIALES (SEED)
-- =====================================================================

-- Configuración por defecto (tasas y número de WhatsApp del administrador).
INSERT INTO configuraciones
    (tasa_comision, tasa_comision_giro, tasa_comision_transferencia, numero_whatsapp_admin)
VALUES
    (0.0200, 0.0150, 0.0200, '51933429201');

-- Administrador por defecto (migrado de la antigua hoja "administrador").
-- Usuario: admin   |   Contraseña: admin123
-- Hash SHA-256 de 'admin123': 240be518fabd2724ddb6f04eeb1da5967448d7e831c08c8fa822809f74c720a9
INSERT INTO usuarios
    (dni, nombre, apellido_paterno, apellido_materno, email, celular, contrasena, estado, rol)
VALUES
    ('admin', 'Administrador', 'SuperGiros', '', 'admin@supergiros.local', '',
     '240be518fabd2724ddb6f04eeb1da5967448d7e831c08c8fa822809f74c720a9',
     'activo', 'admin');

-- Usuario cliente de ejemplo (opcional, para pruebas).
-- DNI: 12345678   |   Contraseña: cliente123
-- Hash SHA-256 de 'cliente123': e3b0... (se calcula abajo)
INSERT INTO usuarios
    (dni, nombre, apellido_paterno, apellido_materno, email, celular, contrasena, estado, rol)
VALUES
    ('12345678', 'Juan', 'Perez', 'Gomez', 'juan.perez@example.com', '999111222',
     SHA2('cliente123', 256),
     'activo', 'cliente');

-- =====================================================================
-- PROCEDIMIENTOS ALMACENADOS
-- =====================================================================
-- La capa DAO (Python) invoca EXCLUSIVAMENTE estos procedimientos para las
-- inserciones y los cambios de estado de transacciones:
--     sp_crear_transaccion, sp_actualizar_estado_transaccion, sp_liquidar_transaccion
--
-- Sus definiciones viven en el archivo aparte `procedures.sql` (usa el
-- delimitador $$, por lo que no pueden ejecutarse en este mismo lote SQL).
--
-- Para una instalación nueva desde cero, cárgalos justo después de este script:
--     mysql -u root -p -P 3307 bd_supergiros < procedures.sql
--
-- NOTA: Si importas un dump completo de la base de datos (mysqldump, que ya
-- incluye los procedimientos), este paso NO es necesario: la carga es única.
-- =====================================================================
