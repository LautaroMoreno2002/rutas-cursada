# Proyecto de Scraping Académico en Python

Este proyecto permite extraer información de carreras universitarias, incluyendo planes de estudio, correlativas, itinerarios y ámbitos de desempeño. Además, descarga un archivo PDF con información de períodos académicos y lo convierte a formato Excel.

---

## Requisitos previos

Es necesario contar con Python 3.9 o superior instalado y acceso a una terminal (CMD, PowerShell, Git Bash o terminal en Linux/Mac).

---

## Creación del entorno virtual

Desde la raíz del proyecto, ejecutar el siguiente comando:

```bash
python -m venv venv
```

Luego, activar el entorno virtual.

En Windows:

```bash
venv\Scripts\activate.bat
```

En Linux o Mac:

```bash
source venv/bin/activate
```

---

## Instalación de dependencias

Con el entorno virtual activo, instalar las dependencias principales del proyecto:

```bash
pip install -r requirements.txt
```

Para leer el PDF de la oferta y correr los tests hacen falta algunas más:

```bash
pip install -r requirements-dev.txt
```

---

## Configuración de variables de entorno

Crear un archivo `.env` en la raíz del proyecto y definir las variables necesarias. Un ejemplo de configuración es el siguiente:

```env
URL_BASE=https://www.ejemplo.edu.ar
URL_CARRERAS=https://www.ejemplo.edu.ar/carreras
OUTPUT_FILENAME=carreras.json

MAX_RETRIES=3
INITIAL_DELAY=2
DELAY_BETWEEN_CAREERS=15

URL_PERIODO=https://www.ejemplo.edu.ar/periodo
PERIODO_PDF_FILENAME=periodo.pdf
PERIODO_EXCEL_FILENAME=periodo.xlsx
```

Las URLs deben ajustarse según el sitio web de la universidad que se desea analizar.

---

## Ejecución de los scripts

Para extraer las carreras y sus planes de estudio, ejecutar:

```bash
python extractor-carreras.py
```

El script generará un archivo JSON con toda la información obtenida.

Para descargar el período académico y convertir el PDF a Excel, ejecutar:

```bash
python extractor-periodo.py
```

Como resultado se obtendrá el archivo PDF descargado y un archivo Excel con los datos extraídos.

---

## Front y Excel de ejemplo

- `maqueta/`: la web, que entrega la propia API. Pide crear una cuenta o ingresar. Ver [`maqueta/README.md`](maqueta/README.md).
- `ejemplos-excel/`: caminos de cursada de ejemplo con el formato de la planilla de rutas, calculados con los planes y
  la oferta real del 2° semestre 2026.

---

## Archivos del proyecto

El script `extractor-carreras.py` se encarga del scraping de las carreras y sus planes de estudio. El script `extractor-periodo.py` descarga el PDF del período académico y lo convierte a Excel. El archivo `requirements.txt` contiene las dependencias principales del proyecto y el archivo `.env` almacena la configuración del entorno.

---

## API (FastAPI) y base de datos

La carpeta `src/api` entrega la web, expone los datos que generan los scripts y guarda los del estudiante. Todo queda en una
base de datos, que se elige con `DATABASE_URL`: SQLite si está vacía, MySQL o PostgreSQL. Para publicarla en un VPS, Render o
Vercel, ver [`DESPLIEGUE.md`](DESPLIEGUE.md).

### Levantarla

```bash
python -m pip install -r requirements.txt
python iniciar.py
```

`iniciar.py` levanta todo y abre http://localhost:8000. Se corta con `Ctrl + C`. En un servidor, el programa es
`uvicorn app:app`.

Los comandos se corren desde la raíz del repo. Los datos de la UNGS ya vienen en `src/data`. El `.env` (copia de
`.env.example`) solo hace falta para usar otra base, mandar emails o volver a scrapear.

* Documentación interactiva (probar cada endpoint desde el navegador): http://localhost:8000/docs
* Qué datos hay cargados: http://localhost:8000/estado

### Tablas

Se crean solas. Están definidas en `src/db/tablas.py` y la conexión en `src/db/db.py`; `python src/db/db.py` muestra
cuántas filas tiene cada una.

| Tema | Tablas |
|---|---|
| Carreras y planes | `carrera`, `materia`, `correlativa`, `itinerario` |
| Oferta de cada período | `periodo` (uno solo es el vigente), `actividad`, `comision`, `horario` |
| Estudiantes | `usuario`, `sesion`, `usuario_materia`, `ruta`, `resena` |
| Funcionamiento | `dato` (estado del scraping, archivos ya cargados), `intento` (contraseñas equivocadas) |

