/* Vistas de la cuenta: ingreso, registro, mis datos, configuración y ayuda. */

/* ============================================================ piezas compartidas */
const iniciales = (nombre) => nombre.split(/\s+/).slice(0, 2).map((p) => p[0]).join("").toUpperCase();
const avatar = (u, clase = "") => `<span class="avatar ${clase}">${u.foto
  ? `<img src="${esc(u.foto)}" alt="">` : `<span aria-hidden="true">${esc(iniciales(u.nombre))}</span>`}</span>`;

const TURNOS = [["manana", "Mañana"], ["tarde", "Tarde"], ["noche", "Noche"]];

/** Campos de horario y carga. Se usan en el registro, en Configuración y en Planificar. */
function camposPreferencias(p = {}) {
  // en la API, sin turnos o días elegidos significa "todos" (o noche, si trabaja)
  const turnos = p.turnos?.length ? p.turnos : p.trabaja ? ["noche"] : TURNOS.map(([k]) => k);
  const dias = p.dias?.length ? p.dias : [1, 2, 3, 4, 5, 6];
  const max = Math.min(p.max_materias || 3, 6);
  return `
    <label class="campo"><span>Materias por semestre: <output name="out-max">${max}</output></span>
      <input type="range" min="1" max="6" value="${max}" name="max"></label>
    <label class="interruptor"><input type="checkbox" name="trabaja" ${p.trabaja ? "checked" : ""}> Trabajo (noche y sábados)</label>
    <fieldset class="campo"><legend>Turnos</legend><div class="segmentado">${TURNOS.map(([k, t]) =>
      `<label><input type="checkbox" name="turno" value="${k}" ${turnos.includes(k) ? "checked" : ""}> ${t}</label>`).join("")}</div></fieldset>
    <fieldset class="campo"><legend>Días</legend><div class="segmentado">${DIAS_CORTOS.map((d, i) =>
      `<label><input type="checkbox" name="dia" value="${i + 1}" ${dias.includes(i + 1) ? "checked" : ""}> ${d}</label>`).join("")}</div></fieldset>`;
}
function montarPreferencias(form) {
  form.max.addEventListener("input", () => (form["out-max"].value = form.max.value));
  form.trabaja.addEventListener("change", () => {
    if (form.trabaja.checked) $$("[name=turno]", form).forEach((c) => (c.checked = c.value === "noche"));
  });
}
/** Lee los campos de arriba. Falla si no quedó ningún turno o día. */
function leerPreferencias(form) {
  const marcados = (n) => $$(`[name=${n}]:checked`, form).map((c) => c.value);
  const turnos = marcados("turno"), dias = marcados("dia").map(Number);
  if (!turnos.length || !dias.length) throw new Error("Elegí al menos un turno y un día");
  return { max_materias: +form.max.value, trabaja: form.trabaja.checked, turnos, dias };
}

const normalizar = (s) => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim();
/** Filtra los [data-nombre] de `lista` con lo que se escribe en `input`. */
function montarFiltro(input, lista) {
  input.addEventListener("input", () => {
    const q = normalizar(input.value);
    $$("[data-nombre]", lista).forEach((x) => x.classList.toggle("oculto", !normalizar(x.dataset.nombre).includes(q)));
    $$("[data-grupo]", lista).forEach((g) => g.classList.toggle("oculto", !$("[data-nombre]:not(.oculto)", g)));
  });
}

/** Ejecuta el envío de un formulario: bloquea el botón y muestra el error adentro del formulario. */
function alEnviar(form, accion) {
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const boton = $("[type=submit]", form), error = $(".error-form", form);
    boton.disabled = true;
    error.textContent = "";
    try { await accion(form); } catch (err) { error.textContent = err.message; }
    boton.disabled = false;
  });
}
const errorForm = `<p class="error-form" role="alert"></p>`;

/* ============================================================ ingreso y registro */
Vistas.ingresar = () => `
  <div class="acceso">
    <div class="acceso-texto"><h1>Armá tu camino hasta el título</h1>
      <p class="lead">Marcá lo que ya cursaste y te proponemos qué cursar cada semestre en la UNGS,
        según tus horarios y sin superposiciones.</p></div>
    <form class="tarjeta pad" id="form-ingresar">
      <h2>Ingresar</h2>
      <label class="campo"><span>Email</span><input type="email" name="email" autocomplete="username" required></label>
      <label class="campo"><span>Contraseña</span><input type="password" name="clave" autocomplete="current-password" required></label>
      ${errorForm}
      <button type="submit" class="btn primario ancho">Ingresar</button>
      <p class="suave centrado">¿No tenés cuenta? <a href="#/registro">Registrate</a></p>
    </form>
  </div>`;

