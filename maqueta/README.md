# Front

Web de Rutas de Cursada, hecha con HTML, CSS y JavaScript sin dependencias ni build. Toda la información sale de la
API (`src/api`).

## Cómo usarla

1. Instalar las dependencias (`pip install -r requirements.txt`).
2. **Cargar datos.** La API lee los JSON de `src/data`. Se generan con el scraping, o se pueden copiar los de ejemplo
   (Lic. en Sistemas, Tecnicatura en Informática y la oferta del 2° semestre 2026). Ojo: la copia pisa los que ya tengas.

   ```bash
   mkdir -p src/data
   cp maqueta/datos/fuente/*.json src/data/
   ```

3. Levantar la API:

   ```bash
   cd src
   uvicorn api.main:app --reload
   ```

4. Abrir `maqueta/index.html` con doble clic.

Si la API corre en otra dirección, cambiar `API_BASE` en `js/datos.js`.

## Pantallas

| Ruta | Qué muestra | API |
|---|---|---|
| `#/` | Carreras agrupadas por tipo, con buscador | `GET /carreras` |
| `#/carrera/{id}` | Resumen, plan con correlativas e itinerarios | `GET /carreras/{id}` |
| `#/avance/{id}` | Árbol de correlativas: clic para marcar lo cursado, % de avance y lo que se puede cursar | `GET /carreras/{id}/correlativas` |
| `#/planificar/{id}` | Preferencias, caminos por semestre con grilla semanal y descarga del Excel | `POST /carreras/{id}/planificar` y `/planificar/excel` |
| `#/oferta/{id}` | Comisiones del período, filtrables por materia, día y turno | `GET /carreras/{id}/oferta` |
| `#/aulas` | Aulas de la oferta y sus materias. Vacía si el PDF no trae aulas | `GET /aulas` |
| `#/perfil` | Avance y materias cursadas | |

- **Cursada** quiere decir regularizada o aprobada: para cursar la siguiente alcanza con tener la correlativa
  regularizada.
- Lo que marcás se guarda en el navegador, porque la API todavía no tiene login. Se manda en cada pedido de
  planificación.

## Datos de ejemplo

```
maqueta/datos/
├── fuente/       # JSON con el formato exacto de los scripts (lo que se copia a src/data)
├── api/          # respuestas de la API de ejemplo, como referencia (la web no las usa)
├── datos.js      # lo mismo en un solo archivo (la web no lo usa)
└── generar.py    # regenera todo lo anterior y los Excel de ejemplo
```

Para regenerarlos: `python maqueta/datos/generar.py`

- Los planes se relevaron el 22/12/2026 de https://www.ungs.edu.ar/category/estudiar-en-la-ungs/carreras.
- La oferta sale de [Oferta-Academica-2-2026-v03.pdf](https://www.ungs.edu.ar/wp-content/uploads/2026/07/Oferta-Academica-2-2026-v03.pdf).
  Los horarios se leyeron del PDF de forma automática: conviene contrastarlos antes de tomarlos como definitivos.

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

## Excel de ejemplo

Están en `ejemplos-excel/`, generados con el exportador de la API y los datos reales:

| Archivo | Perfil |
|---|---|
| `01 Ingresante Sistemas - todos los turnos.xlsx` | Sin materias aprobadas, 4 por semestre, cualquier turno |
| `02 Ingresante Sistemas - trabaja (noche y sabados).xlsx` | Sin materias aprobadas, 3 por semestre, noche y sábados |
| `03 Sistemas mitad de carrera - turno manana.xlsx` | 2° año aprobado, solo mañana: muestra las materias que no se pueden ubicar |
| `04 Sistemas ultimo tramo - trabaja.xlsx` | Últimas 10 materias, noche y sábados |
| `05 Tecnicatura en Informatica - tarde y noche.xlsx` | Tecnicatura con el 1° año aprobado |
