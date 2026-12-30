# Modelo de datos

```mermaid
erDiagram
  ejecuciones ||--o{ alertas_calidad : "genera"
  precios_brent {
    date fecha PK
    double precio
    timestamp cargado_en
    timestamp actualizado_en
    integer veces_corregido
  }
  ejecuciones {
    integer id PK
    timestamp inicio
    timestamp fin
    varchar estado
    integer filas_nuevas
    integer filas_corregidas
    date marca_agua_antes
    date marca_agua_despues
  }
  alertas_calidad {
    integer id PK
    integer ejecucion_id FK
    varchar tipo
    varchar severidad
    date fecha_dato
    varchar detalle
  }
```

## `precios_brent`

El dato de negocio. Una fila por día de cotización.

| Columna | Tipo | Descripción |
|---|---|---|
| fecha | date PK | Día de cotización. Ser clave primaria es lo que hace idempotente la carga |
| precio | double NOT NULL | Precio de cierre en USD por barril |
| cargado_en | timestamp | Cuándo entró la fila por primera vez |
| actualizado_en | timestamp | Última corrección. Igual a `cargado_en` si nunca cambió |
| veces_corregido | integer | Cuántas veces el origen cambió este precio. Normalmente 0 |

## `ejecuciones`

Una fila por corrida del pipeline, salga bien o mal. Sin esta tabla no hay forma de saber si la carga de anoche llegó a ejecutarse.

| Columna | Tipo | Descripción |
|---|---|---|
| id | integer PK | Secuencia `seq_ejecucion` |
| inicio | timestamp | |
| fin | timestamp | Nulo si el proceso murió sin cerrar |
| estado | varchar | `EN_CURSO` / `EXITO` / `EXITO_CON_ALERTAS` / `FALLO` |
| filas_en_origen | integer | Filas que traía el CSV |
| filas_evaluadas | integer | Filas dentro de la ventana de relectura |
| filas_nuevas | integer | Fechas que no existían |
| filas_corregidas | integer | Fechas con precio distinto al guardado |
| filas_sin_cambio | integer | Fechas idénticas |
| marca_agua_antes | date | `MAX(fecha)` antes de cargar |
| marca_agua_despues | date | `MAX(fecha)` después |
| duracion_segundos | double | |
| mensaje | varchar | Resumen, o el error si falló |

## `alertas_calidad`

Una fila por anomalía detectada. Separada de `ejecuciones` porque una corrida puede levantar varias y porque conviene consultarlas por fecha del dato, no solo por fecha de carga.

| Columna | Tipo | Descripción |
|---|---|---|
| id | integer PK | Secuencia `seq_alerta` |
| ejecucion_id | integer FK | → `ejecuciones.id` |
| tipo | varchar | `precio_fuera_de_rango` / `fecha_futura` / `hueco_largo` / `variacion_extrema` |
| severidad | varchar | `BLOQUEAR` (el dato no entra) / `REVISAR` (entra con aviso) |
| fecha_dato | date | Día afectado, no día de carga |
| detalle | varchar | Qué se vio y con qué valores |
| creado_en | timestamp | |

**Identidad de una alerta:** el par `(tipo, fecha_dato)`. Una alerta describe un dato concreto, así que no se reinserta si ya existe.

## Origen

| Campo CSV | Campo tabla | Transformación |
|---|---|---|
| `Date` | `fecha` | A tipo fecha; se descartan las no interpretables |
| `Price` | `precio` | A número; se descartan las no interpretables |

Fechas repetidas en el origen: se conserva la última aparición, que es la corrección más reciente.
