# Arquitectura — ingesta-diaria-brent

## Visión

Pipeline de una sola etapa que mantiene sincronizada una tabla de precios con un CSV que crece a diario. El diseño gira sobre dos ideas: procesar solo lo nuevo, y poder repetirse sin consecuencias.

```mermaid
flowchart LR
  subgraph origen [Origen]
    CSV[brent-daily.csv]
  end
  subgraph extraer [extraer.py]
    Desc[descargar<br/>temporal + rename]
    Leer[leer<br/>tipos y duplicados]
  end
  subgraph cargar [cargar.py]
    Marca[marca_de_agua]
    Vent[ventana_a_procesar]
    Comp[comparar_con_lo_guardado]
    Esc[upsert]
  end
  subgraph validar [validar.py]
    Blo[BLOQUEAR]
    Rev[REVISAR]
  end
  subgraph db [DuckDB]
    P[(precios_brent)]
    E[(ejecuciones)]
    A[(alertas_calidad)]
  end
  CSV --> Desc --> Leer --> Marca --> Vent
  Vent --> Blo
  Vent --> Rev
  Blo --> Comp
  Rev --> A
  Comp --> Esc --> P
  Esc --> E
```

## Componentes

| Módulo | Rol |
|---|---|
| `config` | Umbrales y rutas. Cada umbral lleva al lado la medición que lo justifica |
| `extraer.descargar` | Baja el CSV a un temporal y renombra, para no dejar un archivo a medias |
| `extraer.leer` | Convierte tipos, descarta filas ilegibles y falla si cambió el formato |
| `validar.validar` | Aplica las cuatro validaciones y separa bloqueantes de avisos |
| `cargar.marca_de_agua` | `MAX(fecha)` de lo ya cargado |
| `cargar.ventana_a_procesar` | Recorta el origen a lo nuevo más los días de relectura |
| `cargar._comparar_con_lo_guardado` | Separa en nuevas, corregidas y sin cambio |
| `cargar._escribir` | Upsert con `ON CONFLICT DO UPDATE` |
| `cargar._guardar_alertas` | Inserta alertas evitando repetir las ya registradas |
| `main` | Orquesta y devuelve código 0 o 1 para cron |

## Reglas de negocio

1. La fecha es clave primaria: un día no puede entrar dos veces.
2. La ventana es la marca de agua menos 7 días, para capturar correcciones del origen.
3. Una validación bloquea solo si el dato es imposible; si es raro pero posible, avisa.
4. Si el origen trae menos filas de las ya guardadas, no se carga nada.
5. Una alerta se identifica por `(tipo, fecha_dato)`: no se reinserta si ya existe.
6. Toda ejecución deja fila en `ejecuciones`, incluidas las que fallan.

## Flujo de una ejecución

```mermaid
sequenceDiagram
  participant Cron
  participant Main as main.py
  participant Ext as extraer
  participant Car as cargar
  participant DB as DuckDB

  Cron->>Main: carga_diaria.sh
  Main->>Ext: descargar() + leer()
  Ext-->>Main: DataFrame
  Main->>Car: cargar(df)
  Car->>DB: INSERT ejecuciones (EN_CURSO)
  Car->>DB: SELECT MAX(fecha)
  Car->>Car: ventana + validar
  Car->>DB: BEGIN / upsert / COMMIT
  Car->>DB: UPDATE ejecuciones (EXITO)
  Car-->>Main: resumen
  Main-->>Cron: código 0
```

Si algo falla entre el `BEGIN` y el `COMMIT`, se hace `ROLLBACK` y la ejecución queda registrada como `FALLO` con el mensaje de error.

## Decisiones técnicas

| Decisión | Alternativa descartada | Motivo |
|---|---|---|
| DuckDB | PostgreSQL | No necesita servidor: el repositorio se clona y funciona |
| Upsert con clave primaria | Borrar y recargar | Evita la ventana en que la tabla queda vacía |
| Ventana de 7 días | Solo filas nuevas | Captura correcciones del origen |
| Avisar en vez de bloquear | Rechazar toda anomalía | Abril de 2020 era real |
| Transacción en la escritura | Escritura directa | Un fallo a media carga no deja datos parciales |

## Dependencias

`duckdb`, `pandas`, `pytest`. Sin servicios externos más allá del CSV de origen.
