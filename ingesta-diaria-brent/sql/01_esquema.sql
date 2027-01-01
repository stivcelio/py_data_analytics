-- =====================================================================
-- Esquema del almacen
-- =====================================================================
--
-- Tres tablas, cada una con un trabajo distinto:
--
--   precios_brent     el dato en si
--   ejecuciones       que paso en cada corrida del pipeline
--   alertas_calidad   que se vio raro, y en que ejecucion
--
-- La segunda y la tercera no guardan datos de negocio, pero son las que
-- permiten responder "¿por que el numero de ayer no cuadra?" sin tener
-- que adivinar.
-- =====================================================================


-- ---------------------------------------------------------------------
-- Los precios
--
-- fecha es clave primaria. Esa sola linea es lo que hace que la carga
-- sea idempotente: el mismo dia no puede entrar dos veces, por mas
-- veces que se ejecute el pipeline.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS precios_brent (
    fecha           DATE      PRIMARY KEY,
    precio          DOUBLE    NOT NULL,

    -- Cuando entro la fila por primera vez.
    cargado_en      TIMESTAMP NOT NULL,

    -- Cuando se corrigio por ultima vez. Igual a cargado_en si nunca
    -- cambio. Sirve para auditar: si el origen corrige un precio viejo,
    -- aqui queda registrado cuando me entere.
    actualizado_en  TIMESTAMP NOT NULL,

    -- Cuantas veces el origen cambio este precio despues de cargarlo.
    -- Normalmente 0.
    veces_corregido INTEGER   NOT NULL DEFAULT 0
);


-- ---------------------------------------------------------------------
-- El registro de ejecuciones
--
-- Una fila por cada vez que corre el pipeline, salga bien o mal.
-- Sin esto no hay forma de saber si la carga de anoche se ejecuto.
-- ---------------------------------------------------------------------
CREATE SEQUENCE IF NOT EXISTS seq_ejecucion START 1;

CREATE TABLE IF NOT EXISTS ejecuciones (
    id                  INTEGER   PRIMARY KEY DEFAULT nextval('seq_ejecucion'),
    inicio              TIMESTAMP NOT NULL,
    fin                 TIMESTAMP,

    -- EXITO | FALLO | EXITO_CON_ALERTAS
    estado              VARCHAR   NOT NULL,

    filas_en_origen     INTEGER,
    filas_evaluadas     INTEGER,   -- las que entraron en la ventana de relectura
    filas_nuevas        INTEGER,
    filas_corregidas    INTEGER,
    filas_sin_cambio    INTEGER,

    marca_agua_antes    DATE,      -- ultima fecha que habia antes de cargar
    marca_agua_despues  DATE,      -- ultima fecha que hay despues

    duracion_segundos   DOUBLE,
    mensaje             VARCHAR
);


-- ---------------------------------------------------------------------
-- Las alertas de calidad
--
-- Separadas de las ejecuciones porque una ejecucion puede levantar
-- varias alertas, y porque conviene poder consultarlas por fecha del
-- dato y no solo por fecha de carga.
--
-- severidad:
--   REVISAR   el dato entra, pero alguien deberia mirarlo
--   BLOQUEAR  el dato no entra
-- ---------------------------------------------------------------------
CREATE SEQUENCE IF NOT EXISTS seq_alerta START 1;

CREATE TABLE IF NOT EXISTS alertas_calidad (
    id            INTEGER   PRIMARY KEY DEFAULT nextval('seq_alerta'),
    ejecucion_id  INTEGER   NOT NULL,
    tipo          VARCHAR   NOT NULL,
    severidad     VARCHAR   NOT NULL,
    fecha_dato    DATE,
    detalle       VARCHAR   NOT NULL,
    creado_en     TIMESTAMP NOT NULL
);

-- Proyecto: ingesta diaria del Brent. Ver README.md