### De los archivos a la base

| Archivo (en `src/data`) | Quién lo escribe |
|---|---|
| `carreras.json` | `extractor-carreras.py` |
| `periodo_con_materias.json` | `leer-periodo.py` |
| `periodo_meta.json` | a mano: año y semestre de esa oferta. Cargar otro período no borra los que ya estaban en la base |

La API carga esos archivos tal como los dejan los scripts, y al guardarlos en la base:
- les asigna ids (slugs, ej. `licenciatura-en-sistemas`, `programacion-iii`);
- resuelve las correlativas contra los nombres del plan (sin importar mayúsculas, acentos o guiones);
- asocia los nombres del itinerario aunque no coincidan exacto ("Especificación…" / "Especificaciones…");
- une las comisiones repetidas del formato sin aulas y separa días y horarios.

Si se vuelve a correr un script, la API toma los datos nuevos sin reiniciarse. Un archivo que no cambió no se vuelve a cargar,
así no pisa lo que se haya actualizado con `POST /scraping/*`, que guarda directo en la base.

### Endpoints

| Método | Ruta | Para qué |
|---|---|---|
| GET | `/carreras` | Listado (`?q=` filtra por nombre) |
| GET | `/carreras/{id}` | Detalle: plan, correlativas, itinerarios, ámbitos |
| GET | `/carreras/{id}/materias` y `/materias/{materia_id}` | Plan; una materia con qué habilita y sus comisiones |
| GET | `/carreras/{id}/itinerarios` · `/ambitos` | Itinerarios sugeridos · ámbitos de desempeño |
| GET | `/carreras/{id}/correlativas?aprobadas=...` | Árbol (nodos/aristas, nivel, estado) y % de avance |
| GET | `/carreras/{id}/oferta` | Comisiones del período vigente para el plan, materias sin oferta y anuales que esperan al 1° semestre |
| GET | `/oferta?q=&dia=&aula=` | Oferta completa del período vigente. Las dos aceptan `periodo=2026-1` para consultar otro guardado |
| GET | `/oferta/periodos` | Los períodos guardados |
| GET/PUT | `/oferta/periodo` | El vigente: ver / elegir cuál de los guardados es (`anio`, `semestre`) 🔑 |
| GET | `/aulas` | Aulas de la oferta vigente con su puntaje promedio |
| POST | `/auth/registro` | Crear cuenta: `nombre`, `email`, `clave`, `carreras`, `preferencias`. Devuelve el token |
| POST | `/auth/login` · `/auth/salir` | Ingresar (devuelve el token) · cerrar la sesión |
| POST | `/auth/olvide` · `/auth/restablecer` | Pedir por email un código (vence en 15 minutos) · elegir otra contraseña con el código |
| GET/PATCH/DELETE | `/yo` 🔒 | Mis datos: ver / modificar nombre, email y carreras / borrar la cuenta |
| PUT | `/yo/clave` · `/yo/foto` · `/yo/preferencias` 🔒 | Cambiar contraseña · foto · horarios |
| PUT | `/yo/cursadas` 🔒 | Informar todas las materias cursadas de una carrera. `estado`: cómo quedan las nuevas (`regular` o `aprobada`) |
| PUT | `/yo/aprobadas` 🔒 | Pasar a aprobadas todas las regularizadas de una carrera |
| PUT | `/yo/materias` 🔒 | Guardar juntos los cambios de varias: `{"carrera_id": …, "cambios": {"programacion-i": {"estado": "aprobada", "nota": 8}, "otra": null}}`. `null` la quita |
| PUT/DELETE | `/yo/materias/{materia}` 🔒 | Una materia con detalle: `estado` (aprobada, regular, cursando, libre), `nota`, `anio`, `semestre` |
| GET | `/yo/avance` 🔒 | % de avance, promedio y finales pendientes en cada una de mis carreras |
| GET/POST/DELETE | `/resenas` | Opiniones de aulas o comisiones (puntaje 1 a 5). Opinar y borrar las propias 🔒 |
| POST | `/carreras/{id}/planificar` | Caminos por semestre |
| POST | `/carreras/{id}/planificar/excel?camino=1` | Los caminos en `.xlsx` |
| GET/POST | `/yo/rutas/{id}` 🔒 | Mis rutas en esa carrera: listar / guardar un camino o empezar una propia |
| GET/PUT/DELETE | `/yo/rutas/{id}/{ruta}` 🔒 | Una ruta: ver / cambiar / borrar. Con `"guardar": false` muestra cómo quedaría. `elegida` sirve como `{ruta}` |
| PUT | `/yo/rutas/{id}/{ruta}/elegir` 🔒 | Que sea la ruta elegida |
| GET | `/yo/rutas/{id}/{ruta}/excel` 🔒 | Una ruta en `.xlsx` |
| GET | `/usuarios` | Todas las cuentas, sin contraseñas ni notas 🔑 |
| PATCH/DELETE | `/usuarios/{id}` | Corregir `nombre` o `email`, activar o desactivar (`desactivado`) / borrar la cuenta 🔑 |
| POST | `/usuarios/{id}/blanquear` | Reemplazar su contraseña por una temporal, que se devuelve esa única vez 🔑 |
| POST | `/scraping/carreras` | Corre `extractor-carreras.py` (`filtro` opcional, ej. `"sistemas"`) 🔑 |
| POST | `/scraping/periodo` | Guarda la oferta de un período: `extractor-periodo.py` + `leer-periodo.py` (`url_pdf`, `anio`, `semestre` y `forzar` opcionales) 🔑 |
| GET | `/scraping/estado` | En curso / ok / error. Para quien administra, también la salida de los scripts |

