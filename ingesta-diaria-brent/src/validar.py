"""
Validaciones de calidad.

Dos niveles, y la diferencia entre ellos es la decision mas importante
de este modulo:

  BLOQUEAR  el dato no entra. Solo para cosas que son imposibles
            (un precio negativo, una fecha del futuro).

  REVISAR   el dato entra, pero queda una alerta para que alguien lo
            mire. Para cosas raras pero posibles.

La variacion diaria es el caso que lo explica. El 21 de abril de 2020 el
Brent cayo 47,47 % en un dia. Un pipeline que tratara eso como error
habria rechazado el dato mas importante de la serie. Por eso una
variacion enorme avisa, pero no bloquea.
"""

import datetime as dt
import logging
from dataclasses import dataclass

import pandas as pd

from .config import (
    HUECO_MAXIMO_DIAS,
    PRECIO_MAXIMO,
    PRECIO_MINIMO,
    VARIACION_PARA_REVISAR_PCT,
)

log = logging.getLogger(__name__)

BLOQUEAR = "BLOQUEAR"
REVISAR = "REVISAR"


@dataclass
class Alerta:
    tipo: str
    severidad: str
    detalle: str
    fecha_dato: dt.date | None = None


def _precio_fuera_de_rango(df: pd.DataFrame) -> list[Alerta]:
    """Un precio fuera del rango historico casi seguro es un error del origen."""
    fuera = df[(df["precio"] < PRECIO_MINIMO) | (df["precio"] > PRECIO_MAXIMO)]
    return [
        Alerta(
            tipo="precio_fuera_de_rango",
            severidad=BLOQUEAR,
            fecha_dato=fila.fecha,
            detalle=(
                f"Precio {fila.precio} fuera del rango permitido "
                f"[{PRECIO_MINIMO}, {PRECIO_MAXIMO}]"
            ),
        )
        for fila in fuera.itertuples()
    ]


def _fecha_en_el_futuro(df: pd.DataFrame) -> list[Alerta]:
    """Un precio con fecha futura no puede ser real."""
    hoy = dt.date.today()
    futuras = df[df["fecha"] > hoy]
    return [
        Alerta(
            tipo="fecha_futura",
            severidad=BLOQUEAR,
            fecha_dato=fila.fecha,
            detalle=f"La fecha {fila.fecha} es posterior a hoy ({hoy})",
        )
        for fila in futuras.itertuples()
    ]


def _hueco_largo(df: pd.DataFrame) -> list[Alerta]:
    """
    El mercado no cotiza fines de semana ni feriados, asi que los huecos
    son normales. Lo que no es normal es un hueco mas largo que el maximo
    observado en 39 anios de historia.
    """
    if len(df) < 2:
        return []

    fechas = pd.to_datetime(df["fecha"]).sort_values()
    diferencias = fechas.diff().dt.days

    alertas = []
    for i, dias in diferencias.items():
        if pd.notna(dias) and dias > HUECO_MAXIMO_DIAS:
            alertas.append(
                Alerta(
                    tipo="hueco_largo",
                    severidad=REVISAR,
                    fecha_dato=fechas[i].date(),
                    detalle=(
                        f"{int(dias)} dias sin datos antes de {fechas[i].date()}. "
                        f"El hueco mas largo de la historia fue {HUECO_MAXIMO_DIAS} dias"
                    ),
                )
            )
    return alertas


def _variacion_extrema(df: pd.DataFrame) -> list[Alerta]:
    """
    Avisa de saltos grandes, sin bloquearlos. Ver la nota de arriba sobre
    abril de 2020.
    """
    if len(df) < 2:
        return []

    orden = df.sort_values("fecha").reset_index(drop=True)
    variacion = orden["precio"].pct_change() * 100

    alertas = []
    for i, var in variacion.items():
        if pd.notna(var) and abs(var) > VARIACION_PARA_REVISAR_PCT:
            alertas.append(
                Alerta(
                    tipo="variacion_extrema",
                    severidad=REVISAR,
                    fecha_dato=orden.loc[i, "fecha"],
                    detalle=(
                        f"El precio vario {var:+.2f}% respecto al dia anterior "
                        f"({orden.loc[i - 1, 'precio']} -> {orden.loc[i, 'precio']}). "
                        f"Puede ser real: conviene contrastar con una noticia de ese dia"
                    ),
                )
            )
    return alertas


def validar(df: pd.DataFrame) -> tuple[pd.DataFrame, list[Alerta]]:
    """
    Pasa todas las validaciones.

    Devuelve el DataFrame sin las filas bloqueadas, y la lista completa
    de alertas (bloqueantes y de revision).
    """
    alertas: list[Alerta] = []
    alertas += _precio_fuera_de_rango(df)
    alertas += _fecha_en_el_futuro(df)
    alertas += _hueco_largo(df)
    alertas += _variacion_extrema(df)

    fechas_bloqueadas = {a.fecha_dato for a in alertas if a.severidad == BLOQUEAR}
    limpio = df[~df["fecha"].isin(fechas_bloqueadas)] if fechas_bloqueadas else df

    if fechas_bloqueadas:
        log.warning("Bloqueo %d filas por fallos de validacion", len(fechas_bloqueadas))
    revisar = sum(1 for a in alertas if a.severidad == REVISAR)
    if revisar:
        log.info("%d alertas para revisar (el dato entra igual)", revisar)

    return limpio.reset_index(drop=True), alertas
