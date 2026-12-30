"""
Pruebas del pipeline.

Cada prueba cubre un escenario que puede pasar de verdad en produccion,
no una funcion aislada. Si una de estas falla, el pipeline esta roto de
una forma que importa.
"""

import datetime as dt

import pandas as pd
import pytest

from src import cargar as modulo_carga
from src import validar
from src.validar import BLOQUEAR, REVISAR


def serie(pares):
    """Construye un DataFrame de precios a partir de (fecha, precio)."""
    return pd.DataFrame(
        {
            "fecha": [dt.date.fromisoformat(f) for f, _ in pares],
            "precio": [p for _, p in pares],
        }
    )


# Una semana de lunes a viernes, con el fin de semana ausente como en los
# datos reales.
BASE = serie([
    ("2024-01-01", 77.0), ("2024-01-02", 78.0), ("2024-01-03", 77.5),
    ("2024-01-04", 79.0), ("2024-01-05", 80.0),
])


@pytest.fixture
def con(tmp_path):
    """Una base nueva y vacia para cada prueba."""
    conexion = modulo_carga.conectar(tmp_path / "prueba.duckdb")
    yield conexion
    conexion.close()


def contar(con):
    return con.execute("SELECT COUNT(*) FROM precios_brent").fetchall()[0][0]


# --- Lo esencial: que no duplique -----------------------------------------

def test_la_primera_carga_mete_todo(con):
    r = modulo_carga.cargar(con, BASE)
    assert r["nuevas"] == 5
    assert contar(con) == 5


def test_cargar_lo_mismo_tres_veces_no_duplica(con):
    """
    La prueba mas importante del proyecto. Si esta falla, el pipeline no
    se puede ejecutar dos veces el mismo dia sin corromper los datos.
    """
    modulo_carga.cargar(con, BASE)
    modulo_carga.cargar(con, BASE)
    r = modulo_carga.cargar(con, BASE)

    assert contar(con) == 5
    assert r["nuevas"] == 0
    assert r["corregidas"] == 0


def test_solo_entra_lo_nuevo(con):
    """Una serie larga, para que se note que no reprocesa todo."""
    largo = serie([(f"2024-03-{d:02d}", 80.0 + d) for d in range(1, 29)])
    modulo_carga.cargar(con, largo)

    con_dia_extra = pd.concat([largo, serie([("2024-03-29", 95.0)])], ignore_index=True)
    r = modulo_carga.cargar(con, con_dia_extra)

    assert r["nuevas"] == 1
    assert contar(con) == 29
    # Evalua solo la ventana de relectura, no las 29 filas.
    assert r["filas_evaluadas"] < 12


# --- Correcciones del origen ----------------------------------------------

def test_detecta_que_el_origen_corrigio_un_precio(con):
    """
    Si el origen cambia un precio ya cargado, el pipeline tiene que
    actualizarlo y dejar constancia. Esto es lo que justifica releer
    unos dias hacia atras en vez de mirar solo hacia adelante.
    """
    modulo_carga.cargar(con, BASE)

    corregido = BASE.copy()
    corregido.loc[corregido["fecha"] == dt.date(2024, 1, 5), "precio"] = 85.0
    r = modulo_carga.cargar(con, corregido)

    assert r["corregidas"] == 1
    assert contar(con) == 5  # corrige, no agrega

    precio, veces = con.execute(
        "SELECT precio, veces_corregido FROM precios_brent WHERE fecha = '2024-01-05'"
    ).fetchall()[0]
    assert precio == 85.0
    assert veces == 1


def test_una_correccion_demasiado_vieja_no_se_ve(con):
    """
    Limitacion conocida y asumida: la ventana de relectura son 7 dias.
    Una correccion mas antigua que eso no se detecta. Lo dejo escrito en
    una prueba para que quede claro que es una decision, no un descuido.
    """
    largo = serie([(f"2024-02-{d:02d}", 70.0 + d) for d in range(1, 29)])
    modulo_carga.cargar(con, largo)

    corregido = largo.copy()
    corregido.loc[corregido["fecha"] == dt.date(2024, 2, 1), "precio"] = 999.0
    r = modulo_carga.cargar(con, corregido)

    assert r["corregidas"] == 0