🔒 = necesita el header `Authorization: Bearer <token>`. La sesión dura 30 días. Las contraseñas se guardan con scrypt y
sal propia; del token solo se guarda el hash. Después de 10 contraseñas equivocadas, esa cuenta espera 15 minutos.

🔑 = solo quien administra: con su sesión o con el header `X-Admin-Token` (ver "Administrar").

El código para recuperar la contraseña llega por email, vence a los 15 minutos y se pueden pedir 5 por día. Para activarlo,
`python src/api/correo.py` (ver "Emails" en [`DESPLIEGUE.md`](DESPLIEGUE.md)). Sin eso, el código aparece en la terminal de la API.

En cualquier lugar que pide materias se pueden usar ids o nombres (`"Programación III"`).

### Planificar

```json
POST /carreras/licenciatura-en-sistemas/planificar
{
  "aprobadas": ["Programación III", "Bases de Datos I"],
  "preferencias": {
    "max_materias": 3,
    "trabaja": true,
    "turnos": ["noche"],
    "dias": [1, 2, 3, 4, 5, 6],
    "prioridad": "anuales",
    "inicio_anio": 2027,
    "inicio_semestre": 1,
    "terminar_anio": 2030,
    "terminar_semestre": 2
  }
}
```

`aprobadas` son las materias cursadas: regularizadas o aprobadas. Otras preferencias:

| Campo | Qué hace |
|---|---|
| `horarios` | Horas libres de cada día: `[{"dia": 1, "desde": "18:00", "hasta": "22:00"}]`. Si hay alguna, reemplaza a `turnos` y `dias` |
| `max_horas_semanales` | Tope de horas de cursada por semana |
| `prioridad` | Qué entra primero en cada semestre: `anuales` (por defecto), `semestrales` o `ninguna` |
| `terminar_anio`, `terminar_semestre` | Fecha para recibirse. Sin fecha, lo antes posible |

Con una fecha, la respuesta trae `objetivo`: si se llega (`viable`) y, si no, los `motivos` y las `sugerencias`,
que son cambios de preferencias ya probados. `imposible` indica que la fecha no se alcanza con ningún camino;
si es `false`, ninguno de los caminos probados llega.

Reglas: correlativas cursadas al inicio del semestre (y las 14 materias del Laboratorio Interdisciplinario),
anuales en dos semestres seguidos con la misma comisión y **empezando siempre en un 1° semestre**, sin superposición horaria, dentro de los turnos y días
elegidos (si `trabaja` y no hay turnos, solo noche; los sábados se aceptan en cualquier horario salvo que
`sabado_cualquier_turno` sea `false`). Devuelve hasta 3 caminos (camino crítico, itinerario oficial, carga
liviana y variantes de comisiones).

Los horarios son **siempre los del período vigente**, sin importar desde cuándo se calcule: con `inicio_anio: 2020` se usan los
mismos, aunque haya guardados de esa época. En los otros semestres son una estimación (`fuente_oferta: "estimada"`). Si una materia no figura en la oferta, se supone que se dicta en el otro semestre.
Las anuales no están en la oferta del 2° semestre: su horario fijo, si se conoce, se anota en `HORARIOS_HABITUALES`
(`src/api/datos.py`). Hoy está el Taller de Tesina de Sistemas: jueves de 18 a 22.

### Mis rutas

