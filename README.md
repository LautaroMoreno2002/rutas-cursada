# Rutas de cursada

Sitio para alumnos de la **UNGS**: cada alumno carga qué materias aprobó y cuáles está cursando, y el sistema calcula **rutas alternativas para terminar la carrera** con la oferta real de comisiones, sus días y horarios libres, el turno que prefiere y cuántas materias quiere cursar por semestre. Las rutas se ven en pantalla, con la grilla semanal de cada semestre, o se descargan en **Excel con una hoja por ruta**.

```
 Sitio de la UNGS          Scrapers (Python)                              Base de datos    API (FastAPI)            Front (React)
 Carreras (HTML)   ──► extractor_carreras.py ──► carreras.json ──────┐
                                                                     ├──► PostgreSQL ◄──► planificador de rutas ◄──► mi carrera,
 PDF de comisiones ──► extractor_periodo.py ──► leer_periodo.py ─────┘    (Supabase)      y export a Excel           planificar, oferta
```

## Índice

1. [Estructura del proyecto](#estructura-del-proyecto)
2. [Montar el proyecto desde cero](#1-montar-el-proyecto-desde-cero)
3. [Cómo usarlo](#2-cómo-usarlo)
4. [Publicarlo gratis](#3-publicarlo-gratis-supabase--render--github-actions)
5. [Tests](#4-tests)
6. [Problemas frecuentes](#5-problemas-frecuentes)

---

## Estructura del proyecto

```
.env.example              variables de entorno (copiar como .env)
requirements.txt          dependencias de Python
render.yaml               deploy gratuito en Render (API + front)
.github/workflows/        actualización automática de la oferta (GitHub Actions)
src/
  scrapper/               extractor_carreras.py, extractor_periodo.py, leer_periodo.py
  db/                     db.py + sql/ (01 → 05): el esquema de PostgreSQL. DER en src/db/README.md
  app/                    API (FastAPI)
    services/             planificador.py (motor de rutas), excel.py, importador.py
    routers/              endpoints
  manage.py               comandos: importar, demo, estado
  data/demo/              datos de DEMOSTRACIÓN (ficticios) con el formato de los scrapers
  tests/                  pytest
frontend/                 React + Vite
```

---

## 1. Montar el proyecto desde cero

### Requisitos

- **Python 3.11 o superior** y **Node.js 20 o superior**, más Git.
- Una cuenta gratuita en **[Supabase](https://supabase.com)** para la base de datos. Es opcional para probar: sin base configurada se usa SQLite.

Todos los comandos se ejecutan **desde la raíz del proyecto**.

### 1.1 Clonar e instalar

```bash
git clone https://github.com/LautaroMoreno2002/rutas-cursada.git
cd rutas-cursada

python -m venv venv
venv\Scripts\activate             # Windows (PowerShell o CMD)
# source venv/bin/activate        # Linux / Mac

pip install -r requirements.txt

cd frontend
npm install
cd ..
```

### 1.2 Configurar el `.env`

```bash
copy .env.example .env            # Windows
# cp .env.example .env            # Linux / Mac
```

Las URLs de la UNGS ya vienen completas. Lo que hay que completar es `DATABASE_URL` (paso siguiente), `JWT_SECRET` y `ADMIN_TOKEN`. Para generar valores aleatorios:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### 1.3 Crear la base de datos

**Opción A: Supabase (recomendada, es la que se usa publicada)**

1. En [supabase.com](https://supabase.com) creá un proyecto. Como región elegí **South America (São Paulo)**, la más cercana. Guardá la contraseña de la base.
2. Tocá **Connect** (arriba del panel) → **Session pooler** y copiá la URI. Usá el *Session pooler*, no la conexión directa (ver [problemas frecuentes](#5-problemas-frecuentes)).
3. Pegala en el `.env`, reemplazando `[YOUR-PASSWORD]` por tu contraseña:
   ```env
   DATABASE_URL=postgresql://postgres.abcdefgh:TU_CONTRASEÑA@aws-0-sa-east-1.pooler.supabase.com:5432/postgres
   ```
4. Creá las tablas:
   ```bash
   python src/db/db.py
   ```
   Ejecuta `01` → `05` de `src/db/sql/` en una sola transacción. Con `--reset` borra todo y lo vuelve a crear.

**Opción B: sin base, para probar rápido**

Dejá `DATABASE_URL` vacío. La API usa SQLite en `data/rutas_cursada.db` y crea las tablas sola. No hace falta correr `db.py`.

### 1.4 Cargar datos

**Datos de demostración.** Son ficticios: sirven para ver la app funcionando sin scrapear.

```bash
python src/manage.py demo
```

**Datos reales de la UNGS:**

```bash
# Carreras, planes, correlativas e itinerarios (todas tardan ~10 min por la pausa entre carreras)
python src/scrapper/extractor_carreras.py                                   # menú interactivo
python src/scrapper/extractor_carreras.py --carrera "Licenciatura en Sistemas"
python src/scrapper/extractor_carreras.py --todas
python src/manage.py importar-carreras data/carreras.json

# Oferta de comisiones del semestre (PDF)
python src/scrapper/extractor_periodo.py      # descarga el PDF, lo pasa a Excel y detecta año y semestre
python src/scrapper/leer_periodo.py           # Excel -> data/periodo_con_materias.json
python src/manage.py importar-oferta data/periodo_con_materias.json

python src/manage.py estado                   # qué quedó cargado
```

Las importaciones se pueden repetir: actualizan en el lugar y no pierden el progreso de los alumnos. Cada semestre se guarda aparte, así queda el historial de ofertas. Si el semestre no se pudo detectar, agregá `--anio 2027 --semestre 1`.

### 1.5 Levantar la app

Hacen falta dos terminales, ambas con el `venv` activado.

```bash
# Terminal 1: API en http://localhost:8000 (documentación interactiva en /docs)
uvicorn app.main:app --app-dir src --reload

# Terminal 2: front en http://localhost:5173
cd frontend
npm run dev
```

Abrí **http://localhost:5173**.

---

## 2. Cómo usarlo

### Como alumno

1. **Crear cuenta** con nombre, email y contraseña.
2. **Elegir la carrera.**
3. **Mi carrera**: el plan aparece agrupado por semestre del itinerario oficial. Marcá cada materia como *Pendiente*, *Cursando* o *Aprobada*; el botón *Marcar todas como aprobadas* agiliza la carga por semestre. Si estás cursando, elegí tu comisión para que tus compañeros vean cuántos están en cada una. Al terminar, **Guardar progreso**.
4. **Planificar**: elegí los parámetros.
   - **Empezar en**: el semestre desde el que se arma la ruta.
   - **Materias por semestre** y **máximo de horas semanales**.
   - **¿Cuándo podés cursar?**: días y franjas. *Trabajo de día* precarga lunes a viernes de 18 a 23 y sábados de 8 a 14.
   - **Turno preferido**: lo prioriza sin excluir el resto.
   - **Quiero terminar en N años**: marca qué rutas cumplen el objetivo.
   - **Contar como aprobadas las que estoy cursando** e **incluir materias sin horarios publicados**.
5. **Resultados**: cada ruta aparece como una línea con un punto por semestre. Debajo, la grilla semanal de cada semestre con las comisiones elegidas, y *Ver las otras materias pendientes* explica por qué cada una quedó afuera (faltan correlativas, no se dicta, se superpone, fuera de tu horario...).
6. **Descargar Excel**: una hoja *Resumen* más una hoja por ruta, con el mismo formato de la planilla manual (grilla Lunes a Sábado de 7 a 23 y columnas Cursar / Disp / Materias / Días / Horarios / HS / Correlativas).
7. **Oferta**: todas las comisiones del semestre con horarios, aulas, docentes y cuántos alumnos de la app las cursan. Se puede filtrar por turno.

> Si la oferta de un semestre futuro todavía no se publicó, se usan los horarios del mismo semestre del año anterior y se indica *"horarios estimados"*.

### Cómo se calculan las rutas

- Cada semestre se elige la mejor combinación de materias y comisiones que tenga las **correlativas** cumplidas, **no se superponga**, entre en **tu disponibilidad** y respete el máximo de materias y horas. Las **anuales** ocupan dos semestres seguidos.
- Se priorizan las materias del **camino crítico** (las que destraban más correlativas) y las que **sólo se dictan en un semestre del año**, porque postergarlas cuesta un año.
- Se simulan varias estrategias (*Más rápida*, *Itinerario oficial*, *Más liviana*, *Turno preferido*) con variaciones, y una búsqueda local prueba postergar materias que bloquean a otras. Se muestran las mejores rutas distintas.

### Como administrador

Los endpoints `/api/admin/...` piden el header `X-Admin-Token` con el valor de `ADMIN_TOKEN`. Desde **http://localhost:8000/docs** se puede, por ejemplo, **subir directamente el PDF de comisiones** en `POST /api/admin/oferta/importar`. Es útil cuando a mitad de año el PDF pasa de "sin aulas" a "con aulas".

| Comando | Para qué |
|---|---|
| `python src/manage.py importar-carreras data/carreras.json` | Carga o actualiza carreras y planes |
| `python src/manage.py importar-oferta data/periodo_con_materias.json` | Carga o actualiza la oferta de un semestre |
| `python src/manage.py vincular` | Recalcula `materia_actividad` (materia del plan ↔ actividad de la oferta) |
| `python src/manage.py estado` | Resumen de lo cargado |
| `python src/manage.py demo` | Datos de demostración |

---

## 3. Publicarlo gratis: Supabase + Render + GitHub Actions

| Parte | Servicio | Plan gratuito |
|---|---|---|
| Base de datos | **Supabase** (PostgreSQL) | 500 MB por proyecto, 2 proyectos. **Se pausa tras 1 semana sin actividad.** |
| API | **Render**, Web Service | 750 h/mes. **Se duerme tras 15 min sin uso** y tarda ~1 min en despertar. |
| Front | **Render**, Static Site | Gratis y siempre despierto. |
| Actualizar la oferta | **GitHub Actions** | Gratis en repos públicos. |

La tarea programada que actualiza la oferta corre dos veces por semana, así que también mantiene activa la base de Supabase. Mientras el front se carga al instante, la API puede tardar un minuto en despertar: el sitio muestra un aviso cuando eso pasa.

### Paso a paso

1. **Supabase**: creá el proyecto y las tablas (pasos 1.3 y 1.4). Copiá la URI del *Session pooler*.
2. **Render** ([render.com](https://render.com), con tu cuenta de GitHub): **New → Blueprint** → elegí este repositorio. Lee `render.yaml` y crea dos servicios. Te pide:
   - En `rutas-cursada-api`: `DATABASE_URL` (la URI de Supabase) y `CORS_ORIGINS` (la URL del front, por ejemplo `https://rutas-cursada.onrender.com`).
   - En `rutas-cursada`: `VITE_API_URL` (la URL de la API + `/api`, por ejemplo `https://rutas-cursada-api.onrender.com/api`).

   Si el nombre ya estaba tomado, Render agrega un sufijo a la URL: copiá las URLs reales que te muestra y corregí las variables (después, *Manual Deploy* del front).

   `JWT_SECRET` y `ADMIN_TOKEN` se generan solos. Para ver el token de admin: servicio de la API → *Environment*.
3. **GitHub Actions**: en el repo, **Settings → Secrets and variables → Actions → New repository secret**, con nombre `DATABASE_URL` y la misma URI. Para probarlo: **Actions → Actualizar oferta → Run workflow** (tildá *carreras* la primera vez).

> GitHub desactiva las tareas programadas de un repo público después de 60 días sin commits. Si pasa, se reactivan desde la pestaña **Actions**.

### ¿Por qué PostgreSQL y Supabase?

- PostgreSQL tiene planes gratuitos sin vencimiento (Supabase, Neon). MySQL gratis casi no hay, y la base gratuita de Render vence a los 30 días.
- El esquema (`src/db/sql`) aprovecha PostgreSQL: `unaccent` para cruzar "Álgebra Lineal" con "ALGEBRA LINEAL", un `ENUM` para los días, índices parciales y RLS.
- Supabase da panel web, editor SQL y backups manuales. Si la pausa semanal molesta, **Neon** es una alternativa: sólo cambia `DATABASE_URL` y se crea con `python src/db/db.py --local`, porque `04_seguridad.sql` usa roles que sólo existen en Supabase.

---

## 4. Tests

```bash
python -m pytest                     # con SQLite (no necesita nada)
```

Para probar contra PostgreSQL con los scripts reales de `src/db/sql`, usá una base **de prueba**, porque se borra:

```bash
# Windows (PowerShell):  $env:TEST_DATABASE_URL="postgresql://postgres:clave@localhost:5432/rutas_test"
TEST_DATABASE_URL=postgresql://postgres:clave@localhost:5432/rutas_test python -m pytest
```

Cubren los scrapers (HTML y PDFs sintéticos de los dos formatos), la importación, el motor de rutas (correlativas, superposiciones, disponibilidad, anuales, límite de horas) y el flujo completo de la API.

---

## 5. Problemas frecuentes

**`AttributeError: module 'jwt' has no attribute 'encode'`.** Hay instalado un paquete `jwt` que no es PyJWT y lo pisa. Con el `venv` activado:
```bash
pip uninstall -y jwt python-jwt
pip install --force-reinstall PyJWT
```

**No conecta a Supabase (timeout o "Network is unreachable").** La conexión directa de Supabase usa IPv6, que muchas redes y Render no soportan. Usá la URI del **Session pooler** (puerto 5432).

**`Faltan tablas en la base`** al levantar la API: falta correr `python src/db/db.py`.

**Supabase dice que el proyecto está pausado.** Pasó una semana sin uso: en el panel tocá **Restore project**. Con la tarea de GitHub Actions activa no debería volver a pasar.

**`La oferta está vacía (¿cambió el formato del PDF?)`.** El lector no reconoció ninguna fila y, para no borrar lo cargado, no se modificó nada. Revisá `data/periodo.xlsx` y ajustá `leer_periodo.py`.

**`failed to connect to the docker API`.** Docker no es necesario: la base va en Supabase o, para probar, en SQLite.

---

Proyecto con fines educativos. Respetá las pausas configuradas para no sobrecargar el sitio de la universidad.
