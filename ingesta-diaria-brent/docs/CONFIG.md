# Configuración

Todo está en `src/config.py`. No hay variables de entorno ni secretos: el origen es un CSV público.

## Origen y rutas

| Clave | Default | Notas |
|---|---|---|
| `URL_ORIGEN` | CSV de Datahub en GitHub | Cambiarla si el origen se mueve |
| `CSV_CRUDO` | `datos/brent-daily.csv` | No se versiona |
| `BASE_DATOS` | `datos/brent.duckdb` | Se crea sola |

## Carga

| Clave | Default | Notas |
|---|---|---|
| `DIAS_DE_RELECTURA` | `7` | Días ya cargados que se vuelven a comparar. Subirlo si el origen corrige datos antiguos |
| `TOLERANCIA_FILAS_PERDIDAS` | `0` | Cuántas filas puede perder el origen antes de detener la carga |

## Umbrales de calidad

Cada uno sale de medir los 10.047 días de la serie, no de una estimación.

| Clave | Default | Severidad | Base empírica |
|---|---|---|---|
| `PRECIO_MINIMO` | `5.0` | BLOQUEAR | Mínimo histórico: 9,10 USD (10-12-1998) |
| `PRECIO_MAXIMO` | `200.0` | BLOQUEAR | Máximo histórico: 143,95 USD (03-07-2008) |
| `HUECO_MAXIMO_DIAS` | `6` | REVISAR | Hueco más largo en 39 años: 6 días |
| `VARIACION_PARA_REVISAR_PCT` | `15.0` | REVISAR | σ = 2,55 %; percentil 99,9 = 13,71 % |

## Cómo ajustar un umbral

Antes de cambiar un número, medir sobre los datos:

```python
import pandas as pd
df = pd.read_csv("datos/brent-daily.csv", parse_dates=["Date"]).sort_values("Date")

df.Price.describe()                                  # rango de precios
df.Date.diff().dt.days.value_counts().sort_index()   # huecos
(df.Price.pct_change() * 100).describe()             # variación diaria
```

Si se cambia un umbral, actualizar también el comentario que lo acompaña en `config.py`: el valor sin su justificación deja de poder discutirse.

## Lo que no se configura

**Las severidades.** Qué validación bloquea y cuál solo avisa está en `validar.py`, no en la configuración. Es una decisión de diseño, no un parámetro: mover `variacion_extrema` a `BLOQUEAR` descartaría datos reales como los de abril de 2020.
