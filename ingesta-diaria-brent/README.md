# ingesta-diaria-brent

Carga **incremental e idempotente** del precio diario del petróleo Brent: marca de agua, ventana de relectura y validaciones de calidad.

> Las validaciones **avisan, no bloquean**. El Brent cayó 47,47 % el 21-04-2020 y fue real: un umbral estricto habría borrado el dato más importante de la serie.

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![Tests](https://img.shields.io/badge/tests-13%20passing-brightgreen.svg)](tests/)
[![DuckDB](https://img.shields.io/badge/DuckDB-sin%20servidor-yellow.svg)](https://duckdb.org/)

## Arquitectura

```mermaid
flowchart TB
  subgraph origen [Origen]
    A[CSV Brent<br/>10.047 días desde 1987]
  end
  subgraph extraccion [Extracción]
    B[descargar<br/>escritura atómica]
    C[leer<br/>valida estructura]
  end
  subgraph carga [Carga incremental]
    D[marca de agua<br/>MAX fecha]
    E[ventana<br/>marca - 7 días]
    F[validar<br/>BLOQUEAR / REVISAR]
    G[upsert<br/>ON CONFLICT]
  end
  subgraph almacen [DuckDB]
    H[(precios_brent)]
    I[(ejecuciones)]
    J[(alertas_calidad)]
  end
  A --> B --> C --> D --> E --> F --> G --> H
  G --> I
  F --> J
```

Documentación: [ARCHITECTURE](docs/ARCHITECTURE.md) · [DATA_MODEL](docs/DATA_MODEL.md) · [RUNBOOK](docs/RUNBOOK.md) · [CONFIG](docs/CONFIG.md) · [DECISIONES](docs/DECISIONES.md)

## Requisitos

- Python 3.10+
- Sin servidor de base de datos: DuckDB es un archivo

Dependencias: `duckdb`, `pandas`, `pytest`.

## Instalación

```bash
git clone https://github.com/stivcelio/py_data_analytics.git
cd py_data_analytics/ingesta-diaria-brent
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Uso

```bash
python main.py                 # descarga y carga
python main.py --sin-descarga  # usa el CSV que ya está en disco
python main.py --estado        # estado de la base y alertas pendientes
```

Ejecución programada con cron:

```bash
chmod +x scripts/carga_diaria.sh
crontab -e
# 15 7 * * * /ruta/completa/scripts/carga_diaria.sh
```

El script usa `flock` para evitar solapamientos y rota los logs a 30 días.

## Las tres garantías

1. **Incremental.** La marca de agua es `MAX(fecha)`. Primera carga: 10.047 filas. Segunda: 6.
2. **Idempotente.** `fecha` es clave primaria y la escritura usa `ON CONFLICT DO UPDATE`. Ejecutarlo mil veces deja la base igual que una.
3. **Auditable.** Cada corrida deja fila en `ejecuciones`; cada anomalía, fila en `alertas_calidad`.

## Validaciones

| Validación | Umbral | Severidad | Base empírica |
|---|---|---|---|
| Precio fuera de rango | < 5 o > 200 USD | BLOQUEAR | Histórico: 9,10 a 143,95 |
| Fecha futura | > hoy | BLOQUEAR | — |
| Hueco entre días | > 6 días | REVISAR | Hueco máximo en 39 años: 6 días |
| Variación diaria | > 15 % | REVISAR | σ = 2,55 %, percentil 99,9 = 13,71 % |

Resultado sobre la serie completa: **18 días marcados**. Los tres mayores son 21-04-2020 (−47,47 %), 22-04-2020 (+50,99 %) y 05-05-2020 (+24,80 %), el desplome y rebote de la pandemia.

## Ventana de relectura

El origen corrige precios pasados. Mirar solo hacia adelante deja esa corrección fuera para siempre, así que se releen 7 días y `veces_corregido` registra cada cambio.

Límite asumido: una corrección anterior a 7 días no se detecta. Está cubierto por una prueba.

## Tests

```bash
pytest -q
# 13 passed
```

| Prueba | Comprueba |
|---|---|
| Cargar lo mismo tres veces | No duplica filas |
| Solo entra lo nuevo | No reprocesa el archivo completo |
| Detecta una corrección | Actualiza el precio y cuenta la corrección |
| Corrección vieja no se ve | El límite conocido de la ventana |
| Origen truncado | Se detiene en vez de pisar datos buenos |
| Caída del 47 % | Avisa sin descartar el dato |
| Fin de semana | No lo trata como hueco |
| Alertas repetidas | No se reinsertan en cada corrida |

## Estructura

```
main.py              # punto de entrada
src/config.py        # umbrales, cada uno con su medición
src/extraer.py       # descarga y lectura
src/validar.py       # validaciones y severidades
src/cargar.py        # marca de agua, upsert y registro
sql/                 # esquema y consultas de operación
scripts/             # ejecución con cron
tests/               # 13 pruebas
docs/                # arquitectura, modelo, runbook, config
```

## Datos

Precio diario del Brent publicado por [Datahub](https://github.com/datasets/oil-prices), a partir de la Administración de Información Energética de Estados Unidos. 10.047 días desde el 20-05-1987. Se actualiza a diario y no se versiona en el repositorio.
