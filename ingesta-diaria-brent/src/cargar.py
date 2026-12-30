"""
La carga incremental.

Es el corazon del pipeline y resuelve tres cosas:

1. INCREMENTAL. No vuelve a procesar los 10.000 dias cada vez. Mira cual
   es la ultima fecha que ya tiene (la marca de agua) y trabaja solo
   desde ahi hacia adelante.

2. RELECTURA. Ademas retrocede unos dias sobre lo ya cargado, porque el
   origen a veces corrige un precio pasado. Solo mirar hacia adelante
   significa quedarse con el dato viejo para siempre.

3. IDEMPOTENTE. Ejecutarlo diez veces seguidas deja la base igual que
   ejecutarlo una. La clave primaria sobre la fecha hace imposible
   duplicar, y el upsert decide si la fila es nueva, es una correccion,
   o no cambio nada.
"""

import datetime as dt
import logging
import time

import duckdb
import pandas as pd

from . import validar
from .config import BASE_DATOS, DIAS_DE_RELECTURA, RAIZ, TOLERANCIA_FILAS_PERDIDAS
from .validar import BLOQUEAR, Alerta

log = logging.getLogger(__name__)


class OrigenIncompleto(Exception):
    """El origen devolvio menos datos de los que ya tengo guardados."""


def conectar(ruta=BASE_DATOS) -> duckdb.DuckDBPyConnection:
    """Abre la base y se asegura de que el esquema exista."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(ruta))
    con.execute((RAIZ / "sql" / "01_esquema.sql").read_text(encoding="utf-8"))
    return con


def marca_de_agua(con) -> dt.date | None:
    """La fecha mas reciente que ya tengo cargada. None si la tabla esta vacia."""
    return con.execute("SELECT MAX(fecha) FROM precios_brent").fetchall()[0][0]


def ventana_a_procesar(df: pd.DataFrame, marca: dt.date | None) -> pd.DataFrame:
    """
    Decide que filas del origen hay que mirar en esta ejecucion.

    Sin marca de agua (primera carga) se procesa todo. Con marca de agua,
    solo desde unos dias antes de ella: eso cubre lo nuevo y ademas
    permite detectar correcciones recientes.
    """
    if marca is None:
        return df

    desde = marca - dt.timedelta(days=DIAS_DE_RELECTURA)
    return df[df["fecha"] >= desde].reset_index(drop=True)


def _validar_solo_la_ventana(df_origen: pd.DataFrame, ventana: pd.DataFrame):
    """
    Valida la ventana, no el archivo entero.

    Esto arregla un defecto que tenia la primera version: como validaba
    todo el CSV en cada ejecucion, volvia a detectar las mismas 18
    anomalias historicas y las insertaba de nuevo cada vez. Tres
    ejecuciones dejaban 54 alertas identicas.

    El detalle es que las validaciones de hueco y de variacion necesitan
    la fila anterior para comparar. Asi que valido la ventana mas una
    fila de contexto, y despues descarto las alertas que caen fuera de
    la ventana.
    """
    if ventana.empty:
        return ventana, []

    primera = ventana["fecha"].min()
    anteriores = df_origen[df_origen["fecha"] < primera].tail(1)
    con_contexto = pd.concat([anteriores, ventana], ignore_index=True)

    limpio, alertas = validar.validar(con_contexto)

    limpio = limpio[limpio["fecha"] >= primera].reset_index(drop=True)
    alertas = [a for a in alertas if a.fecha_dato is None or a.fecha_dato >= primera]
    return limpio, alertas


def _comparar_con_lo_guardado(con, df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """
    Separa las filas en tres grupos: nuevas, corregidas y sin cambio.

    Hacer esta comparacion antes de escribir permite informar con
    exactitud que paso, en vez de decir solo "se cargaron N filas".
    """
    if df.empty:
        vacio = df.iloc[0:0]
        return {"nuevas": vacio, "corregidas": vacio, "sin_cambio": vacio}

    con.register("entrante", df)
    comparacion = con.execute(
        """
        SELECT e.fecha,
               e.precio,
               g.precio AS precio_guardado
        FROM entrante e
        LEFT JOIN precios_brent g USING (fecha)
        """
    ).fetchdf()
    con.unregister("entrante")

    es_nueva = comparacion["precio_guardado"].isna()
    # Comparo con tolerancia porque son numeros con decimales: dos valores
    # identicos pueden diferir en el ultimo bit y parecer una correccion.
    cambio = (~es_nueva) & (
        (comparacion["precio"] - comparacion["precio_guardado"]).abs() > 1e-9
    )

    return {
        "nuevas": comparacion[es_nueva][["fecha", "precio"]],
        "corregidas": comparacion[cambio][["fecha", "precio"]],
        "sin_cambio": comparacion[~es_nueva & ~cambio][["fecha", "precio"]],
    }


def _escribir(con, nuevas: pd.DataFrame, corregidas: pd.DataFrame, ahora) -> None:
    """
    Escribe con upsert. La clausula ON CONFLICT es lo que hace que
    repetir la ejecucion no duplique nada.
    """
    a_escribir = pd.concat([nuevas, corregidas], ignore_index=True)
    if a_escribir.empty:
        return

    a_escribir = a_escribir.assign(cargado_en=ahora, actualizado_en=ahora)
    con.register("a_escribir", a_escribir)
    con.execute(
        """
        INSERT INTO precios_brent (fecha, precio, cargado_en, actualizado_en, veces_corregido)
        SELECT fecha, precio, cargado_en, actualizado_en, 0 FROM a_escribir
        ON CONFLICT (fecha) DO UPDATE SET
            precio          = EXCLUDED.precio,
            actualizado_en  = EXCLUDED.actualizado_en,
            veces_corregido = precios_brent.veces_corregido + 1
        """
    )
    con.unregister("a_escribir")


def _guardar_alertas(con, ejecucion_id: int, alertas: list[Alerta], ahora) -> int:
    """
    Guarda las alertas nuevas, sin repetir las que ya estaban.

    Esto lo descubrieron las pruebas. Validar solo la ventana no basta:
    si una anomalia cae DENTRO de los dias de relectura, se vuelve a
    detectar en cada ejecucion. Sin este filtro, una alerta del ultimo
    dia se duplicaba todos los dias hasta salir de la ventana.

    Una alerta describe un dato concreto, asi que la identidad es el par
    (tipo, fecha_dato). Si ya existe, no se vuelve a insertar.
    """
    insertadas = 0
    for a in alertas:
        ya_esta = con.execute(
            """SELECT COUNT(*) FROM alertas_calidad
               WHERE tipo = ? AND fecha_dato IS NOT DISTINCT FROM ?""",
            [a.tipo, a.fecha_dato],
        ).fetchall()[0][0]

        if ya_esta:
            continue

        con.execute(
            """INSERT INTO alertas_calidad
               (ejecucion_id, tipo, severidad, fecha_dato, detalle, creado_en)
               VALUES (?, ?, ?, ?, ?, ?)""",
            [ejecucion_id, a.tipo, a.severidad, a.fecha_dato, a.detalle, ahora],
        )
        insertadas += 1

    return insertadas


def cargar(con, df_origen: pd.DataFrame) -> dict:
    """
    Ejecuta la carga completa y deja constancia en la tabla de ejecuciones.

    Recibe el archivo del origen entero y se encarga de recortar la
    ventana, validarla y escribir. Devuelve un resumen de lo que paso.
    """
    inicio = time.perf_counter()
    ahora = dt.datetime.now()

    ejecucion_id = con.execute(
        """INSERT INTO ejecuciones (inicio, estado, filas_en_origen)
           VALUES (?, 'EN_CURSO', ?) RETURNING id""",
        [ahora, len(df_origen)],
    ).fetchall()[0][0]

    try:
        marca_antes = marca_de_agua(con)
        guardadas = con.execute("SELECT COUNT(*) FROM precios_brent").fetchall()[0][0]

        # Si el origen trae menos filas de las que ya tengo, algo se
        # rompio alla. Prefiero detenerme antes que sobrescribir datos
        # buenos con un archivo truncado.
        if guardadas - len(df_origen) > TOLERANCIA_FILAS_PERDIDAS:
            raise OrigenIncompleto(
                f"El origen trae {len(df_origen)} filas pero ya tengo {guardadas}. "
                f"Parece un archivo incompleto, no cargo nada"
            )

        ventana = ventana_a_procesar(df_origen, marca_antes)
        ventana, alertas = _validar_solo_la_ventana(df_origen, ventana)
        grupos = _comparar_con_lo_guardado(con, ventana)

        con.execute("BEGIN TRANSACTION")
        _escribir(con, grupos["nuevas"], grupos["corregidas"], ahora)
        con.execute("COMMIT")

        marca_despues = marca_de_agua(con)
        alertas_nuevas = _guardar_alertas(con, ejecucion_id, alertas, ahora)

        bloqueantes = sum(1 for a in alertas if a.severidad == BLOQUEAR)
        estado = "EXITO_CON_ALERTAS" if alertas else "EXITO"
        if bloqueantes:
            estado = "EXITO_CON_ALERTAS"

        resumen = {
            "ejecucion_id": ejecucion_id,
            "estado": estado,
            "filas_en_origen": len(df_origen),
            "filas_evaluadas": len(ventana),
            "nuevas": len(grupos["nuevas"]),
            "corregidas": len(grupos["corregidas"]),
            "sin_cambio": len(grupos["sin_cambio"]),
            "marca_antes": marca_antes,
            "marca_despues": marca_despues,
            "alertas": alertas_nuevas,
        }

        con.execute(
            """UPDATE ejecuciones SET
                 fin = ?, estado = ?, filas_evaluadas = ?, filas_nuevas = ?,
                 filas_corregidas = ?, filas_sin_cambio = ?,
                 marca_agua_antes = ?, marca_agua_despues = ?,
                 duracion_segundos = ?, mensaje = ?
               WHERE id = ?""",
            [
                dt.datetime.now(), estado, len(ventana), len(grupos["nuevas"]),
                len(grupos["corregidas"]), len(grupos["sin_cambio"]),
                marca_antes, marca_despues,
                round(time.perf_counter() - inicio, 3),
                f"{alertas_nuevas} alertas nuevas" if alertas_nuevas else "Sin alertas nuevas",
                ejecucion_id,
            ],
        )
        return resumen

    except Exception as e:
        try:
            con.execute("ROLLBACK")
        except duckdb.Error:
            pass
        con.execute(
            """UPDATE ejecuciones SET fin = ?, estado = 'FALLO',
                 duracion_segundos = ?, mensaje = ? WHERE id = ?""",
            [dt.datetime.now(), round(time.perf_counter() - inicio, 3),
             str(e)[:500], ejecucion_id],
        )
        raise
