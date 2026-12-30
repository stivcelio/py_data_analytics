# Carga diaria de precios del petróleo

## El problema

Hay un archivo CSV con el precio del petróleo Brent, un dato por cada día
que cotiza el mercado. El archivo crece: cada mañana trae la jornada anterior.

Lo fácil sería borrar la tabla y volver a cargar el archivo entero todos los
días. Funciona, pero tiene tres problemas que aparecen enseguida:

1. Si la descarga se corta a mitad, ya borré lo que tenía y me quedo sin nada.
2. Proceso 10.000 filas para enterarme de una sola nueva.
3. Si se ejecuta dos veces por error, nadie me avisa de lo que pasó.

Así que lo hice como se hace en producción: una carga que solo trae lo nuevo,
que se puede repetir sin estropear nada y que deja constancia de cada
ejecución.

## Los datos

El precio diario del Brent desde el 20 de mayo de 1987 hasta hoy. Son 10.047
días de cotización, publicados por Datahub a partir de la Administración de
Información Energética de Estados Unidos.

Lo importante es que **el archivo se sigue actualizando**. No es un dataset
congelado: cada vez que ejecuto esto hay filas nuevas de verdad.

---

## Las tres cosas que resuelve

### 1. Solo procesa lo nuevo

El pipeline guarda cuál fue la última fecha que cargó, lo que se llama marca
de agua. En la siguiente ejecución arranca desde ahí en lugar de volver al
principio.

Se nota en la práctica: la primera carga procesa 10.047 filas, la segunda
procesa 6.

```
Ejecución 1 → Nuevas: 10047 | corregidas: 0 | sin cambio: 0
Ejecución 2 → Nuevas: 0     | corregidas: 0 | sin cambio: 6
```

### 2. Se puede ejecutar mil veces sin duplicar nada

Esto se llama idempotencia y es lo primero que te preguntan sobre un pipeline.
Significa que ejecutarlo diez veces deja la base exactamente igual que
ejecutarlo una vez.

Lo resolví con dos cosas. La fecha es clave primaria, así que la base misma
impide que el mismo día entre dos veces. Y la escritura usa `ON CONFLICT`, que
decide sola si la fila es nueva, es una corrección de un precio que ya tenía, o
no cambió nada.

Importa más de lo que parece: si el proceso programado se solapa, o alguien lo
lanza a mano para comprobar algo, no pasa nada.

### 3. Deja constancia de todo

Dos tablas que no guardan precios pero que son las que permiten responder
preguntas cuando algo va mal:

**`ejecuciones`** anota cada corrida: cuándo empezó, cuánto tardó, cuántas
filas entraron, si falló y por qué. Sin esto no hay forma de saber si la carga
de anoche llegó a ejecutarse.

**`alertas_calidad`** anota lo que se vio raro, con la fecha del dato afectado.

---

## La decisión más importante: avisar no es bloquear

Las validaciones tienen dos niveles, y la diferencia entre ellos es lo que más
pensé de todo el proyecto.

**BLOQUEAR** es para lo imposible: un precio negativo, una fecha del futuro.
Ese dato no entra.

**REVISAR** es para lo raro pero posible. El dato entra y queda una alerta.

El caso que me hizo separarlos es este. El **21 de abril de 2020 el Brent cayó
un 47,47 % en un solo día**, de 17,36 a 9,12 dólares. Al día siguiente subió un
50,99 %. Fue el desplome del petróleo durante la pandemia, y es real.

Si hubiera puesto una regla del tipo "una variación mayor al 15 % es un error",
el pipeline habría borrado el dato más importante de los últimos veinte años.

Por eso avisa, pero no decide por mí. Lo mismo con los huecos: el mercado no
cotiza fines de semana, así que un salto de viernes a lunes es normal y no
debería generar ruido.

Los umbrales salen de medir la serie completa, no de inventármelos:

| Validación | Umbral | De dónde sale |
|---|---|---|
| Precio fuera de rango | menos de 5 o más de 200 USD | El histórico va de 9,10 a 143,95 |
| Hueco entre días | más de 6 días | El hueco más largo en 39 años fue de 6 días |
| Variación diaria | más de 15 % | La desviación estándar es 2,55 % y el percentil 99,9 es 13,71 % |

Con esos umbrales, el pipeline marcó 18 días en toda la historia. Los cinco más
llamativos:

