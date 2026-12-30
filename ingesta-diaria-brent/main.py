"""
Punto de entrada del pipeline.

    python main.py                 descarga y carga
    python main.py --sin-descarga  usa el CSV que ya esta en disco
    python main.py --estado        muestra como quedo la base, sin cargar

Devuelve codigo 0 si todo fue bien y 1 si fallo, para que el script de
bash y cualquier orquestador puedan saber que paso sin leer el log.
"""

import argparse
import logging
import sys

from src import cargar as modulo_carga
from src import extraer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("pipeline")


def mostrar_estado(con) -> None:
    filas, minimo, maximo = con.execute(
        "SELECT COUNT(*), MIN(fecha), MAX(fecha) FROM precios_brent"
    ).fetchone()

    print(f"\nPrecios guardados : {filas:,}")
    print(f"Desde             : {minimo}")
    print(f"Hasta             : {maximo}")

    print("\nUltimas ejecuciones")
    print(con.execute(
        """SELECT id, estado, filas_nuevas AS nuevas, filas_corregidas AS correg,
                  filas_sin_cambio AS igual, ROUND(duracion_segundos, 2) AS seg
           FROM ejecuciones ORDER BY id DESC LIMIT 5"""
    ).fetchdf().to_string(index=False))

    pendientes = con.execute(
        "SELECT COUNT(*) FROM alertas_calidad WHERE severidad = 'REVISAR'"
    ).fetchone()[0]
    if pendientes:
        print(f"\nAlertas para revisar: {pendientes}")
        print(con.execute(
            """SELECT fecha_dato, tipo, detalle FROM alertas_calidad
               WHERE severidad = 'REVISAR' ORDER BY fecha_dato DESC LIMIT 5"""
        ).fetchdf().to_string(index=False))


def main() -> int:
    ap = argparse.ArgumentParser(description="Carga diaria de precios del Brent")
    ap.add_argument("--sin-descarga", action="store_true",
                    help="No descarga, usa el CSV que ya esta en disco")
    ap.add_argument("--estado", action="store_true",
                    help="Solo muestra el estado de la base")
    args = ap.parse_args()

    con = modulo_carga.conectar()

    if args.estado:
        mostrar_estado(con)
        return 0

    try:
        if not args.sin_descarga:
            extraer.descargar()

        df = extraer.leer()
        log.info("El origen trae %s filas", f"{len(df):,}")

        resumen = modulo_carga.cargar(con, df)

    except (extraer.OrigenNoDisponible, modulo_carga.OrigenIncompleto) as e:
        log.error("%s", e)
        return 1

    log.info(
        "Nuevas: %d | corregidas: %d | sin cambio: %d | marca de agua: %s -> %s",
        resumen["nuevas"], resumen["corregidas"], resumen["sin_cambio"],
        resumen["marca_antes"], resumen["marca_despues"],
    )

    if resumen["alertas"]:
        log.warning("%d alertas registradas. Revisalas con: python main.py --estado",
                    resumen["alertas"])

    return 0


if __name__ == "__main__":
    sys.exit(main())