Vistas.registro = (carreras) => {
  const conPlan = carreras.filter((c) => c.plan_cargado);
  return `
  <form class="registro" id="form-registro">
    <div class="cabecera"><div><h1>Crear cuenta</h1>
      <p class="suave">¿Ya tenés una? <a href="#/">Ingresá</a></p></div></div>
    <div class="dos-columnas">
      <div class="tarjeta pad"><h2>Tus datos</h2>
        <label class="campo"><span>Nombre y apellido</span><input name="nombre" autocomplete="name" maxlength="120" required></label>
        <label class="campo"><span>Email</span><input type="email" name="email" autocomplete="username" required></label>
        <label class="campo"><span>Contraseña (mínimo 8 caracteres)</span>
          <input type="password" name="clave" autocomplete="new-password" minlength="8" maxlength="128" required></label>
      </div>
      <div class="tarjeta pad"><h2>Tus horarios</h2>
        <p class="suave">Los usamos al armar tus caminos. Los podés cambiar cuando quieras.</p>
        ${camposPreferencias()}</div>
      <div class="tarjeta pad entera"><h2>Tu carrera o carreras</h2>
        ${conPlan.length ? `
          <input type="search" id="filtro-carreras" placeholder="Buscar carrera…" aria-label="Buscar carrera">
          <div class="opciones" id="opciones-carreras">${conPlan.map((c) => `
            <label data-nombre="${esc(c.nombre)}"><input type="checkbox" name="carrera" value="${esc(c.id)}"> <span>${esc(c.nombre)}</span></label>`).join("")}</div>`
          : `<div class="nota error">La API no tiene carreras cargadas. Mirá "Cargar datos" en maqueta/README.md.</div>`}
      </div>
    </div>
    ${errorForm}
    <button type="submit" class="btn primario" ${conPlan.length ? "" : "disabled"}>Crear cuenta y seguir</button>
  </form>`;
};

/* ============================================================ mi cuenta */
Vistas.cuenta = (u, avances) => `
  <div class="cabecera"><div><h1>Mi cuenta</h1></div></div>
  <div class="dos-columnas">
    <form class="tarjeta pad" id="form-datos"><h2>Mis datos</h2>
      <div class="foto">${avatar(u, "grande")}
        <div class="botones">
          <label class="btn chico">Cambiar foto<input type="file" id="foto" accept="image/*" class="solo-lector"></label>
          ${u.foto ? `<button type="button" class="btn chico" id="quitar-foto">Quitar</button>` : ""}</div></div>
      <label class="campo"><span>Nombre y apellido</span><input name="nombre" value="${esc(u.nombre)}" autocomplete="name" maxlength="120" required></label>
      <label class="campo"><span>Email</span><input type="email" name="email" value="${esc(u.email)}" autocomplete="email" required></label>
      ${errorForm}<button type="submit" class="btn primario">Guardar</button>
    </form>
    <div class="tarjeta pad"><h2>Mi avance</h2>
      ${avances.map((a) => `<div class="avance-carrera"><a href="#/avance/${esc(a.carrera_id)}"><b>${esc(a.carrera)}</b></a>
        ${barraAvance(a)}<p class="suave">${a.materias_aprobadas} de ${a.materias_totales} materias · ${a.porcentaje_materias}%</p></div>`).join("")}
      <div class="botones"><a class="btn chico" href="#/configuracion/materias">Informar materias</a>
        <a class="btn chico" href="#/configuracion/carreras">Mis carreras</a></div>
    </div>
    <form class="tarjeta pad" id="form-clave"><h2>Cambiar contraseña</h2>
      <input type="email" value="${esc(u.email)}" autocomplete="username" class="oculto" readonly>
      <label class="campo"><span>Contraseña actual</span><input type="password" name="actual" autocomplete="current-password" required></label>
      <label class="campo"><span>Contraseña nueva (mínimo 8 caracteres)</span>
        <input type="password" name="nueva" autocomplete="new-password" minlength="8" maxlength="128" required></label>
      ${errorForm}<button type="submit" class="btn primario">Cambiar contraseña</button>
    </form>
  </div>`;

/** Recorta la imagen a un cuadrado de 256 px: alcanza para el perfil y ocupa pocos KB. */
async function achicarFoto(archivo) {
  let img;
  try { img = await createImageBitmap(archivo); } catch (_) { throw new Error("No pudimos leer esa imagen. Probá con un JPG o PNG."); }
  const lado = Math.min(img.width, img.height), lienzo = document.createElement("canvas");
  lienzo.width = lienzo.height = 256;
  const ctx = lienzo.getContext("2d");
  ctx.fillStyle = "#fff";      // fondo para los PNG transparentes
  ctx.fillRect(0, 0, 256, 256);
  ctx.drawImage(img, (img.width - lado) / 2, (img.height - lado) / 2, lado, lado, 0, 0, 256, 256);
  return lienzo.toDataURL("image/jpeg", 0.85);
}

/* ============================================================ configuración */
const SECCIONES_CONFIG = [["materias", "Materias cursadas"], ["carreras", "Mis carreras"], ["horarios", "Horarios"]];

Vistas.configuracion = (seccion, cuerpo) => `
  <div class="cabecera"><div><h1>Configuración</h1></div></div>
  <div class="pestanas">${SECCIONES_CONFIG.map(([k, t]) =>
    `<a href="#/configuracion/${k}" ${k === seccion ? 'aria-current="page"' : ""}>${t}</a>`).join("")}</div>
  ${cuerpo}`;