| Fecha | Variación | Qué pasó |
|---|---|---|
| 2020-04-21 | −47,47 % | Desplome por la pandemia |
| 2020-04-22 | +50,99 % | Rebote del día siguiente |
| 2020-05-05 | +24,80 % | Recuperación posterior |
| 2026-10-02 | +18,02 % | |
| 2026-04-17 | −15,43 % | |

Que los tres primeros sean de abril y mayo de 2020 me parece buena señal: el
detector encuentra justo lo que debería encontrar.

---

## Dos errores que cometí

Los dejo escritos porque me parece más útil que fingir que salió a la primera.

**Validaba el archivo entero en cada ejecución.** Como las validaciones corrían
sobre las 10.047 filas y no sobre las nuevas, cada corrida volvía a detectar las
mismas 18 anomalías históricas y las insertaba otra vez. Después de tres
ejecuciones tenía 54 alertas idénticas. Lo arreglé validando solo la ventana,
con una fila extra de contexto para poder comparar con el día anterior.

**Y eso no bastaba.** Cuando escribí la prueba que comprueba que las alertas no
se repiten, falló igual. El motivo: si la anomalía cae **dentro** de los días
que releo, se vuelve a detectar cada vez. La prueba manual no lo había pillado
porque las 18 anomalías reales son antiguas y quedan fuera de la ventana.
La solución fue no insertar una alerta que ya existe para el mismo tipo y la
misma fecha.

Me quedo con que la prueba encontró algo que yo había dado por resuelto.

---

## Por qué releo días que ya cargué

Mirar solo hacia adelante tiene un agujero: el origen a veces **corrige** un
precio de días atrás. Si solo pido lo posterior a mi última fecha, esa
corrección no entra nunca y me quedo con el dato viejo para siempre.

Por eso retrocedo 7 días sobre lo ya cargado y comparo. Cuesta poco, son pocas
filas, y la columna `veces_corregido` deja registrado cuándo el origen cambió
de opinión.

Es una decisión con límite conocido: una corrección más antigua que 7 días no
la detecto. Lo dejé escrito en una prueba para que quede claro que es algo
asumido y no un descuido.

---

## Cómo ejecutarlo

```bash
pip install -r requirements.txt

python main.py                 # descarga y carga
python main.py --sin-descarga  # usa el CSV que ya está en disco
python main.py --estado        # muestra cómo está la base
```

Para dejarlo programado todos los días:

```bash
chmod +x scripts/carga_diaria.sh
crontab -e
# 15 7 * * * /ruta/completa/al/proyecto/scripts/carga_diaria.sh
```

El script usa `flock` para que no se solapen dos cargas, escribe un log por día
y borra los de más de 30 días.

Para explorar los datos:

```bash
duckdb datos/brent.duckdb
.read sql/02_consultas.sql
```

## Las pruebas

```bash
python -m pytest tests/ -q
# 13 passed
```

No prueban funciones sueltas, prueban situaciones que pasan de verdad:

| Prueba | Qué comprueba |
|---|---|
| Cargar lo mismo tres veces | Que no se dupliquen las filas |
| Solo entra lo nuevo | Que no reprocese todo el archivo |
| Detecta una corrección | Que un precio cambiado se actualice |
| Una corrección vieja no se ve | El límite conocido de la ventana |
| Origen truncado | Que se detenga en vez de pisar datos buenos |
| Caída del 47 % | Que avise pero no borre el dato |
| Fin de semana | Que no lo trate como hueco |
| Alertas repetidas | El fallo que describí arriba |

## Qué hay en cada carpeta

| Ruta | Qué contiene |
|---|---|
| `main.py` | Punto de entrada |
| `src/config.py` | Umbrales, cada uno con la medición que lo justifica |
| `src/extraer.py` | Descarga y lectura del CSV |
| `src/validar.py` | Las validaciones y la separación entre avisar y bloquear |
| `src/cargar.py` | La carga incremental, el upsert y el registro de ejecuciones |
| `sql/01_esquema.sql` | Las tres tablas, comentadas |
| `sql/02_consultas.sql` | Consultas para revisar el estado |
| `scripts/carga_diaria.sh` | Ejecución programada con cron |
| `tests/` | Las 13 pruebas |

## Herramientas

Python, SQL, DuckDB, pandas, pytest, Bash y Git.

Elegí DuckDB porque no necesita servidor: el almacén es un solo archivo, así que
cualquiera puede clonar esto y tenerlo funcionando sin instalar una base de
datos. Para el volumen de este proyecto va de sobra.

---

En [PREGUNTAS_Y_RESPUESTAS.md](PREGUNTAS_Y_RESPUESTAS.md) están las dudas que me
fueron saliendo mientras lo construía.