# --- Proteccion contra un origen roto -------------------------------------

def test_se_detiene_si_el_origen_viene_truncado(con):
    """
    Si el origen devuelve menos filas de las que ya tengo, es que algo
    se rompio alla. Mejor no cargar nada que pisar datos buenos.
    """
    modulo_carga.cargar(con, BASE)

    with pytest.raises(modulo_carga.OrigenIncompleto):
        modulo_carga.cargar(con, BASE.head(2))

    assert contar(con) == 5  # intacto


def test_un_fallo_queda_registrado(con):
    modulo_carga.cargar(con, BASE)
    with pytest.raises(modulo_carga.OrigenIncompleto):
        modulo_carga.cargar(con, BASE.head(2))

    estado = con.execute(
        "SELECT estado FROM ejecuciones ORDER BY id DESC LIMIT 1"
    ).fetchall()[0][0]
    assert estado == "FALLO"


# --- Validaciones de calidad ----------------------------------------------

def test_un_precio_imposible_se_bloquea(con):
    malo = pd.concat([BASE, serie([("2024-01-08", -5.0)])], ignore_index=True)
    modulo_carga.cargar(con, malo)

    assert con.execute(
        "SELECT COUNT(*) FROM precios_brent WHERE precio < 0"
    ).fetchall()[0][0] == 0


def test_una_caida_enorme_avisa_pero_no_bloquea():
    """
    El caso de abril de 2020: el Brent cayo 47 % en un dia y fue real.
    El pipeline debe avisar, nunca descartar el dato.
    """
    desplome = serie([("2020-04-20", 26.0), ("2020-04-21", 13.7)])
    limpio, alertas = validar.validar(desplome)

    assert len(limpio) == 2, "el dato tiene que entrar igual"
    extremas = [a for a in alertas if a.tipo == "variacion_extrema"]
    assert len(extremas) == 1
    assert extremas[0].severidad == REVISAR


def test_el_fin_de_semana_no_cuenta_como_hueco():
    """Viernes a lunes son 3 dias sin datos y es completamente normal."""
    _, alertas = validar.validar(BASE)
    assert [a for a in alertas if a.tipo == "hueco_largo"] == []


def test_un_hueco_de_verdad_si_avisa():
    con_hueco = serie([("2024-01-05", 80.0), ("2024-01-25", 82.0)])
    _, alertas = validar.validar(con_hueco)

    huecos = [a for a in alertas if a.tipo == "hueco_largo"]
    assert len(huecos) == 1
    assert huecos[0].severidad == REVISAR


def test_una_fecha_futura_se_bloquea():
    futuro = dt.date.today() + dt.timedelta(days=30)
    df = pd.DataFrame({"fecha": [futuro], "precio": [80.0]})
    limpio, alertas = validar.validar(df)

    assert limpio.empty
    assert any(a.tipo == "fecha_futura" and a.severidad == BLOQUEAR for a in alertas)


# --- Que las alertas no se acumulen ---------------------------------------

def test_las_alertas_no_se_repiten_en_cada_ejecucion(con):
    """
    Defecto real que tuve que corregir: como validaba el archivo entero
    en cada corrida, reinsertaba las mismas alertas una y otra vez.
    """
    con_salto = pd.concat([BASE, serie([("2024-01-08", 120.0)])], ignore_index=True)

    modulo_carga.cargar(con, con_salto)
    primera = con.execute("SELECT COUNT(*) FROM alertas_calidad").fetchall()[0][0]

    modulo_carga.cargar(con, con_salto)
    modulo_carga.cargar(con, con_salto)
    despues = con.execute("SELECT COUNT(*) FROM alertas_calidad").fetchall()[0][0]

    assert primera > 0, "tendria que haber detectado el salto de precio"
    assert despues == primera, "las alertas se estan duplicando"