/** Lista para tildar, agrupada por el semestre que sugiere la UNGS. */
Vistas.configMaterias = (carreras, det, cursadas) => {
  const grupos = new Map();
  det.plan_estudios.forEach((m) => {
    const s = m.itinerario_semestre ?? 99;
    (grupos.get(s) || grupos.set(s, []).get(s)).push(m);
  });
  return `
  <p class="suave parrafo">Tildá las materias que ya regularizaste o aprobaste. Se guarda solo, y también se marcan las correlativas.</p>
  <div class="filtros">${selectorCarrera(carreras, det.id)}
    <label class="campo"><span>Materia</span><input type="search" id="filtro-materias" placeholder="Buscar…"></label></div>
  <p class="contador"><b class="num">${cursadas.size}</b> de ${det.plan_estudios.length} materias cursadas ·
    <a href="#/avance/${esc(det.id)}">ver en el árbol</a> · <a href="#/planificar/${esc(det.id)}">planificar</a></p>
  <div class="grupos-materias" id="lista-materias">${[...grupos].sort((a, b) => a[0] - b[0]).map(([s, lista]) => `
    <fieldset class="tarjeta pad opciones-grupo" data-grupo><legend>${s === 99 ? "Otras materias" : `Semestre ${s}`}</legend>
      ${lista.map((m) => `<label data-nombre="${esc(m.nombre)}"><input type="checkbox" value="${esc(m.id)}" ${cursadas.has(m.id) ? "checked" : ""}>
        <span>${esc(m.nombre)}</span></label>`).join("")}</fieldset>`).join("")}</div>`;
};

Vistas.configCarreras = (mias, otras) => `
  <div class="tarjeta pad angosta"><h2>Mis carreras</h2>
    <ul class="lista-carreras">${mias.map((c) => `<li><a href="#/carrera/${esc(c.id)}">${esc(c.nombre)}</a>
      ${mias.length > 1 ? `<button type="button" class="btn chico" data-quitar="${esc(c.id)}" aria-label="Quitar ${esc(c.nombre)}">Quitar</button>` : ""}</li>`).join("")}</ul>
    ${otras.length ? `<form id="form-carrera" class="agregar">
      <label class="campo"><span>Agregar otra carrera</span><select name="carrera" required><option value="">Elegí una…</option>
        ${otras.map((c) => `<option value="${esc(c.id)}">${esc(c.nombre)}</option>`).join("")}</select></label>
      <button type="submit" class="btn primario">Agregar</button>${errorForm}</form>` : ""}
    <p class="tenue">Las materias que comparten el mismo nombre en dos carreras se informan una sola vez.</p>
  </div>`;

Vistas.configHorarios = (u) => `
  <form class="tarjeta pad angosta" id="form-horarios"><h2>Mis horarios</h2>
    <p class="suave parrafo">Planificar arranca con estos valores.</p>
    ${camposPreferencias(u.preferencias)}
    ${errorForm}<button type="submit" class="btn primario">Guardar</button></form>`;

/* ============================================================ ayuda */
const AYUDA = [
  ["¿Qué materias marco como cursadas?", `Las que regularizaste (4 o más, aunque te falte el final) y las aprobadas. Con la correlativa
    regularizada ya podés cursar la siguiente. Se marcan en <a href="#/configuracion/materias">Configuración</a> o en el árbol de <a href="#/avance">Mi avance</a>.`],
  ["¿Cómo agrego otra carrera?", `En <a href="#/configuracion/carreras">Configuración › Mis carreras</a>. Después la elegís en el selector de cada pantalla.`],
  ["¿Cómo armo mi plan?", `Entrá en <a href="#/planificar">Planificar</a>, ajustá turnos, días y cantidad de materias, y tocá "Armar caminos".
    Podés comparar los caminos y descargarlos en Excel.`],
  ["¿Por qué una materia anual no aparece este semestre?", `La inscripción a las anuales abre solo en el 1° semestre. Por ejemplo, el Taller de Tesina de Sistemas:
    se empieza en el 1° semestre, los jueves a la noche, y sigue en el 2°.`],
  ["¿Qué quiere decir \"Horario estimado\"?", `La UNGS publica la oferta de un semestre por vez. Para los que siguen usamos esos mismos horarios como referencia,
    y pueden cambiar.`],
  ["¿Por qué hay materias sin ubicar?", `Porque ninguna comisión entra en tus turnos y días. Probá sumar un turno, un día o los sábados.`],
  ["Me olvidé la contraseña", `Todavía no se puede recuperar por email. Si tenés la sesión abierta podés cambiarla en <a href="#/cuenta">Mi cuenta</a>, con la contraseña actual.`],
];
Vistas.ayuda = () => `
  <div class="cabecera"><div><h1>Ayuda</h1></div></div>
  <div class="ayuda">${AYUDA.map(([p, r]) => `<details class="tarjeta"><summary>${p}</summary><p>${r}</p></details>`).join("")}</div>
  <p class="tenue" style="margin-top:16px">Proyecto académico, no oficial. Para inscribirte, confirmá siempre los horarios en
    <a href="https://www.ungs.edu.ar" target="_blank" rel="noopener">ungs.edu.ar</a>.</p>`;
