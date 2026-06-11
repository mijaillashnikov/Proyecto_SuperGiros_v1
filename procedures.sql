-- =====================================================================
-- SuperGiros - Procedimientos Almacenados
-- Encapsula las inserciones y actualizaciones de estado de transacciones.
-- La capa DAO (Python) los invoca exclusivamente mediante callproc.
--
-- Cargar en la base de datos bd_supergiros:
--   mysql -u root -p -P 3307 bd_supergiros < procedures.sql
-- (o ejecutar este script desde tu gestor de BD).
-- =====================================================================

USE bd_supergiros;

DROP PROCEDURE IF EXISTS sp_crear_transaccion;
DROP PROCEDURE IF EXISTS sp_actualizar_estado_transaccion;
DROP PROCEDURE IF EXISTS sp_liquidar_transaccion;

DELIMITER $$

-- ---------------------------------------------------------------------
-- Inserta una nueva transacción y devuelve su ID generado (OUT p_id).
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_crear_transaccion(
    IN  p_id_usuario          INT,
    IN  p_tipo                VARCHAR(20),
    IN  p_monto               DECIMAL(12,2),
    IN  p_estado              VARCHAR(20),
    IN  p_destinatario_dni    VARCHAR(20),
    IN  p_destinatario_nombre VARCHAR(150),
    IN  p_remitente_dni       VARCHAR(20),
    IN  p_remitente_nombre    VARCHAR(150),
    IN  p_cuenta_destino      VARCHAR(50),
    IN  p_comision            DECIMAL(12,2),
    IN  p_banco_destino       VARCHAR(50),
    IN  p_concepto            VARCHAR(255),
    OUT p_id                  INT
)
BEGIN
    INSERT INTO transacciones (
        id_usuario, tipo, monto, estado, destinatario_dni, destinatario_nombre,
        remitente_dni, remitente_nombre, cuenta_destino, comision, banco_destino, concepto
    ) VALUES (
        p_id_usuario, p_tipo, p_monto, p_estado, p_destinatario_dni, p_destinatario_nombre,
        p_remitente_dni, p_remitente_nombre, p_cuenta_destino, p_comision, p_banco_destino, p_concepto
    );
    SET p_id = LAST_INSERT_ID();
END $$

-- ---------------------------------------------------------------------
-- Actualiza el estado de una transacción. Devuelve filas afectadas.
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_actualizar_estado_transaccion(
    IN  p_id     INT,
    IN  p_estado VARCHAR(20),
    OUT p_filas  INT
)
BEGIN
    UPDATE transacciones SET estado = p_estado WHERE id = p_id;
    SET p_filas = ROW_COUNT();
END $$

-- ---------------------------------------------------------------------
-- Liquida una transacción: guarda la URL del comprobante y, opcionalmente,
-- cambia el estado (típicamente a 'completado'). Devuelve filas afectadas.
-- ---------------------------------------------------------------------
CREATE PROCEDURE sp_liquidar_transaccion(
    IN  p_id              INT,
    IN  p_comprobante_url VARCHAR(255),
    IN  p_estado          VARCHAR(20),
    OUT p_filas           INT
)
BEGIN
    IF p_estado IS NULL OR p_estado = '' THEN
        UPDATE transacciones SET comprobante_url = p_comprobante_url WHERE id = p_id;
    ELSE
        UPDATE transacciones
           SET comprobante_url = p_comprobante_url, estado = p_estado
         WHERE id = p_id;
    END IF;
    SET p_filas = ROW_COUNT();
END $$

DELIMITER ;
