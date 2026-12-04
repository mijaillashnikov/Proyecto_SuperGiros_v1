"""Poblador idempotente de datos sintéticos para el SIG (demo).

Uso (desde la raíz del proyecto):
    .venv\\Scripts\\python.exe scripts/seed_sig_demo.py          # limpia 8800* y vuelve a poblar
    .venv\\Scripts\\python.exe scripts/seed_sig_demo.py --clean  # solo elimina los datos de demo

Aislamiento: los usuarios sintéticos usan DNI 88000001..88000030 y email
@demo.supergiros.local. La limpieza exige AMBAS condiciones, de modo que nunca
toca usuarios reales ni el prefijo 9900 de pytest. Es un script de datos de
demostración (no parte de la app): inserta con INSERT directo para poder fijar
fechas históricas, lo que los procedimientos de la v1 no permiten.
"""
import argparse
import hashlib
import os
import random
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.dao.db import get_cursor  # noqa: E402

DNI_PREFIX = "8800"
EMAIL_DOMAIN = "@demo.supergiros.local"
N_CLIENTES = 30
N_VIP = 6            # ids 1..6: alto volumen (concentración Pareto)
N_SIN_TX = 6         # últimos 6 sin operaciones -> TAU = 24/30 = 80 %
PESO_BASE = 1.0
DECAIMIENTO = 0.95
PISO_PESO = 1.0
DIAS_HISTORIA = 110
# (días hacia atrás hasta, multiplicador): 30d > 60d > 90d en volumen, para que cambiar la ventana se note
BLOQUES_VOLUMEN = [(30, 2.2), (60, 1.0), (90, 0.45), (DIAS_HISTORIA, 0.25)]
# estados históricos por antigüedad: (completado, rechazada, operacion, verificar)
ESTADOS = ["completado", "rechazada", "operacion", "verificar"]
PESOS_ESTADO = [(30, [80, 7, 6, 7]), (60, [86, 9, 3, 2]), (DIAS_HISTORIA, [88, 10, 1, 1])]
N_TX_HISTORICAS = 290
BANCOS = ["bcp", "bbva", "interbank", "scotiabank"]
TASAS = {"giro": 0.015, "transferencia": 0.02}
NOMBRES = ["Luis", "María", "Carlos", "Ana", "Jorge", "Rosa", "Miguel", "Lucía", "Pedro", "Carmen",
           "Juan", "Elena", "Diego", "Sofía", "Raúl", "Patricia", "Víctor", "Gloria", "Hugo", "Marta"]
APELLIDOS = ["Quispe", "Huamán", "Flores", "Rojas", "Mendoza", "Vargas", "Castro", "Ramos",
             "Torres", "Chávez", "Salazar", "Paredes", "Cruz", "Núñez", "Soto"]


def limpiar(cur) -> tuple:
    """Elimina transacciones y usuarios de demo. Devuelve (n_tx, n_usuarios)."""
    filtro = "dni LIKE %s AND email LIKE %s"
    params = (DNI_PREFIX + "%", "%" + EMAIL_DOMAIN)
    cur.execute(
        f"DELETE FROM transacciones WHERE id_usuario IN (SELECT idUsuario FROM "
        f"(SELECT idUsuario FROM usuarios WHERE {filtro}) AS u)", params)
    n_tx = cur.rowcount
    cur.execute(f"DELETE FROM usuarios WHERE {filtro}", params)
    return n_tx, cur.rowcount


def _monto(rng, vip: bool) -> float:
    base = rng.lognormvariate(6.9, 0.45) if vip else rng.lognormvariate(5.2, 0.6)
    return round(min(max(base, 30.0), 6000.0), 2)


def _crear_usuarios(cur, rng, ahora) -> list:
    pw = hashlib.sha256(b"demo1234").hexdigest()
    usuarios = []
    for i in range(1, N_CLIENTES + 1):
        dni = f"{DNI_PREFIX}{i:04d}"
        nombre, ap, am = rng.choice(NOMBRES), rng.choice(APELLIDOS), rng.choice(APELLIDOS)
        registro = ahora - timedelta(days=rng.randint(DIAS_HISTORIA, DIAS_HISTORIA + 60))
        cur.execute(
            "INSERT INTO usuarios (dni, nombre, apellido_paterno, apellido_materno, email, celular,"
            " contrasena, fecha_registro, estado, rol) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'activo','cliente')",
            (dni, nombre, ap, am, f"demo{dni}{EMAIL_DOMAIN}", f"9{dni}", pw, registro))
        usuarios.append({"id": cur.lastrowid, "dni": dni, "nombre": f"{nombre} {ap} {am}",
                         "vip": i <= N_VIP, "activo": i <= N_CLIENTES - N_SIN_TX})
    return usuarios


