# Runbook — operación diaria

## Prerrequisitos

- Python 3.10+
- Acceso de salida a `raw.githubusercontent.com`
- ~50 MB de disco (la base pesa unos 2 MB; el resto son logs)

## Instalación

```bash
git clone https://github.com/stivcelio/py_data_analytics.git
cd py_data_analytics/ingesta-diaria-brent
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

La base se crea sola en la primera ejecución. No hay que inicializar nada.

## Primera carga

```bash
python main.py
```

Esperado: unas 10.000 filas nuevas y 18 alertas de revisión.

```
Nuevas: 10047 | corregidas: 0 | sin cambio: 0 | marca de agua: None -> 2026-12-22
18 alertas registradas
```

## Carga diaria

```bash
python main.py
```

Esperado: 0 o pocas filas nuevas, y ninguna alerta nueva.

```
Nuevas: 0 | corregidas: 0 | sin cambio: 6 | marca de agua: 2026-12-22 -> 2026-12-22
```

## Programar con cron

```bash
chmod +x scripts/carga_diaria.sh
crontab -e
# 15 7 * * * /ruta/completa/al/proyecto/scripts/carga_diaria.sh
```

El minuto 15 es deliberado: a las 7:00 en punto se ejecuta medio mundo.

El script bloquea con `flock` para que dos cargas no se solapen, escribe un log por día en `logs/` y borra los de más de 30 días.

## Revisión diaria

```bash
python main.py --estado
```

Muestra filas guardadas, rango de fechas, últimas cinco ejecuciones y alertas pendientes.

Con SQL:

```bash
duckdb datos/brent.duckdb
.read sql/02_consultas.sql
```

La consulta 2 responde si la carga de hoy se ejecutó. Devuelve `NO se ejecuto hoy` cuando falta, que es justo la alerta que interesa.

## Problemas frecuentes

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| `No pude descargar el archivo` | Sin red, o el origen caído | Reintentar. Si persiste, comprobar la URL en `config.py` |
| `El origen cambio de formato` | Cambiaron los nombres de columna | Revisar el CSV y actualizar `COLUMNAS_ESPERADAS` en `extraer.py` |
| `Parece un archivo incompleto, no cargo nada` | El origen devolvió menos filas de las guardadas | Comportamiento correcto. Verificar el origen antes de forzar nada |
| `Ya hay una carga en curso` | La anterior sigue corriendo | Normal si el origen va lento. Si se repite, revisar el log del día |
| Muchas alertas `variacion_extrema` seguidas | Movimiento real del mercado, o datos corruptos | Contrastar con una noticia de esa fecha antes de tocar nada |
| La base creció mucho | No debería pasar | Comprobar duplicados: `SELECT COUNT(*), COUNT(DISTINCT fecha) FROM precios_brent` |

## Verificar que la carga es correcta

```sql
-- Debe devolver los dos números iguales
SELECT COUNT(*) AS filas, COUNT(DISTINCT fecha) AS fechas FROM precios_brent;

-- Ninguna ejecución en FALLO en los últimos 7 días
SELECT COUNT(*) FROM ejecuciones
WHERE estado = 'FALLO' AND inicio > CURRENT_DATE - 7;
```

## Recuperación

La base se reconstruye entera desde el origen. No hay estado que preservar:

```bash
rm -rf datos/
python main.py
```

Se pierde el histórico de `ejecuciones` y `alertas_calidad`, que son auditoría, no datos de negocio. Si importa conservarlo, copiar `datos/brent.duckdb` antes de borrar.

## Tests

```bash
pytest -q
# 13 passed
```

Conviene ejecutarlos tras cualquier cambio en `src/`.
