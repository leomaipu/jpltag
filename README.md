# jpltag

Aplicación web única para los 3 Juzgados de Policía Local de Maipú (JPL1,
JPL2, JPL3): reemplaza los 6 scripts de Python que hoy corren por
separado, por terminal, para generar las cartas de notificación/citación
de infracciones TAG (Art. 3° Ley 18.287).

El problema que resuelve: hoy un infractor con más de una multa en el
mes recibe más de una carta (una por cada vez que corre el script). Acá
todas las infracciones de una misma patente en el mes se agrupan en
**una sola carta**, con una tabla que lista cada causa por separado.

Se publica en `jpltag.maiproject.cl` — ver [DESPLIEGUE.md](DESPLIEGUE.md)
para instalarla en el servidor.

## Estructura del proyecto

```
config/     configuración de Django (settings, urls, wsgi)
nucleo/     modelos: Juzgado, BloqueHorario (agenda con cupos),
            PerfilUsuario/Rol (quién puede hacer qué)
motor/      paquete Python plano (NO es una app Django) con la lógica de
            negocio portada fielmente de los scripts originales: lectura
            y mapeo flexible de columnas del Excel, detección de N° de
            parte duplicado, agrupación de infracciones por patente,
            cálculo de multa por tipo de causa, asignación de agenda, y
            la generación de las cartas oficiales en .docx a partir de
            la plantilla Word de cada Juzgado y tipo de carta
            (motor/plantilla.py, motor/plantillas_defecto/)
procesos/   la app web: login, panel, subir nómina → generar cartas,
            ver/descargar resultado, agenda, plantilla y logos del Juzgado
```

`motor/` es deliberadamente independiente de Django: es el mismo motor
que corrían los scripts, solo que parametrizado por juzgado (`config`,
un dict) en vez de constantes fijas por archivo. Se puede probar y usar
sin levantar la aplicación web.

### Tres tipos de carta, una plantilla Word por Juzgado y tipo (Módulos 1 y 2)

Cada Juzgado emite tres tipos de carta, que se elige al subir la nómina:

| Tipo | Qué dice | Agenda |
|---|---|---|
| Citación | Cita a prestar declaración en una fecha y hora (Art. 3° Ley 18.287) | A elección: un bloque de `/agenda/` o las fechas escritas al generar |
| Citación y sentencia | Lo anterior + "si no concurre, será CONDENADO(A) al pago de N UTM por infracción" | A elección |
| Sentencia | Notifica la sentencia ya dictada (Art. 18° Ley 18.287); se indica la fecha de la sentencia al generar | No usa agenda ni gasta cupos |

**El texto legal vive en el Word, no en el código.** Las 9 plantillas
(3 Juzgados × 3 tipos) están en `motor/plantillas_defecto/jpl1/`,
`jpl2/`, `jpl3/` (`citacion.docx`, `citacion_sentencia.docx`,
`sentencia.docx`), adaptadas de los ejemplos que entregó cada Juzgado:
conservan su diseño y su redacción (por ejemplo, la citación del 2do
JPL no dice "a prestar declaración indagatoria"; el 1ro y el 3ro sí;
ver abajo las del 1er JPL).
Se usan según el número del Juzgado (`jpl1`/`jpl2`/`jpl3` en el slug, o
"PRIMER/SEGUNDO/TERCER" en el nombre): **el slug de cada Juzgado debe
ser `jpl1`, `jpl2` o `jpl3`**. Si no se puede deducir el número y el
Juzgado no subió plantilla propia, la generación **falla con un mensaje
claro** en vez de usar el texto legal de otro Juzgado.

