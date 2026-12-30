"""
Descarga el CSV de precios desde el origen.

Lo unico que hace es traer el archivo y comprobar que lo que llego se
parece a lo que esperaba. No limpia ni transforma nada: eso es trabajo
de la carga.
"""

import logging
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

from .config import CSV_CRUDO, DIR_DATOS, URL_ORIGEN

log = logging.getLogger(__name__)

COLUMNAS_ESPERADAS = {"Date", "Price"}


class OrigenNoDisponible(Exception):
    """El origen no respondio o devolvio algo que no puedo usar."""


def descargar(url: str = URL_ORIGEN, destino: Path = CSV_CRUDO) -> Path:
    """Baja el CSV. Devuelve la ruta al archivo descargado."""
    DIR_DATOS.mkdir(parents=True, exist_ok=True)

    # Escribo primero en un temporal y luego renombro. Si la descarga se
    # corta a la mitad, el archivo bueno de la ejecucion anterior sigue
    # intacto en vez de quedar pisado por uno incompleto.
    temporal = destino.with_suffix(".parcial")

    log.info("Descargando desde %s", url)
    try:
        urllib.request.urlretrieve(url, temporal)
    except (urllib.error.URLError, urllib.error.HTTPError, OSError) as e:
        temporal.unlink(missing_ok=True)
        raise OrigenNoDisponible(f"No pude descargar el archivo: {e}") from e

    temporal.replace(destino)
    log.info("Descargado: %.1f KB", destino.stat().st_size / 1024)
    return destino


def leer(ruta: Path = CSV_CRUDO) -> pd.DataFrame:
    """
    Lee el CSV y lo deja con los nombres y tipos que usa el resto del
    pipeline. Si la estructura del archivo cambio, falla aqui y no mas
    adelante con un error confuso.
    """
    if not ruta.exists():
        raise OrigenNoDisponible(f"No encuentro {ruta}. Hay que descargar primero.")

    df = pd.read_csv(ruta)

    faltantes = COLUMNAS_ESPERADAS - set(df.columns)
    if faltantes:
        raise OrigenNoDisponible(
            f"El origen cambio de formato. Faltan columnas: {sorted(faltantes)}. "
            f"Llegaron: {sorted(df.columns)}"
        )

    df = df.rename(columns={"Date": "fecha", "Price": "precio"})[["fecha", "precio"]]
    df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce").dt.date
    df["precio"] = pd.to_numeric(df["precio"], errors="coerce")

    # Filas que no se pudieron interpretar. Las quito y lo digo en el log,
    # en vez de dejarlas pasar como nulos silenciosos.
    rotas = df["fecha"].isna() | df["precio"].isna()
    if rotas.any():
        log.warning("Descarto %d filas ilegibles del origen", int(rotas.sum()))
        df = df[~rotas]

    # Si el origen trajera la misma fecha dos veces, me quedo con la
    # ultima aparicion, que es la correccion mas reciente.
    duplicadas = df["fecha"].duplicated().sum()
    if duplicadas:
        log.warning("El origen trae %d fechas repetidas, me quedo con la ultima", duplicadas)
        df = df.drop_duplicates(subset="fecha", keep="last")

    return df.sort_values("fecha").reset_index(drop=True)
