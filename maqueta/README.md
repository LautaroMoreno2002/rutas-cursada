# Front

Web de Rutas de Cursada, hecha con HTML, CSS y JavaScript sin dependencias ni build. Toda la información sale de la
API (`src/api`), que también entrega estos archivos: web y API tienen la misma dirección.

## Cómo usarla

Desde la raíz del repo:

1. Instalar las dependencias (la primera vez):

   ```bash
   python -m pip install -r requirements.txt
   ```

2. Levantar todo y abrir la web en http://localhost:8000. Dejar esa terminal abierta:

   ```bash
   python iniciar.py
   ```

3. Crear una cuenta.

Para publicarla en internet, ver [`DESPLIEGUE.md`](../DESPLIEGUE.md).

## Cargar datos

Los datos de la UNGS ya vienen en `src/data`: 31 carreras y la oferta del 2° semestre 2026. Para actualizarlos, ver
"Scraping desde la API" en el [README principal](../README.md).

## Pantallas

Sin sesión solo se ven el ingreso, el registro y la recuperación de la contraseña.

| Ruta | Qué muestra |
|---|---|
| `#/` | Mis carreras y todas las demás, con buscador |
| `#/registro` | Crear cuenta: datos, carreras y horarios |
| `#/olvide` | Recuperar la contraseña con un código |
| `#/carrera/{id}` | Resumen, plan con correlativas e itinerarios |
| `#/avance/{id}` | Árbol de correlativas: clic para marcar lo cursado, % de avance y lo que se puede cursar |
| `#/notas/{id}` | Regularizadas y aprobadas, notas, promedio, finales pendientes y vencimientos |
| `#/planificar/{id}` | Caminos por semestre con grilla semanal y descarga del Excel |
| `#/rutas/{id}/{ruta}` | Mis rutas: las guardadas y las propias, cuál es la elegida, y mover, sacar o agregar materias |
| `#/oferta/{id}` | Comisiones del período, filtrables por materia, día y turno |
| `#/aulas` | Aulas de la oferta. Vacía si el PDF no trae aulas |
| `#/cuenta` | Datos, foto, avance y contraseña |
| `#/configuracion/{materias,carreras,horarios}` | Informar materias cursadas (de a una, por semestre o todas), agregar o quitar carreras, cambiar horarios y preferencias |
| `#/ayuda` | Preguntas frecuentes |

- **Cursada** quiere decir regularizada o aprobada: para cursar la siguiente alcanza con tener la correlativa
  regularizada.
- **Guardar cambios**: lo que se edita (avance, notas, rutas, cuenta y configuración) queda en la pantalla hasta tocar ese
  botón, en la barra de abajo. Recién ahí va a la base de datos. Si se intenta salir sin guardar, pregunta antes.
- En el navegador queda solo la sesión.

## Código

| Archivo | Qué tiene |
|---|---|
| `js/tema.js` | Tema claro u oscuro: sigue al sistema hasta que se elige uno |
| `js/datos.js` | Llamadas a la API y token de la sesión |
| `js/vistas.js` | HTML de carreras, avance, planificar, oferta y aulas |
| `js/cuenta.js` | HTML de ingreso, registro, cuenta, configuración y ayuda |
| `js/edicion.js` | Barra "Guardar cambios" y aviso al salir sin guardar |
| `js/app.js` | Navegación, sesión y eventos |

Los logos de `img/` son los de [ungs.edu.ar](https://www.ungs.edu.ar). Las animaciones están al final de `css/estilos.css`,
y se apagan solas si el sistema tiene activado "reducir movimiento".

## Excel de ejemplo

Están en `ejemplos-excel/`, generados con la API y los datos reales:

| Archivo | Perfil |
|---|---|
| `01 Ingresante Sistemas - todos los turnos.xlsx` | Sin materias cursadas, 4 por semestre, cualquier turno |
| `02 Ingresante Sistemas - trabaja (noche y sabados).xlsx` | Sin materias cursadas, 3 por semestre, noche y sábados |
| `03 Sistemas mitad de carrera - turno manana.xlsx` | 2° año cursado, solo mañana: muestra las materias que no se pueden ubicar |
| `04 Sistemas ultimo tramo - trabaja.xlsx` | Últimas 10 materias, noche y sábados |
| `05 Tecnicatura en Informatica - tarde y noche.xlsx` | Tecnicatura con el 1° año cursado |
