# Preguntas que me fui haciendo

---

## ¿Por qué no borrar la tabla y cargar todo de nuevo cada día?

Fue lo primero que pensé, porque es lo más simple de escribir. Con 10.000 filas
tarda menos de un segundo.

Lo descarté por tres razones. La primera es que hay un momento, entre el borrado
y la escritura, en el que la tabla está vacía. Si la descarga falla justo ahí,
me quedo sin datos. La segunda es que no escala: funciona con 10.000 filas, no
con 10 millones. Y la tercera es que no deja saber qué cambió, solo que ahora
hay N filas.

La carga incremental cuesta más de escribir pero responde "ayer entraron 2
filas nuevas y se corrigió una", que es lo que de verdad quieres saber.

---

## ¿Qué es exactamente la idempotencia y por qué todos la mencionan?

Que ejecutar algo varias veces dé el mismo resultado que ejecutarlo una.

Suena abstracto hasta que piensas en cuándo pasa. El proceso programado se
ejecuta, tarda más de lo normal, y el del día siguiente arranca mientras el
anterior sigue corriendo. O alguien lo lanza a mano para comprobar algo. O falló
a mitad y hay que relanzarlo.

Si el pipeline no es idempotente, en cualquiera de esos casos acabas con filas
duplicadas, y lo peor es que no te enteras hasta que un total no cuadra semanas
después.

Lo resolví con la clave primaria sobre la fecha, que hace imposible duplicar, y
con `ON CONFLICT DO UPDATE` para decidir qué hacer cuando la fila ya existe.

---

## ¿Por qué releer días que ya cargué? ¿No es desperdiciar trabajo?

Esto no lo tenía claro al principio. Mi primera versión solo pedía las filas
posteriores a la última fecha cargada.

El problema es que el origen puede **corregir** un precio de días atrás. Si solo
miro hacia adelante, esa corrección no entra nunca y me quedo con el dato
equivocado para siempre, sin ninguna señal de que algo está mal.

Releo 7 días. Son pocas filas, cuesta casi nada, y me cubre el caso. La columna
`veces_corregido` guarda cuántas veces el origen cambió cada precio.

El límite es evidente: una corrección más vieja que 7 días no la veo. Lo dejé en
una prueba para que quede claro que es una decisión consciente y no algo que se
me pasó.

---

## ¿Cómo decidí los umbrales de calidad?

Midiendo, no estimando. Antes de escribir una sola validación calculé sobre los
10.047 días: el precio mínimo y máximo históricos, los días de la semana que
cotiza el mercado, el hueco más largo entre dos días consecutivos y la
distribución de las variaciones diarias.

De ahí salieron los números. El precio histórico va de 9,10 a 143,95, así que
puse el rango permitido en 5 a 200, con margen a los dos lados. El hueco más
largo en 39 años fue de 6 días, así que más de eso es sospechoso. La desviación
estándar diaria es 2,55 % y el percentil 99,9 es 13,71 %, así que avisar a
partir de 15 % deja pasar lo normal.

Cada umbral está en `config.py` con la medición al lado. Si alguien quiere
discutir uno, tiene el dato para hacerlo.

---

## ¿Por qué unas validaciones bloquean y otras solo avisan?

Esta fue la decisión que más pensé del proyecto.

Mi primer impulso fue tratar toda anomalía como error. Suena riguroso. Pero
entonces miré las variaciones más grandes de la serie y encontré que el 21 de
abril de 2020 el Brent cayó un 47,47 % en un día.

Eso no es un error de datos. Es el desplome del petróleo durante la pandemia,
uno de los días más importantes de la historia del mercado. Una regla del tipo
"más de 15 % es imposible" lo habría borrado.

Ahí entendí la diferencia. Hay cosas que son imposibles, como un precio
negativo, y esas sí se bloquean. Y hay cosas raras pero perfectamente posibles,
y sobre esas el pipeline no debería decidir por mí: debería avisarme y dejarme
mirar.

---

## ¿Un hueco en las fechas es siempre un problema?

No, y tratarlo como problema fue mi primera versión.

El mercado del petróleo no cotiza sábados ni domingos. Si busco días
consecutivos sin excepción, cada fin de semana genera una alerta y el sistema se
llena de ruido. Cuando todo alerta, nadie mira nada.

Comprobé en los datos cuál era el hueco más largo real: 6 días, por feriados
encadenados. Así que solo aviso por encima de eso.

Es un ejemplo de algo que aprendí haciendo esto: una validación tiene que
conocer el negocio. "Faltan días" no significa nada sin saber qué días se
espera que haya.

---

## ¿Por qué detenerse si el origen trae menos filas?

Si el archivo llega con 300 filas cuando yo ya tengo 10.047, pasó algo raro al
otro lado: se truncó la descarga, cambiaron el formato, el servidor devolvió una
página de error con extensión .csv.

En ese caso prefiero no cargar nada. Un pipeline que se detiene y avisa es
molesto. Uno que pisa datos buenos con un archivo roto es mucho peor, porque el
daño no se ve hasta mucho después.

---

## ¿Por qué DuckDB y no PostgreSQL o MySQL?

Porque no necesita servidor. Toda la base es un archivo, así que cualquiera que
clone el repositorio puede ejecutar el pipeline sin instalar ni configurar nada.

Para el volumen de este proyecto va de sobra, y está pensado para análisis, que
es justo el uso que le doy. Si esto creciera a varios millones de filas al día,
o si varias personas tuvieran que escribir a la vez, ahí sí cambiaría a
PostgreSQL.

---

## ¿Qué cosas dejé fuera a propósito?

**Reintentos con espera.** Si el origen falla, el pipeline falla y ya. Lo lógico
sería reintentar dos o tres veces esperando un poco más cada vez. No lo puse
porque esa responsabilidad es del orquestador, y lo voy a resolver con Airflow
en el siguiente proyecto.

**Notificaciones de verdad.** El script de bash deja apuntado dónde iría el aviso
por correo o Slack, pero no lo implementa. Prefiero dejar el hueco marcado antes
que inventar un envío que nadie configuró.

**Guardar el histórico de versiones de cada precio.** Ahora guardo el valor
actual y cuántas veces se corrigió, pero no los valores anteriores. Si hiciera
falta auditar qué decía el precio hace tres meses, habría que añadir una tabla
aparte.

---

## Lo que más me costó entender

Que un pipeline no es un script que mueve datos. Es un script que mueve datos
**y además sabe contar qué hizo**.

La parte de traer el CSV y meterlo en una tabla son veinte líneas. Todo lo
demás, el registro de ejecuciones, las validaciones, la ventana de relectura,
los umbrales medidos, existe para responder una sola pregunta cuando algo sale
mal: ¿qué pasó exactamente?

Sin eso, el día que un número no cuadre, la única respuesta posible es
encogerse de hombros.