**1er JPL, «Citación y sentencia» y «Notificación de sentencia»** (nov-2026):
salen de los modelos que entregó el Juzgado (`MODELO PLANTILLA CITACIÓN Y
SENTENCIA` y `MODELO PLANTILLA NOTIFICACIÓN DE SENTENCIA`), con su
redacción ("Cítese al denunciado... a formular descargo", "SE RESUELVE:
Condénese..."). Los campos de combinación del modelo pasaron a marcadores
(`«Placa_Vehiculo»` → `{{ patente }}`; «Fecha/Hora_Citacion_Proceso» →
`{{ clausula_audiencia }}`, que sin hora dice solo «el día X» y sin fecha
«en fecha y hora a coordinar»). La firma con timbre escaneada que traía el
modelo **no** está en el repo: va por `/plantilla/` como en los demás. La
notificación de sentencia va fechada el día de la sentencia
(`{{ fecha_audiencia_larga }}`, la fecha que se indica al generar). Para
que la carta de citación y sentencia quepa en una hoja con timbre y firma,
«Queda notificado en este acto...» va a la izquierda del bloque de firma.

**Nómina de `cleandata/ajustar_jpltag.py`.** El motor lee sin adaptadores
los Excel de SMC que limpia ese script: `NOMBRE INFRACTOR` + `APELLIDO
PATERNO` + `APELLIDO MATERNO`, `DESCRIPCION_CAUSA` como disposición (sin el
« - ID:…» que SMC agrega a cada causa), `FECHA INFRACCIÓN` en `AAAA-MM-DD`
(la carta la imprime `DD/MM/AAAA`) y `HORA INFRACCIÓN` con segundos (la carta
imprime `HH:MM`). El ROL va tal como lo trae la nómina.

- La `FECHA_CITACION` de SMC **no** es la fecha de la audiencia: el motor no
  la lee. La fecha de audiencia sale del formulario al generar (o de la
  agenda, si está activa).
- El script deja **un archivo por mes de infracción**
  (`<nombre>_AAAA-MM_jpltag.xlsx`), porque el motor procesa una nómina de un
  mes (el «mes predominante»: con un archivo por mes, todas las patentes son
  de ese mes). Las filas sin fecha de infracción van en
  `<nombre>_sin_fecha_jpltag.xlsx` para revisarlas a mano.
- Las causas pagadas se omiten (quedan anotadas en `_revisar.xlsx`); las
  archivadas sin pago se procesan.

Cada Juzgado puede cambiar su texto desde `/plantilla/`: descarga la que
se usa hoy ("Descargar la que se usa hoy"), la edita en Word conservando
los marcadores (`{{ nombre_infractor }}`, `{{ patente }}`, una tabla con
`{%tr for causa in causas %}` … `{%tr endfor %}`, etc.; la lista completa
está en el docstring de `motor/plantilla.py`) y la vuelve a subir (o
desde el campo correspondiente de `Juzgado` en `/admin/`). Antes de
guardarla, la app genera una carta de prueba con datos ficticios y
comprueba que traiga nombre, RUT, patente, tabla de infracciones y la
fecha de la audiencia/sentencia, para atrapar un marcador mal escrito o
un Word sin los datos antes de que arruine una impresión real
(`motor.plantilla.validar_plantilla`).

Logo, sello judicial y firma se suben desde la misma pantalla — se
validan como imagen real (Pillow, ver `requirements.in`) y tienen una
vista previa que no depende de que `MEDIA_URL` se sirva por HTTP (en
producción no se sirve, ver DESPLIEGUE.md). Sin logo propio se usa el
logo municipal que trae el repo (`motor/plantillas_defecto/logo_maipu.png`).
La firma y el sello **no** están en el repo (son de una persona
concreta): para el 2do JPL, la secretaria abogada sube su firma y el
secretario su timbre en `/plantilla/`; mientras no estén cargados, la
carta sale con una línea punteada para firmar a mano. Cargos de quien
firma disponibles: Secretario, Secretaria, Secretario abogado, Secretaria
abogada.

En el bloque de firma va el timbre arriba, la firma (o la línea punteada)
y debajo el nombre y el cargo, centrados. Cada imagen se achica hasta caber
en su caja sin deformarse (`motor/plantilla.py`, `CAJA_*_IN`): timbre de
hasta 0,45" de alto y firma de hasta 0,5" (0,8" si el juzgado no cargó
timbre aparte, como el 3er JPL, que sube firma y timbre en una sola
imagen). Así una imagen alta no empuja la tabla de multas a otra hoja.

Cuántas infracciones caben en una hoja (`Juzgado.max_causas_por_pagina`,
12 por defecto): se mide con LibreOffice (`motor/tests/test_paginas.py`,
que se salta si no está instalado) con las plantillas por defecto, timbre y
firma apilados y el peor caso realista de la nómina (nombre, domicilio y
lugar más largos, en una página de continuación) — caben en los 3
juzgados. Si las 12 infracciones de una patente tuvieran todas el lugar más
largo de la nómina, el 2do JPL se pasaría de hoja (también con las
plantillas anteriores): ahí conviene bajar el valor de ese juzgado. Si una
patente tiene más, la carta sale en varias partes
completas ("Parte 2 de 3: infracciones 13 a 24 de 26"), cada una con su
firma. Con una plantilla propia más alta o más compacta, ajustar desde
`/admin/`.

**Rol:** el ROL de cada causa es el valor de la columna «ROL» de la nómina,
con valores como `13Y95046/26` (juzgado + serie + folio / año) o, en el 1er
JPL, el número solo (`7086573`), y la carta lo imprime tal cual
(`motor/cartas.formatear_rol`). Para las fechas de audiencia por bloques, el
folio es el número tras la letra de la serie (`13Y95046/26` → 95046, `2026-Y-127795` →
127795) o el ROL completo cuando es solo un número (`motor/audiencias.correlativo_rol`). La columna se reconoce solo
por su encabezado completo (`ROL`, `ROL CAUSA`, `N° ROL`…; `CAUSA` sola no se toma, porque puede ser la descripción): un
patrón por subcadena tomaría `ROLMOP` como ROL. Una causa sin ROL sale
`PENDIENTE`, y la pantalla de resultado avisa cuando falta la columna o hay
filas vacías. `Reg N°` sigue en «folio carta trámite» mientras la nómina no
lo traiga.

**Agenda o fechas del Juzgado:** en cada generación de citaciones la persona
elige de dónde sale la audiencia:

- **Fechas del Juzgado** (por defecto): las escribe en el formulario, por
  bloque de folios del ROL (`127795-129000 14/12/2026 09:30`) o por cantidad
  de cartas (una fecha por línea + «Cartas por fecha»). La hora es opcional;
  si se escribe, la carta dice «a las HH:MM hrs.». No se toman cupos.
- **Agenda**: cada citación toma un cupo (fecha y hora) de `/agenda/`, una
  por patente. Si los cupos libres no alcanzan para todas las cartas, no se
  genera: el mensaje dice cuántos faltan y la nómina queda guardada para
  seguir después de agregar bloques (o de cambiar a «Fechas del Juzgado»).
  Ninguna carta sale «a coordinar».

La sentencia no usa ninguna de las dos (pide la fecha de la sentencia).

### Plantillas con control de cambios y comentarios

Las plantillas Word pueden subirse con el control de cambios activo y con
comentarios de revisión: Word los imprime (cambios en color, globos al margen)
si quedan en el archivo, y las cartas son documentos oficiales. `motor/revisiones.py`
limpia una copia en memoria de la plantilla antes de usarla —tanto al validarla
como al generar cada carta—: acepta todos los cambios (lo insertado queda como
texto normal, lo eliminado desaparece), descarta los registros de formato anterior,
borra los comentarios y la lista de revisores y apaga el seguimiento de cambios.
El archivo guardado en el Juzgado no se modifica.

### Diseño de la interfaz (manual de marca de la Municipalidad)

La interfaz sigue el manual de marca: tipografía **Rubik** (variable, licencia
OFL, autoalojada en `procesos/static/procesos/fonts/`), azul `#10174a`,
turquesa `#33cccc`, magenta `#e60380` y ámbar `#ffb71b`, la barra tricolor del
subrayado del logo, bloques con la esquina superior redondeada, botones
píldora y los tres puntos. El logo y el escudo se extrajeron del manual como
SVG (`procesos/static/procesos/img/`), solo optimizados (svgo, 2 decimales).

- **Mobile first y adaptativa**: teléfono (<720 px) con barra superior y
  navegación inferior; tablet (≥720 px) con la navegación en la barra; escritorio
  (≥960 px) con riel lateral y logo completo. El CSS base es el de teléfono y las
  *media queries* solo agregan.
- **Todo propio, nada externo**: la CSP de producción (`SECURE_CSP` en
  `config/settings.py`) solo admite estilos, scripts y fuentes de `'self'`. Por
  eso no hay `<style>`, `style=""`, `on*=` ni scripts en línea ni CDN: el CSS está
  en `procesos/static/procesos/css/app.css` y la mejora progresiva en
  `.../js/app.js`. Todo funciona sin JavaScript; el JS agrega comodidad (zona de
  arrastre, estado de espera, selector de juzgado). `procesos/tests/test_diseno.py`
  falla si una pantalla vuelve a incluir algo que la CSP bloquearía.
- **Accesibilidad**: contrastes AA (botón primario `#d90277`, bordes de controles
  ≥3:1), foco visible, resumen de errores con foco, `forced-colors`,
  `prefers-reduced-motion` y barras que no se comen la pantalla con poca altura.
- Los estáticos se sirven con WhiteNoise (`collectstatic` corre en el
  `Dockerfile`). Los tests usan el almacenamiento simple y una prueba aparte ejecuta
  `collectstatic` con el almacenamiento de producción (manifiesto con hash).

### Mantenedor de bloques horarios (`/agenda/`)

Cada bloque es una audiencia con cupos; las citaciones toman cupos del primer bloque con lugar. Desde la agenda se puede agregar un horario, agregar una serie de un mismo día (hasta 48), editar, cerrar cupos y eliminar. Reglas, todas pensadas para no dejar cartas ya impresas apuntando a algo falso:

- Solo se ofrecen y se editan bloques que **aún no empiezan** (hora de Chile). Los que ya pasaron quedan en el Historial, de solo lectura.
- Un bloque **con cartas** (cupos ocupados) no cambia de fecha ni de hora, sus cupos no bajan de los ocupados y no se elimina. Para mover la audiencia: «Cerrar cupos» y crear un bloque nuevo (la pantalla ofrece el atajo).
- «Corregir cupos ocupados» es la única forma de devolver cupos a mano: pide un motivo y queda en `BloqueAjuste` (quién, cuándo, de→a, por qué), visible en la pantalla del bloque.
- La generación de cartas reserva los cupos bajo bloqueo de filas y en una sola transacción (`procesos.generacion.reservar_agenda`): dos generaciones simultáneas no se reparten el mismo cupo y editar un bloque no deja cartas con datos viejos. La corrida queda anotada `EN_CURSO` con los cupos que tomó (`cupos_por_bloque`); si falla, los devuelve; si el proceso muere a mitad de camino, a los 10 minutos la pantalla del bloque ofrece «Devolver los cupos de esa generación».
- La base exige `cupos_usados <= cupos_totales` (restricción) y dos pestañas no se pisan: el formulario lleva una huella de fecha, hora y cupos.
- En `/admin/` los cupos ocupados son de solo lectura y no se borran bloques con cartas.

### Generación de cartas en segundo plano (`procesos/generacion.py`)

La nómina del mes se sube **una sola vez**. La web la lee, agrupa y filtra,
hace los controles, reserva la agenda y deja la corrida «En cola» (unos
segundos). El worker (`python manage.py procesar_generaciones`, contenedor
aparte, uno solo) arma los paquetes de cartas sin el límite de 180 s de una
petición: una nómina completa son miles de cartas (medido el 29-oct-2026 con
PostgreSQL y 1 CPU: 15.447 cartas en 25 minutos). La pantalla de resultado
muestra «paquete N de M», se recarga sola y permite cancelar mientras está
en cola. Si el worker se detiene, la corrida sigue después desde el último
paquete terminado. Cada paquete se
arma en un proceso hijo que termina al guardarlo: así la memoria no crece
(medido el 29-oct-2026: sin esto, ~2,5 MB por carta quedaban tomados y el
contenedor moría pasadas las 300 cartas).

Controles al preparar:

- **Tope por archivo:** hasta `JPLTAG_MAX_CARTAS_POR_ARCHIVO` cartas por
  paquete (50; «Cartas por paquete» parte ahí). Cada paquete se descarga
  tal cual o comprimido en `.zip`.
- **Siempre en PDF** (si el servidor tiene el PDF activo y LibreOffice):
  cada paquete se entrega solo en `.pdf`, con permisos restringidos: se
  abre e imprime sin clave y los lectores de PDF no dejan editarlo
  (`motor/pdf.py`). Dificulta la edición casual; no es una firma
  electrónica ni impide que alguien con otra herramienta lo reescriba. El
  Word se arma para convertirlo y se borra; solo se entrega el Word del
  paquete cuyo PDF no salió, y se avisa. Si el servidor no convierte,
  todos salen en Word y también se avisa.

Cómo se arman los paquetes lo decide un ejecutor
(`motor/ejecucion_lotes.py`): en serie en el mismo proceso (pruebas, uso
directo del motor) o en procesos hijos, hasta
`JPLTAG_PAQUETES_EN_PARALELO` a la vez (el worker). `motor/plantilla.py`
solo le entrega tareas y arma el resultado en orden de paquete, así que el
N° de Carta y el seguimiento no dependen de cuántos se armen a la vez.
- **Patentes que ya recibieron carta** del mismo juzgado y período
  (citación y «citación y sentencia» cuentan como la misma familia; la
  sentencia va aparte): se pregunta si generar solo las que faltan o todas
  de nuevo. La nómina queda guardada mientras tanto (12 h, solo para quien
  la subió): no hay que volver a subirla. Cada corrida guarda sus patentes
  (`GeneracionCartas.patentes`); las anteriores a este cambio no cuentan.
- **Agenda sin cupo para todas:** con «Agenda», si los cupos libres no
  alcanzan para todas las cartas no se genera, ni «Citación» ni «Citación
  y sentencia»: el mensaje dice cuántos faltan y la nómina queda guardada
  (12 h) para seguir después de agregar bloques o de cambiar a «Fechas del
  Juzgado».
- **Paquetes que fallan:** sus cartas no quedan en el seguimiento, sus
  cupos vuelven a la agenda y la pantalla de resultado lo muestra; el
  detalle técnico va al registro del servidor.
- **Días sin juzgado:** las patentes de un día que ningún juzgado activo
  procesa van al log de errores (`FUERA_DE_TODO_RANGO`) y se avisan. Los
  rangos de los juzgados activos no se pueden traslapar (`Juzgado.clean`).
- **Firmante:** nombre y cargo son obligatorios y no se prellenan con el
  usuario conectado.

Lo rechazado antes de empezar no deja corrida ni archivos en disco; una
nómina sin mes reconocible o sin patentes del rango queda como corrida
«Falló», con el motivo. Sin worker (pruebas, `runserver`) la misma fase
de generación corre dentro de la petición
(`JPLTAG_GENERAR_EN_LA_PETICION`).

### UTM (Módulo 4)

«Valor de la UTM» (`/plantilla/utm/`) consulta el valor del mes y lo muestra junto
a lo guardado en cada juzgado. **Consultar no guarda nada**: el valor se guarda solo
al confirmar, porque define el monto de cada multa. Lo confirmado viaja firmado
para que no se pueda alterar, y si un juzgado cambió mientras se revisaba no se
guarda nada.

- **Fuente:** el servicio municipal `maipu-indicadores` si está `INDICADORES_URL` (con
  `INDICADORES_TOKEN_FILE` o `INDICADORES_TOKEN`); si no, la API oficial de la CMF con key
  propia (`CMF_API_KEY_FILE` o `CMF_API_KEY`); si tampoco, mindicador.cl. La constancia
  guarda el origen del valor: «CMF» o «registro manual». Si el servicio falla no se cambia
  de fuente: se conserva el valor guardado. Otra fuente es otro adaptador en
  `motor/utm.py`. Sin el valor del mes en curso, la pantalla no ofrece confirmar.
- **La key es un secreto:** la CMF la recibe en la URL, así que ningún error conserva
  esa URL, no se siguen redirecciones y las peticiones salientes no van a GlitchTip.
- **Constancia:** toda confirmación queda en `ConstanciaUTM` con persona, fecha y
  fuente, también los cambios en `/admin/`, que dejan el valor «Sin verificar».
- **Aviso:** el panel avisa a quien puede corregirlo si un juzgado no tiene
  confirmado el valor del mes. Nunca se actualiza solo.

## Roles y permisos

| Rol | Plantilla | Agenda | Generar cartas | Gestionar usuarios (en `/admin/`) |
|---|---|---|---|---|
| Operador | Editar | Editar | Sí | No |
| Secretario(a) | Editar | Editar | Sí | No |
| Jueza/Juez | Sin acceso | Editar | No | No |
| Administrador | Editar | Editar | Sí | Sí |

Definidos en `nucleo/models.py` (`PERMISOS_POR_ROL`), confirmados con el
Juzgado el 10-oct-2026. Un Administrador sin juzgado asignado ve los 3;
el resto, solo el suyo, y un perfil de otro rol sin juzgado no ve ninguno
(`/admin/` no deja guardarlo así). Los usuarios y perfiles se crean en
`/admin/`, que solo abre a superusuarios (`config/urls.py`): ahí no hay
aislamiento por juzgado. No hay pantalla propia de usuarios.

## Desarrollo local

Dos formas, a elegir:

**Con Docker** (no requiere nada instalado salvo Docker):

```bash
docker compose up --build
```

Levanta jpltag (web y worker) junto a un Postgres y un Valkey propios, en
`http://localhost:8000`. Es solo para desarrollo — en producción se usa
el `compose.yaml` que genera el script de despliegue del servidor, no
este archivo (ver DESPLIEGUE.md).

**Sin Docker**, con Python 3.13 y las dependencias de `requirements.txt`
(generadas con `pip-compile --generate-hashes --strip-extras` desde
`requirements.in`):

```bash
pip install --require-hashes -r requirements.txt
python manage.py migrate        # usa SQLite si no hay DATABASE_URL (ver abajo)
python manage.py createsuperuser
python manage.py runserver
# y en otra terminal, el worker que arma las cartas:
python manage.py procesar_generaciones
# (o, sin worker: JPLTAG_GENERAR_EN_LA_PETICION=True python manage.py runserver)
```

Sin un `.env`, `config/settings.py` cae a SQLite y a una caché en
memoria — es a propósito, solo para poder desarrollar y correr las
pruebas sin un Postgres/Valkey a mano. En el servidor real, `DATABASE_URL`
y `VALKEY_URL` siempre llegan vía `sudo maipu-nueva-bd jpltag` (ver
DESPLIEGUE.md) y ese fallback nunca se usa.

Después de crear un superusuario, hay que crear al menos un `Juzgado` y
un `PerfilUsuario` (rol Administrador) desde `/admin/` antes de poder
entrar a `/` con esa cuenta.

## Pruebas

El motor de negocio (lo más sensible: duplicados, agrupación, multas,
agenda, fechas en letras) tiene pruebas unitarias independientes de
Django:

```bash
python -m unittest discover -s motor/tests -t .
```

`procesos/tests/` prueba la app web sobre ese motor — login (incluido el
bloqueo de django-axes tras 5 intentos), los permisos de cada rol,
el flujo completo subir → generar → ver resultado → descargar, que una
plantilla propia de un Juzgado se use de verdad al generar sus cartas (y
que una con un marcador mal cerrado se rechace antes de guardarse), y lo
más importante: que un usuario de un Juzgado nunca pueda ver ni
descargar los resultados de otro (ahí está el RUT, el domicilio y el
nombre del infractor). Correr ambas suites (motor + procesos) antes de
cada despliegue:

```bash
python manage.py check
python manage.py test
```

## Dependencias

`requirements.in` lista las dependencias de primer nivel; `requirements.txt`
es el resultado de `pip-compile --generate-hashes --strip-extras` (con
hash de cada paquete, incluidas las dependencias transitivas, mismo
comando que usa Soporte Existencias) y es el que de verdad se instala —
en desarrollo y en la imagen de Docker. Para actualizar una versión:

```bash
pip-compile --generate-hashes --strip-extras --output-file=requirements.txt requirements.in
pip-audit -r requirements.txt
```
