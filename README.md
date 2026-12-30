# py_data_analytics

Proyectos de ingeniería de datos sobre datos públicos reales.

No son cuatro ejercicios sueltos: es **un solo pipeline que va creciendo**.
Empieza con un CSV que se carga cada día, y termina con un agente que lo vigila
y avisa cuando algo se rompe.

La pregunta que recorre todo es esta:

> ¿Qué países quedan más expuestos cuando sube el precio del petróleo, y cómo
> detecto ese movimiento el mismo día en que ocurre?

---

## Los proyectos

### 1. [Carga diaria de precios del petróleo](ingesta-diaria-brent) ✅

Un CSV que crece cada día. El reto no es leerlo, es cargarlo de forma que se
pueda ejecutar dos veces sin duplicar nada, que solo procese lo nuevo, y que
deje constancia de qué pasó en cada corrida.

Lo que más me hizo pensar fue decidir cuándo una anomalía bloquea un dato y
cuándo solo avisa. El Brent cayó un 47 % en un día en abril de 2020 y fue real:
un pipeline demasiado estricto habría borrado el dato más importante de la
serie.

*Python · SQL · DuckDB · pytest · Bash*

### 2. El lakehouse 🔜

Cruzar los precios diarios con el consumo de energía y el PIB de cada país, en
tres capas: datos crudos, datos limpios y tablas listas para responder.

*PySpark · Delta Lake · Parquet · Polars · MinIO*

### 3. Pipeline con CI/CD 🔜

Orquestar, probar y desplegar. Que nadie pueda romper el pipeline sin que las
pruebas lo detecten antes de que el dato llegue a producción.

*Airflow · dbt · pytest · GitHub Actions · Docker*

### 4. El agente que lo vigila 🔜

Un agente que revisa cada ejecución, investiga la causa cuando algo falla y
escribe un diagnóstico en lenguaje normal con la corrección propuesta.

*Claude · MCP · Grafana*

---

## Los datos

| Fuente | Qué es | Tamaño |
|---|---|---|
| Precios del Brent | Precio diario del petróleo desde 1987 | 10.047 días |
| Our World in Data | Energía, PIB y población por país | 23.377 filas, 130 columnas |

Ambas son públicas y se siguen actualizando. Los datos no se versionan en el
repositorio: cada proyecto trae el script que los descarga.

## Cómo está organizado cada proyecto

| Archivo | Qué contiene |
|---|---|
| `README.md` | El problema, cómo lo resolví y qué decidí por el camino |
| `PREGUNTAS_Y_RESPUESTAS.md` | Las dudas que me fueron saliendo mientras lo construía |
| `src/` | El código, comentado donde la decisión no es obvia |
| `sql/` | El esquema y las consultas |
| `tests/` | Pruebas de situaciones reales, no de funciones sueltas |