def _fechas_historicas(rng, ahora) -> list:
    """Fechas con tendencia creciente, picos en fines de semana y quincenas."""
    dias = list(range(1, DIAS_HISTORIA + 1))  # días hacia atrás (hoy se genera aparte)
    pesos = []
    for d in dias:
        fecha = ahora - timedelta(days=d)
        w = 0.4 + 1.6 * (1 - d / DIAS_HISTORIA)          # crece hacia el presente
        w *= next(m for lim, m in BLOQUES_VOLUMEN if d <= lim)  # volumen diferenciado por bloque
        if fecha.weekday() >= 5:
            w *= 1.8                                       # fines de semana
        if fecha.day in (14, 15, 16, 29, 30, 31, 1):
            w *= 1.7                                       # quincenas / fin de mes
        pesos.append(w)
    elegidos = rng.choices(dias, weights=pesos, k=N_TX_HISTORICAS)
    return [(ahora - timedelta(days=d)).replace(hour=rng.randint(8, 20), minute=rng.randint(0, 59),
                                                  second=rng.randint(0, 59), microsecond=0)
            for d in elegidos]


def _insertar_tx(cur, u, ts, estado, rng):
    tipo = rng.choices(["giro", "transferencia"], weights=[45, 55])[0]
    monto = _monto(rng, u["vip"])
    comision = round(monto * TASAS[tipo], 2)
    dest = f"{rng.randint(10000000, 79999999)}"
    cur.execute(
        "INSERT INTO transacciones (`timestamp`, id_usuario, tipo, monto, estado, destinatario_dni,"
        " destinatario_nombre, remitente_dni, remitente_nombre, cuenta_destino, comision, banco_destino,"
        " concepto) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (ts, u["id"], tipo, monto, estado, dest,
         f"{rng.choice(NOMBRES)} {rng.choice(APELLIDOS)}", u["dni"], u["nombre"],
         f"{rng.randint(10**9, 10**10 - 1)}", comision, rng.choice(BANCOS), "Demo SIG"))


def poblar(cur, rng) -> tuple:
    ahora = datetime.now().replace(microsecond=0)
    usuarios = _crear_usuarios(cur, rng, ahora)
    activos = [u for u in usuarios if u["activo"]]
    # Decaimiento geométrico suave (ICC Top 10 realista ~72-82 %, sin un bloque VIP dominante)
    pesos = [PESO_BASE * DECAIMIENTO ** i + PISO_PESO for i in range(len(activos))]

    n = 0
    for ts in _fechas_historicas(rng, ahora):
        antig = (ahora - ts).days
        pesos_e = next(w for lim, w in PESOS_ESTADO if antig <= lim)
        estado = rng.choices(ESTADOS, weights=pesos_e)[0]
        _insertar_tx(cur, rng.choices(activos, weights=pesos)[0], ts, estado, rng)
        n += 1

    # Hoy: 8 completado + 2 operacion + 1 verificar  -> ICB ~9 % (dentro de la meta)
    minutos_hoy = max(int((ahora - ahora.replace(hour=0, minute=0, second=0)).total_seconds() // 60), 1)
    for estado in ["completado"] * 8 + ["operacion"] * 2 + ["verificar"]:
        ts = ahora - timedelta(minutes=rng.randint(0, minutos_hoy - 1), seconds=rng.randint(0, 59))
        _insertar_tx(cur, rng.choices(activos, weights=pesos)[0], min(ts, ahora), estado, rng)
        n += 1
    return len(usuarios), n


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Datos sintéticos de demo para el SIG (DNI 8800xxxx).")
    parser.add_argument("--clean", action="store_true", help="solo eliminar los datos de demo")
    args = parser.parse_args(argv)

    with get_cursor(commit=True) as cur:
        n_tx, n_us = limpiar(cur)
        if args.clean:
            print(f"Limpieza: {n_tx} transacciones y {n_us} usuarios de demo eliminados.")
            return 0
        if n_us:
            print(f"Datos previos eliminados: {n_tx} transacciones, {n_us} usuarios.")
        usuarios, txs = poblar(cur, random.Random(8800))
    print(f"Seed completado: {usuarios} clientes (DNI {DNI_PREFIX}0001..{DNI_PREFIX}{N_CLIENTES:04d}) "
          f"y {txs} transacciones.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