Se pueden guardar hasta 20 por carrera y una es la elegida. `POST /yo/rutas/{id}` recibe `nombre`, `preferencias`, `elegir`
(por defecto `true`; la primera lo es siempre) y dónde va cada materia; sin `materias`, empieza vacía. Cada materia es:
`{"id": "programacion-i", "anio": 2027, "semestre": 1, "comision": "COM-01 · Lunes 18 a 22"}`. `comision` es la `clave`
que devuelven la oferta y los caminos; sin ella se busca la que mejor entre. Se respeta esa ubicación aunque quede fuera de
los horarios o supere las materias por semestre. Si no se puede (correlativas, superposición, anuales), la materia se
reubica y el motivo va en `avisos`. Cuando dos se superponen queda la que está primera en la lista.

Las materias que no están en la lista quedan en `sin_ubicar`. Con `"completar": true` se ubican solas, sin mover las demás.
`proximo` es el semestre que sigue al último, con lo que se podría cursar.

`GET` devuelve la ruta al día: saca lo que ya se cursó y reubica lo que quedó en un semestre que ya pasó. Con
`"desde_antes": true` en `preferencias` (la web lo manda al calcular desde un semestre anterior al vigente) los pasados se conservan.

El Excel tiene el formato de `RUTAS_SEMESTRE_2_O_MAS_MATERIAS.xlsx`: un bloque por semestre con la grilla de 7 a 0 hs y
la tabla *Cursar / Disp / Materias / Dias / Horarios / HS / Correlativas* (`SI` = este semestre, `SI2`, `SI3`… = dentro
de 1, 2… semestres), más una hoja *Resumen*.

### Administrar

Lo hace una sola cuenta. Se indica cuál es con este comando, después de registrarla en la web:

```bash
python src/api/usuarios.py admin tu@email.com
```

En **Configuración** le aparecen dos pestañas más:

- **Períodos**: importar horarios y elegir el vigente.
- **Usuarios**: ver las cuentas, corregir el nombre o el email, blanquear la contraseña, desactivar, activar y borrar.
  - Con la contraseña temporal solo se puede elegir otra. Hasta entonces, el resto de la API responde 403.
  - Una cuenta desactivada no puede ingresar ni recuperar la contraseña, y conserva sus datos.
  - La cuenta que administra no se cambia desde ahí, para no quedarse sin nadie que administre.

También se puede sin una cuenta, con `ADMIN_TOKEN` en el `.env` y el header `X-Admin-Token`; si no está definido, ese camino
queda cerrado.

### Scraping desde la API

Para leer el PDF hace falta `requirements-dev.txt`.

```bash
# generar un token:  python -c "import secrets; print(secrets.token_urlsafe(32))"
curl -X POST localhost:8000/scraping/carreras -H "X-Admin-Token: $ADMIN_TOKEN" \
     -H "Content-Type: application/json" -d '{"filtro": "sistemas"}'
curl -X POST localhost:8000/scraping/periodo -H "X-Admin-Token: $ADMIN_TOKEN" \
     -H "Content-Type: application/json" \
     -d '{"url_pdf": "https://www.ungs.edu.ar/wp-content/uploads/2026/07/Oferta-Academica-2-2026-v03.pdf"}'
curl localhost:8000/scraping/estado
```

Los scripts se ejecutan tal cual (se importan desde `src/scrapper`). Si `extractor-periodo.py` no encuentra el PDF en
el primer `<h2>` de la página, la API busca un PDF de oferta semestral (descarta intensivos y mesas de examen); también
se le puede pasar `url_pdf`. El año y semestre se toman del nombre del PDF (`Oferta-Academica-2-2026` → 2° semestre 2026).

**Nunca se pisan datos buenos con datos rotos:**
- Carreras: si una carrera vuelve con error o sin plan de estudios (por ejemplo, porque cambió el HTML), se conserva la
  versión anterior. Si ninguna trae plan, no se cambia nada.
- Período: cada uno se guarda aparte. Uno posterior al vigente pasa a ser el vigente; uno anterior solo queda guardado.
- `leer-periodo.py` escribe en un archivo temporal y la oferta de ese período se reemplaza solo si la
  nueva tiene actividades y no es mucho más chica que la anterior (menos de la mitad se considera incompleta).
- Si el PDF es el mismo que la vez anterior (se compara su hash SHA-256), no se reprocesa.
- `"forzar": true` saltea estos dos últimos controles cuando sabés que el cambio es correcto.

### Tests

```bash
pytest -q
```

Usan una carpeta temporal con datos generados por los propios scripts; nunca tocan `src/data`.

---

## Recomendaciones

Se recomienda respetar los tiempos de espera configurados para evitar sobrecargar el servidor, verificar periódicamente la estructura HTML del sitio en caso de fallos y ejecutar siempre los scripts con el entorno virtual activado.

---

Este proyecto tiene fines educativos y académicos.
