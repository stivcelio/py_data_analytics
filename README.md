# py_data_analytics

Proyectos de **ingeniería de datos** sobre datos públicos reales. No son ejercicios sueltos: es un pipeline que crece proyecto a proyecto.

> Pregunta que recorre todo: ¿qué países quedan más expuestos cuando sube el precio del petróleo, y cómo detecto ese movimiento el mismo día?

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)

## Recorrido

```mermaid
flowchart LR
  subgraph p1 [1 · Ingesta]
    A[CSV diario]
    B[carga incremental]
    C[(DuckDB)]
  end
  subgraph p2 [2 · Lakehouse]
    D[bronze]
    E[silver]
    F[gold]
  end
  subgraph p3 [3 · CI/CD]
    G[Airflow]
    H[dbt]
    I[GitHub Actions]
  end
  subgraph p4 [4 · Vigilancia]
    J[agente]
    K[diagnóstico]
  end
  A --> B --> C --> D --> E --> F
  F --> G --> H --> I
  I --> J --> K
  K -.avisa y corrige.-> B
```

## Proyectos

| Proyecto | Problema | Herramientas | Estado |
|---|---|---|---|
| [ingesta-diaria-brent](ingesta-diaria-brent) | Un CSV que crece a diario: cargarlo sin duplicar, procesando solo lo nuevo | Python, SQL, DuckDB, pytest, Bash | ✅ |
| Lakehouse | Cruzar precios con consumo de energía y PIB por país | PySpark, Delta Lake, Parquet, Polars | 🔜 |
| Pipeline con CI/CD | Que nadie pueda romper el pipeline sin que las pruebas lo detecten | Airflow, dbt, GitHub Actions, Docker | 🔜 |
| Agente de vigilancia | Diagnosticar un fallo y proponer la corrección | Claude, MCP, Grafana | 🔜 |

## Datos

| Fuente | Contenido | Volumen |
|---|---|---|
| [Precios Brent](https://github.com/datasets/oil-prices) | Precio diario del petróleo desde 1987 | 10.047 días |
| [Our World in Data](https://github.com/owid/energy-data) | Energía, PIB y población por país | 23.377 filas, 130 columnas |

Ambas se actualizan y son públicas. Los datos no se versionan: cada proyecto trae su script de descarga.

## Estructura de cada proyecto

```
README.md            # qué hace, diagrama, comandos
docs/
  ARCHITECTURE.md    # componentes y reglas de negocio
  DATA_MODEL.md      # tablas y relaciones
  RUNBOOK.md         # operación y problemas frecuentes
  CONFIG.md          # parámetros y cómo ajustarlos
  DECISIONES.md      # qué se descartó y por qué
src/                 # código
sql/                 # esquema y consultas
tests/               # pruebas
```
