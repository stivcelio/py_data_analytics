-- =====================================================================
-- Consultas para revisar el estado del pipeline y de los datos
--
--   duckdb datos/brent.duckdb
--   .read sql/02_consultas.sql
-- =====================================================================


-- ---------------------------------------------------------------------
-- 1. ¿Esta sano el pipeline?
--
-- Lo primero que miraria por la manana.
-- ---------------------------------------------------------------------
SELECT
    id,
    inicio,
    estado,
    filas_nuevas,
    filas_corregidas,
    filas_sin_cambio,
    ROUND(duracion_segundos, 2) AS segundos,
    mensaje
FROM ejecuciones
ORDER BY id DESC
LIMIT 10;


-- ---------------------------------------------------------------------
-- 2. ¿Se ejecuto hoy?
--
-- Devuelve vacio si la carga de hoy no corrio, que es justo la alerta
-- que uno quiere.
-- ---------------------------------------------------------------------
SELECT
    CASE
        WHEN COUNT(*) = 0 THEN 'NO se ejecuto hoy'
        WHEN SUM(CASE WHEN estado = 'FALLO' THEN 1 ELSE 0 END) > 0 THEN 'Se ejecuto y FALLO'
        ELSE 'Se ejecuto correctamente'
    END AS estado_de_hoy,
    COUNT(*) AS ejecuciones_hoy
FROM ejecuciones
WHERE CAST(inicio AS DATE) = CURRENT_DATE;


-- ---------------------------------------------------------------------
-- 3. Alertas pendientes de revisar
-- ---------------------------------------------------------------------
SELECT
    fecha_dato,
    tipo,
    detalle
FROM alertas_calidad
WHERE severidad = 'REVISAR'
ORDER BY fecha_dato DESC
LIMIT 20;


-- ---------------------------------------------------------------------
-- 4. Precios que el origen corrigio despues de cargarlos
--
-- Si esta consulta devuelve muchas filas, el origen no es tan estable
-- como parece y convendria ampliar la ventana de relectura.
-- ---------------------------------------------------------------------
SELECT
    fecha,
    precio,
    veces_corregido,
    cargado_en,
    actualizado_en
FROM precios_brent
WHERE veces_corregido > 0
ORDER BY actualizado_en DESC;


-- ---------------------------------------------------------------------
-- 5. Los movimientos mas bruscos de la historia
--
-- Usa una funcion de ventana para comparar cada dia con el anterior.
-- ---------------------------------------------------------------------
WITH con_anterior AS (
    SELECT
        fecha,
        precio,
        LAG(precio) OVER (ORDER BY fecha) AS precio_anterior
    FROM precios_brent
)
SELECT
    fecha,
    precio_anterior,
    precio,
    ROUND(100.0 * (precio - precio_anterior) / precio_anterior, 2) AS variacion_pct
FROM con_anterior
WHERE precio_anterior IS NOT NULL
ORDER BY ABS(precio - precio_anterior) / precio_anterior DESC
LIMIT 10;


-- ---------------------------------------------------------------------
-- 6. Precio medio por anio
-- ---------------------------------------------------------------------
SELECT
    YEAR(fecha)              AS anio,
    COUNT(*)                 AS dias_cotizados,
    ROUND(MIN(precio), 2)    AS minimo,
    ROUND(AVG(precio), 2)    AS promedio,
    ROUND(MAX(precio), 2)    AS maximo
FROM precios_brent
GROUP BY anio
ORDER BY anio DESC
LIMIT 15;


-- ---------------------------------------------------------------------
-- 7. ¿Falta algun dia laborable reciente?
--
-- Genera el calendario de lunes a viernes de los ultimos 90 dias y
-- busca cuales no estan en la tabla. Los feriados saldran aqui tambien:
-- hay que leerlo con criterio, no como una lista de errores.
-- ---------------------------------------------------------------------
WITH calendario AS (
    SELECT UNNEST(generate_series(
        CURRENT_DATE - INTERVAL 90 DAY,
        CURRENT_DATE,
        INTERVAL 1 DAY
    ))::DATE AS fecha
)
SELECT c.fecha, DAYNAME(c.fecha) AS dia
FROM calendario c
LEFT JOIN precios_brent p USING (fecha)
WHERE p.fecha IS NULL
  AND DAYOFWEEK(c.fecha) BETWEEN 1 AND 5   -- lunes a viernes
ORDER BY c.fecha DESC;

-- Proyecto: ingesta diaria del Brent. Ver README.md
