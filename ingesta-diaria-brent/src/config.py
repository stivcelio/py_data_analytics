"""
Configuracion del pipeline.

Los umbrales de calidad NO son inventados: salen de medir los 10.047 dias
de la serie historica. Dejo la medicion al lado de cada numero para que se
pueda discutir si el umbral es el correcto.
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

# --- Origen de los datos ---------------------------------------------------

URL_ORIGEN = (
    "https://raw.githubusercontent.com/datasets/oil-prices/main/data/brent-daily.csv"
)

# --- Rutas -----------------------------------------------------------------

DIR_DATOS = RAIZ / "datos"
CSV_CRUDO = DIR_DATOS / "brent-daily.csv"
BASE_DATOS = DIR_DATOS / "brent.duckdb"

# --- Ventana de relectura --------------------------------------------------
#
# No basta con pedir las filas posteriores a la ultima fecha cargada. El
# origen a veces corrige un precio de dias atras, y si solo miro hacia
# adelante esa correccion no entra nunca.
#
# Por eso releo tambien los ultimos dias ya cargados y comparo. Cuesta poco
# (son pocas filas) y evita quedarme con un dato viejo para siempre.

DIAS_DE_RELECTURA = 7

# --- Umbrales de calidad ---------------------------------------------------

# Medido: minimo historico 9,10 USD (dic. 1998), maximo 143,95 USD (jul. 2008).
# Dejo margen amplio a ambos lados. Fuera de aqui es mas probable que sea un
# error del origen que un precio real.
PRECIO_MINIMO = 5.0
PRECIO_MAXIMO = 200.0

# Medido: el mercado solo cotiza de lunes a viernes, y el hueco mas largo en
# 39 anios fue de 6 dias (feriados encadenados). Mas de 6 dias sin datos no
# ha pasado nunca, asi que probablemente signifique que falta informacion.
HUECO_MAXIMO_DIAS = 6

# Medido: la desviacion estandar diaria es 2,55 %, y el percentil 99,9 esta
# en 13,71 %. Por encima de 15 % hay muy pocos dias.
#
# IMPORTANTE: esto avisa, no rechaza. La mayor variacion de la serie fue
# -47,47 % el 21 de abril de 2020, y fue absolutamente real: el desplome del
# petroleo durante la pandemia. Un pipeline que rechazara ese dato por
# "imposible" habria borrado el dia mas importante de la serie.
VARIACION_PARA_REVISAR_PCT = 15.0

# Si de una ejecucion a otra el origen devuelve menos filas de las que ya
# tengo, algo se rompio en el origen. Eso si detiene la carga.
TOLERANCIA_FILAS_PERDIDAS = 0
