# Maqueta del front

Maqueta navegable de la web de Rutas de Cursada, hecha con HTML, CSS y JavaScript sin dependencias ni build.
Usa **datos reales de la UNGS** y caminos calculados por la API de la rama `feature/api-fastapi`.

## Cómo abrirla

Doble clic en `maqueta/index.html`. No necesita servidor: los datos vienen en `datos/datos.js`.

Si preferís servirla (por ejemplo, para probar la descarga de los Excel):

```bash
python -m http.server 8080        # desde la raíz del repo
# http://localhost:8080/maqueta/
```

## Pantallas

| Ruta | Qué muestra |
|---|---|
| `#/` | Las 31 carreras de la UNGS agrupadas por tipo, con buscador (sin acentos ni mayúsculas) |
| `#/carrera/{id}` | Resumen, plan de estudios con correlativas e itinerarios sugeridos. Las carreras sin plan cargado muestran un aviso |
| `#/avance/{id}` | Árbol de correlativas: clic para aprobar (marca también las correlativas), hover para ver qué habilita y qué destraba, % de avance y lo que se puede cursar ahora |
| `#/planificar/{id}` | Preferencias y caminos: línea de tiempo, un bloque por semestre con su grilla semanal, la tabla Cursar/Disp como en el Excel y la descarga del `.xlsx` |
| `#/oferta/{id}` | Comisiones del 2° semestre 2026, filtrables por materia, día y turno |
| `#/aulas` | Formulario de opinión de aulas. La oferta publicada todavía no trae aulas |
| `#/perfil` | Historia académica con notas y promedio |

Lo aprobado y las notas se guardan en el navegador, para que la maqueta se sienta real. Los botones que guardarían
en la API (opinar, armar caminos con cualquier combinación) muestran un aviso.

## Datos

```
maqueta/datos/
├── fuente/                         # datos con el formato EXACTO que generan los scripts
│   ├── carreras_ungs.py            # listado real de carreras + plan e itinerario de la Tecnicatura en Informática
│   ├── oferta_s2_2026.py           # oferta real del 2° semestre 2026 (comisiones, días, horarios)
│   ├── carreras.json               # salida de extractor-carreras.py
│   ├── periodo_con_materias.json   # salida de leer-periodo.py
│   └── periodo_meta.json
├── api/                            # respuestas de la API (lo que consume el front)
├── datos.js                        # todo api/ en un solo archivo, para abrir sin servidor
└── generar.py                      # regenera todo lo anterior y los Excel de ejemplo
```

- **Carreras:** listado de https://www.ungs.edu.ar/category/estudiar-en-la-ungs/carreras. Hay planes completos de la
  Lic. en Sistemas y de la Tecnicatura en Informática, relevados el 22/12/2026.
- **Oferta:** [Oferta-Academica-2-2026-v03.pdf](https://www.ungs.edu.ar/wp-content/uploads/2026/07/Oferta-Academica-2-2026-v03.pdf).
  Los horarios se leyeron del PDF de forma automática: conviene contrastarlos antes de tomarlos como definitivos.
- `carreras.json` y `periodo_con_materias.json` se generan pasando los datos por los propios scripts
  (`extractor-carreras.py` y `leer-periodo.py`), así que tienen su formato exacto y sirven para probar la API.

Para regenerar todo hace falta una copia de la rama de la API:

```bash
git worktree add ../rutas-api feature/api-fastapi
python maqueta/datos/generar.py ../rutas-api
```

## Lo que muestran los datos reales

- Las materias de 4° y 5° año de Sistemas se dictan **solo de noche**. Por eso el perfil "solo a la mañana" no puede
  terminar la carrera: lo muestra el escenario 03.
- Proyecto Profesional II (martes y viernes) y Bases de Datos II (martes y jueves) se superponen los martes en el
  S2/2026. El planificador no las pone juntas.
- El **Taller de Tesina** no se dicta en el 2° semestre, y el **Laboratorio Interdisciplinario** aparece en variantes
  por tema ("Laboratorio Interdisciplinario: Capacidades Emprendedoras"…). La API todavía no las asocia a la materia
  del plan, así que figuran "a confirmar".
- En la Tecnicatura (plan 2025) varias materias se llaman distinto que en la oferta ("Organización del Computador" vs
  "Organización del Computador I"), y el propio itinerario de la web usa el nombre viejo. Esas materias quedan sin
  horario. Hay que decidir si se resuelve con alias.

## Conectar con la API

Todas las vistas piden los datos a `js/datos.js`. Para usar la API real:

```js
const USAR_API = true;
const API_BASE = "http://localhost:8000";
```

Cada función ya apunta al endpoint correspondiente (`/carreras`, `/carreras/{id}`, `/carreras/{id}/correlativas`,
`/carreras/{id}/oferta`, `POST /carreras/{id}/planificar`). La API ya tiene CORS habilitado.

## Excel de ejemplo

Están en `ejemplos-excel/`, generados con el exportador de la API y los datos reales:

| Archivo | Perfil |
|---|---|
| `01 Ingresante Sistemas - todos los turnos.xlsx` | Sin materias aprobadas, 4 por semestre, cualquier turno |
| `02 Ingresante Sistemas - trabaja (noche y sabados).xlsx` | Sin materias aprobadas, 3 por semestre, noche y sábados |
| `03 Sistemas mitad de carrera - turno manana.xlsx` | 2° año aprobado, solo mañana: muestra las materias que no se pueden ubicar |
| `04 Sistemas ultimo tramo - trabaja.xlsx` | Últimas 10 materias, noche y sábados |
| `05 Tecnicatura en Informatica - tarde y noche.xlsx` | Tecnicatura con el 1° año aprobado |
