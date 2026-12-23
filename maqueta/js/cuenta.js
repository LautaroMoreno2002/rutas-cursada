/* Vistas de la cuenta: ingreso, registro, mis datos, configuración y ayuda. */

/* ============================================================ piezas compartidas */
const iniciales = (nombre) => nombre.split(/\s+/).slice(0, 2).map((p) => p[0]).join("").toUpperCase();
const avatar = (u, clase = "") => `<span class="avatar ${clase}">${u.foto
  ? `<img src="${esc(u.foto)}" alt="">` : `<span aria-hidden="true">${esc(iniciales(u.nombre))}</span>`}</span>`;

const TURNOS = [["manana", "Mañana"], ["tarde", "Tarde"], ["noche", "Noche"]];

const FRANJA_TURNO = { manana: ["07:00", "13:00"], tarde: ["13:00", "18:00"], noche: ["18:00", "23:00"] };
const PRIORIDADES = [["anuales", "Anuales primero (recomendado)"], ["semestrales", "Semestrales primero"], ["ninguna", "Sin distinguir"]];

/** Horas de a 30 minutos, más la que ya estaba elegida si cae en el medio. */
const horasDelDia = Array.from({ length: 33 }, (_, i) => `${String(7 + (i >> 1)).padStart(2, "0")}:${i % 2 ? "30" : "00"}`);
const selectorHora = (elegida, nombre) => `<select aria-label="${nombre}">${[...new Set([...horasDelDia, elegida])].sort()
  .map((h) => `<option ${h === elegida ? "selected" : ""}>${esc(h)}</option>`).join("")}</select>`;
const filaFranja = (desde = "18:00", hasta = "22:00") => `<span class="franja">
  ${selectorHora(desde, "Desde")} a ${selectorHora(hasta, "Hasta")}
  <button type="button" class="btn-mini" data-sacar aria-label="Sacar este horario">✕</button></span>`;
const filasFranjas = (franjas) => DIAS_CORTOS.map((d, i) => {
  const suyas = franjas.filter((f) => f.dia === i + 1);
  return `<div class="dia-franjas" data-dia="${i + 1}"><b>${d}</b>
    <div>${suyas.map((f) => filaFranja(f.desde, f.hasta)).join("")}<span class="tenue sin-franjas">No curso</span></div>
    <button type="button" class="btn-mini" data-sumar aria-label="Agregar un horario el ${d}">+</button></div>`;
}).join("");
/** Los turnos y días elegidos, como horarios: es el punto de partida para ajustarlos. */
function franjasDeTurnos(turnos, dias) {
  const juntas = [];
  TURNOS.filter(([k]) => turnos.includes(k)).forEach(([k]) => {
    const [desde, hasta] = FRANJA_TURNO[k], ultima = juntas.at(-1);
    if (ultima?.hasta === desde) ultima.hasta = hasta; else juntas.push({ desde, hasta });
  });
  return dias.flatMap((dia) => (dia === 6 ? [{ desde: "07:00", hasta: "23:00" }] : juntas).map((f) => ({ dia, ...f })));
}

const nombrePeriodo = ({ anio, semestre }) => `${semestre}° semestre ${anio}`;
/** Fechas para recibirse: desde que se empieza (o desde el período vigente, si es antes) y hasta 12 años después de este. */
function opcionesMeta(inicio, periodo, elegida) {
  const n = (s) => s.anio * 2 + s.semestre, fechas = [];
  for (let s = n(inicio) < n(periodo) ? inicio : periodo; n(s) < n(periodo) + 24; s = semestreSiguiente(s)) fechas.push(s);
  return `<option value="">Lo antes posible</option>${fechas.map((f) => { const v = `${f.anio}-${f.semestre}`;
    return `<option value="${v}" ${v === elegida ? "selected" : ""}>${nombrePeriodo(f)}</option>`; }).join("")}`;
}

/** Campos de horario y carga. Se usan en el registro, en Configuración y en Planificar.
 *  Con `periodo`, el vigente, se suman los que ajustan el camino: horas, prioridad y fecha para recibirse. */
function camposPreferencias(p = {}, periodo = null) {
  // en la API, sin turnos o días elegidos significa "todos" (o noche, si trabaja)
  const turnos = p.turnos?.length ? p.turnos : p.trabaja ? ["noche"] : TURNOS.map(([k]) => k);
  const dias = p.dias?.length ? p.dias : [1, 2, 3, 4, 5, 6];
  const max = p.max_materias || 3, franjas = p.horarios || [], exacto = franjas.length > 0;
  const opcion = (v, t, elegida) => `<option value="${v}" ${elegida ? "selected" : ""}>${t}</option>`;
  return `
    <div>
    ${periodo ? `<label class="campo"><span>Quiero terminar, como mucho, en</span><select name="meta">${
      opcionesMeta(p.inicio_anio ? { anio: p.inicio_anio, semestre: p.inicio_semestre } : periodo, periodo, p.terminar_anio && `${p.terminar_anio}-${p.terminar_semestre || 2}`)}</select></label>` : ""}
    <label class="campo"><span>Materias por semestre: <output name="out-max">${max}</output></span>
      <input type="range" min="1" max="8" value="${max}" name="max"></label>
    ${periodo ? `<label class="campo"><span>Máximo de horas por semana</span>
        <input type="number" name="horas" min="1" max="60" step="1" placeholder="Sin máximo" value="${p.max_horas_semanales ?? ""}"></label>
      <label class="campo"><span>Prioridad</span><select name="prioridad">${PRIORIDADES.map(([k, t]) =>
        opcion(k, t, k === (p.prioridad || "anuales"))).join("")}</select></label>` : ""}
    </div><div>
    <fieldset class="campo"><legend>Cuándo puedo cursar</legend><div class="segmentado">
      <label><input type="radio" name="modo" value="turnos" ${exacto ? "" : "checked"}> Por turno</label>
      <label><input type="radio" name="modo" value="horarios" ${exacto ? "checked" : ""}> Por día y hora</label></div></fieldset>
    <div data-modo="horarios" class="campo franjas ${exacto ? "" : "oculto"}">${filasFranjas(franjas)}</div>
    <div data-modo="turnos" class="${exacto ? "oculto" : ""}">
    <label class="interruptor"><input type="checkbox" name="trabaja" ${p.trabaja ? "checked" : ""}> Trabajo (noche y sábados)</label>
    <fieldset class="campo"><legend>Turnos</legend><div class="segmentado">${TURNOS.map(([k, t]) =>
      `<label><input type="checkbox" name="turno" value="${k}" ${turnos.includes(k) ? "checked" : ""}> ${t}</label>`).join("")}</div></fieldset>
    <fieldset class="campo"><legend>Días</legend><div class="segmentado">${DIAS_CORTOS.map((d, i) =>
      `<label><input type="checkbox" name="dia" value="${i + 1}" ${dias.includes(i + 1) ? "checked" : ""}> ${d}</label>`).join("")}</div></fieldset>
    </div></div>`;
}
const marcados = (form, n) => $$(`[name=${n}]:checked`, form).map((c) => c.value);
function montarPreferencias(form) {
  const franjas = $(".franjas", form);
  $$("[name=modo]", form).forEach((r) => r.addEventListener("change", () => {
    if (r.value === "horarios" && !$(".franja", franjas))
      franjas.innerHTML = filasFranjas(franjasDeTurnos(marcados(form, "turno"), marcados(form, "dia").map(Number)));
    $$("[data-modo]", form).forEach((x) => x.classList.toggle("oculto", x.dataset.modo !== r.value));
  }));
  franjas.addEventListener("click", (e) => {
    if (e.target.closest("[data-sacar]")) e.target.closest(".franja").remove();
    if (e.target.closest("[data-sumar]")) $(".sin-franjas", e.target.closest(".dia-franjas")).insertAdjacentHTML("beforebegin", filaFranja());
  });
  form.max.addEventListener("input", () => (form["out-max"].value = form.max.value));
  form.trabaja.addEventListener("change", () => {
    if (form.trabaja.checked) $$("[name=turno]", form).forEach((c) => (c.checked = c.value === "noche"));
  });
}
/** Lee los campos de arriba. Falla si no quedó ningún turno, día u horario. */
function leerPreferencias(form) {
  const turnos = marcados(form, "turno"), dias = marcados(form, "dia").map(Number), exacto = form.modo.value === "horarios";
  const res = { max_materias: +form.max.value, trabaja: form.trabaja.checked, turnos, dias, horarios: [] };
  if (exacto) {
    $$(".franja", form).forEach((f) => {
      const [desde, hasta] = $$("select", f).map((i) => i.value), fila = f.closest(".dia-franjas");
      if (desde >= hasta) throw new Error(`Revisá el horario del ${$("b", fila).textContent}: tiene que terminar después de empezar`);
      res.horarios.push({ dia: +fila.dataset.dia, desde, hasta });
    });
    if (!res.horarios.length) throw new Error("Cargá al menos un horario");
  } else if (!turnos.length || !dias.length) throw new Error("Elegí al menos un turno y un día");
  if (form.meta) {
    const [anio, semestre] = form.meta.value.split("-").map(Number);
    Object.assign(res, { prioridad: form.prioridad.value, max_horas_semanales: +form.horas.value || null,
      terminar_anio: anio || null, terminar_semestre: semestre || null });
  }
  return res;
}

/** Semestre y año en que se empieza. Puede ser anterior al período vigente: los horarios son siempre los de ese. */
const camposInicio = ({ anio, semestre }) => `
  <fieldset class="campo"><legend>Empiezo en</legend><div class="dos-campos">
    <select name="inicio_semestre" aria-label="Semestre">${[1, 2].map((s) =>
      `<option value="${s}" ${s === semestre ? "selected" : ""}>${s}° semestre</option>`).join("")}</select>
    <input type="number" name="inicio_anio" aria-label="Año" min="2000" max="${anio + 10}" step="1" value="${anio}" required></div></fieldset>`;
function leerInicio(form, periodo) {
  const anio = +form.inicio_anio.value, semestre = +form.inicio_semestre.value;
  return { inicio_anio: anio, inicio_semestre: semestre, desde_antes: anio * 2 + semestre < periodo.anio * 2 + periodo.semestre };
}
/** Si cambia el inicio, cambian las fechas posibles para recibirse. */
function montarInicio(form, periodo) {
  const alCambiar = () => form.inicio_anio.checkValidity() && (form.meta.innerHTML =
    opcionesMeta({ anio: +form.inicio_anio.value, semestre: +form.inicio_semestre.value }, periodo, form.meta.value));
  [form.inicio_anio, form.inicio_semestre].forEach((x) => x.addEventListener("input", alCambiar));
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
const pantallaAcceso = (formulario) => `
  <div class="acceso">
    <div class="acceso-texto"><img src="img/ungs-logo-blanco.svg" alt="Universidad Nacional de General Sarmiento"><h1>Armá tu camino hasta el título</h1>
      <p class="lead">Marcá lo que ya cursaste y te proponemos qué cursar cada semestre en la UNGS,
        según tus horarios y sin superposiciones.</p></div>
    ${formulario}
  </div>`;

Vistas.ingresar = () => pantallaAcceso(`
    <form class="tarjeta pad" id="form-ingresar">
      <h2>Ingresar</h2>
      <label class="campo"><span>Email</span><input type="email" name="email" autocomplete="username" required></label>
      <label class="campo"><span>Contraseña</span><input type="password" name="clave" autocomplete="current-password" required></label>
      ${errorForm}
      <button type="submit" class="btn primario ancho">Ingresar</button>
      <p class="suave centrado"><a href="#/olvide">Olvidé mi contraseña</a></p>
      <p class="suave centrado">¿No tenés cuenta? <a href="#/registro">Registrate</a></p>
    </form>`);

/** Dos pasos: pedir el código y, con el email ya cargado, elegir la contraseña nueva. */
Vistas.olvide = () => pantallaAcceso(`
    <form class="tarjeta pad" id="form-olvide">
      <h2>Recuperar la contraseña</h2>
      <p class="suave parrafo">Te mandamos un código para elegir una nueva.</p>
      <label class="campo"><span>Email de tu cuenta</span><input type="email" name="email" autocomplete="username" required></label>
      ${errorForm}
      <button type="submit" class="btn primario ancho">Enviar código</button>
      <p class="suave centrado"><a href="#/">Volver a ingresar</a></p>
    </form>`);
Vistas.restablecer = (email, porEmail) => pantallaAcceso(`
    <form class="tarjeta pad" id="form-restablecer">
      <h2>Elegí tu contraseña nueva</h2>
      <p class="suave parrafo">${porEmail
        ? `Si <b>${esc(email)}</b> tiene una cuenta, le llega un código que sirve por 15 minutos.
          ¿No aparece? Revisá el correo no deseado o, después de un minuto, pedí otro (hasta 5 por día).`
        : "Falta configurar el envío de emails: si la cuenta existe, el código aparece en la terminal donde se levantó la API."}</p>
      <input type="email" value="${esc(email)}" autocomplete="username" class="oculto" readonly>
      <label class="campo"><span>Código</span><input name="codigo" autocomplete="one-time-code" placeholder="ABCD-2345" maxlength="20" required></label>
      <label class="campo"><span>Contraseña nueva (mínimo 8 caracteres)</span>
        <input type="password" name="nueva" autocomplete="new-password" minlength="8" maxlength="128" required></label>
      ${errorForm}
      <button type="submit" class="btn primario ancho">Cambiar contraseña</button>
      <p class="suave centrado"><button type="button" class="enlace" id="otro-codigo">Pedir otro código</button></p>
    </form>`);

/** Ingresó con la contraseña temporal que le dio quien administra: antes de seguir, elige la suya. */
Vistas.claveNueva = (u) => pantallaAcceso(`
    <form class="tarjeta pad" id="form-clave-nueva">
      <h2>Elegí tu contraseña</h2>
      <p class="suave parrafo">Hola, ${esc(u.nombre)}. La que usaste es temporal: elegí una que solo sepas vos.</p>
      <input type="email" value="${esc(u.email)}" autocomplete="username" class="oculto" readonly>
      <label class="campo"><span>Contraseña nueva (mínimo 8 caracteres)</span>
        <input type="password" name="nueva" autocomplete="new-password" minlength="8" maxlength="128" required></label>
      ${errorForm}
      <button type="submit" class="btn primario ancho">Guardar y continuar</button>
      <p class="suave centrado"><button type="button" class="enlace" id="salir-clave">Cerrar sesión</button></p>
    </form>`);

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
/** Se guarda desde la barra de abajo. Un botón oculto alcanza para que también funcione la tecla Enter. */
const guardarConEnter = `<button type="submit" class="oculto">Guardar</button>`;

Vistas.cuenta = (u, avances) => `
  <div class="cabecera"><div><h1>Mi cuenta</h1></div></div>
  <div class="dos-columnas">
    <form class="tarjeta pad" id="form-datos"><h2>Mis datos</h2>
      <div class="foto">${avatar(u, "grande")}
        <div class="botones">
          <label class="btn chico">Cambiar foto<input type="file" id="foto" accept="image/*" class="solo-lector"></label>
          <button type="button" class="btn chico ${u.foto ? "" : "oculto"}" id="quitar-foto">Quitar</button></div></div>
      <label class="campo"><span>Nombre y apellido</span><input name="nombre" value="${esc(u.nombre)}" autocomplete="name" maxlength="120" required></label>
      <label class="campo"><span>Email</span><input type="email" name="email" value="${esc(u.email)}" autocomplete="email" required></label>
      ${guardarConEnter}
    </form>
    <div class="tarjeta pad"><h2>Mi avance</h2>
      ${avances.map((a) => `<div class="avance-carrera"><a href="#/avance/${esc(a.carrera_id)}"><b>${esc(a.carrera)}</b></a>
        ${barraAvance(a)}<p class="suave">${a.materias_aprobadas} de ${a.materias_totales} materias · ${a.porcentaje_materias}%<br>
          ${a.promedio === null ? "Sin notas cargadas" : `Promedio ${a.promedio.toLocaleString("es-AR")}`} · ${a.finales_pendientes} ${a.finales_pendientes === 1 ? "final pendiente" : "finales pendientes"} ·
          <a href="#/notas/${esc(a.carrera_id)}">ver notas</a></p></div>`).join("")}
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

/* ============================================================ notas y finales */
Vistas.resumenNotas = (a) => [
  [a.promedio === null ? "—" : a.promedio.toLocaleString("es-AR"), a.con_nota ? `Promedio de ${a.con_nota} con nota` : "Promedio (cargá tus notas)"],
  [a.aprobadas, "Aprobadas"], [a.finales_pendientes, "Finales pendientes"], [a.materias_totales - a.materias_aprobadas, "Me falta cursar"],
].map(([n, t]) => `<div class="tarjeta dato"><b class="num">${n}</b><span>${t}</span></div>`).join("");

/** Cuándo vence una regularizada, contando `anios` desde el semestre en que se cursó. */
function chipVence(m, anios, periodo) {
  if (m.estado !== "regular" || !anios) return "";
  if (!m.anio) return `<span class="tenue">Falta cuándo la cursaste</span>`;
  const n = (x) => x.anio * 2 + x.semestre, faltan = n({ anio: m.anio + anios, semestre: m.semestre }) - n(periodo);
  const cuando = `${m.semestre}° sem. ${m.anio + anios}`;
  return faltan < 0 ? `<span class="chip error">Venció: ${cuando}</span>`
    : `<span class="chip ${faltan <= 1 ? "alerta" : ""}">Vence: ${cuando}</span>`;
}

Vistas.notas = (carreras, det, u, periodo, avance) => {
  const mias = det.plan_estudios.filter((m) => esCursada(u.materias[m.id])), anios = u.anios_regularidad || 0;
  const semestres = [];
  for (let a = periodo.anio; a >= periodo.anio - 15; a--) for (const s of [2, 1]) if (a < periodo.anio || s <= periodo.semestre) semestres.push([a, s]);
  const fila = (m) => {
    const x = u.materias[m.id], cuando = x.anio ? `${x.anio}-${x.semestre || 1}` : "";
    const opciones = semestres.map(([a, s]) => [`${a}-${s}`, `${s}° sem. ${a}`]);
    if (cuando && !opciones.some(([v]) => v === cuando)) opciones.push([cuando, `${x.semestre || 1}° sem. ${x.anio}`]);
    return `<tr data-id="${esc(m.id)}"><td><b>${esc(m.nombre)}</b></td>
      <td data-t="Estado"><select name="estado" aria-label="Estado de ${esc(m.nombre)}"><option value="regular">Regularizada, debo el final</option>
        <option value="aprobada" ${x.estado === "aprobada" ? "selected" : ""}>Aprobada</option></select></td>
      <td data-t="Nota"><input type="number" name="nota" min="4" max="10" step="0.01" placeholder="4 a 10" aria-label="Nota de ${esc(m.nombre)}"
        value="${x.estado === "aprobada" ? x.nota ?? "" : ""}" ${x.estado === "aprobada" ? "" : "disabled"}></td>
      <td data-t="La cursé en"><select name="cuando" aria-label="Cuándo cursaste ${esc(m.nombre)}"><option value="">—</option>${opciones.map(([v, t]) =>
        `<option value="${v}" ${v === cuando ? "selected" : ""}>${t}</option>`).join("")}</select></td>
      <td class="vence">${chipVence(x, anios, periodo)}</td></tr>`;
  };
  return `
  <div class="cabecera"><div><h1>Notas y finales</h1>
    <p class="suave">Las que regularizaste y las que ya aprobaste. El promedio se actualiza al guardar.</p></div></div>
  <div class="filtros">${selectorCarrera(carreras, det.id)}
    <label class="campo"><span>Una regularizada me dura</span><select id="anios-regularidad"><option value="0">No avisar</option>${[1, 2, 3, 4, 5, 6].map((n) =>
      `<option value="${n}" ${n === anios ? "selected" : ""}>${n} ${n === 1 ? "año" : "años"}</option>`).join("")}</select></label></div>
  ${!mias.length ? `<div class="tarjeta vacio"><h2>Todavía no marcaste materias</h2><p>Primero indicá cuáles cursaste en esta carrera.</p>
      <a class="btn primario" href="#/configuracion/materias/${esc(det.id)}">Marcar materias</a></div>`
  : `<div class="datos-rapidos" id="resumen-notas">${avance ? Vistas.resumenNotas(avance) : ""}</div>
  <div class="resumen-plan"><label class="interruptor"><input type="checkbox" id="solo-finales"> Ver solo los finales pendientes</label>
    <button type="button" class="btn chico" id="btn-aprobar">Pasar todas a aprobadas</button></div>
  <div class="tabla-env"><table class="tabla apilable tabla-notas"><thead><tr><th>Materia</th><th>Estado</th><th>Nota</th><th>La cursé en</th><th></th></tr></thead>
    <tbody id="tabla-notas">${mias.map(fila).join("")}</tbody></table></div>
  <p class="tenue" style="margin-top:10px">El promedio no cuenta aplazos. Cuánto dura una regularizada lo define la UNGS: confirmalo con tu instituto.</p>`}`;
};

/* ============================================================ configuración */
const SECCIONES_CONFIG = [["materias", "Materias cursadas"], ["carreras", "Mis carreras"], ["horarios", "Preferencias"]];

Vistas.configuracion = (seccion, cuerpo) => `
  <div class="cabecera"><div><h1>Configuración</h1></div></div>
  <div class="pestanas">${[...SECCIONES_CONFIG, ...(Estado.usuario.admin ? [["periodos", "Períodos"], ["usuarios", "Usuarios"]] : [])].map(([k, t]) =>
    `<a href="#/configuracion/${k}" ${k === seccion ? 'aria-current="page"' : ""}>${t}</a>`).join("")}</div>
  ${cuerpo}`;

/** Lista para tildar, agrupada por el semestre que sugiere la UNGS. */
Vistas.configMaterias = (carreras, det, cursadas, marcarComo) => {
  const grupos = new Map();
  det.plan_estudios.forEach((m) => {
    const s = m.itinerario_semestre ?? 99;
    (grupos.get(s) || grupos.set(s, []).get(s)).push(m);
  });
  return `
  <p class="suave parrafo">Tildá las materias que ya regularizaste o aprobaste y guardá los cambios. También se marcan las correlativas.
    ¿Te faltan pocas? Marcá todas y sacá las que no cursaste.</p>
  <div class="filtros">${selectorCarrera(carreras, det.id)}
    <label class="campo"><span>Materia</span><input type="search" id="filtro-materias" placeholder="Buscar…"></label></div>
  <p class="contador"><b class="num">${cursadas.size}</b> de ${det.plan_estudios.length} materias cursadas ·
    <a href="#/avance/${esc(det.id)}">ver en el árbol</a> · <a href="#/notas/${esc(det.id)}">cargar notas</a> · <a href="#/planificar/${esc(det.id)}">planificar</a></p>
  <fieldset class="campo"><legend>Las que marque quedan como</legend><div class="segmentado">${[["regular", "Regularizadas"], ["aprobada", "Aprobadas"]].map(([k, t]) =>
    `<label><input type="radio" name="marcar-como" value="${k}" ${k === marcarComo ? "checked" : ""}> ${t}</label>`).join("")}</div></fieldset>
  <div class="botones barra-materias"><button type="button" class="btn chico" id="btn-todas">Marcar todas</button>
    <button type="button" class="btn chico" id="btn-ninguna">Desmarcar todas</button></div>
  <div class="grupos-materias" id="lista-materias">${[...grupos].sort((a, b) => a[0] - b[0]).map(([s, lista]) => `
    <fieldset class="tarjeta pad opciones-grupo" data-grupo><legend>${s === 99 ? "Otras materias" : `Semestre ${s}`}
        <button type="button" class="enlace" data-grupo-todas>marcar todas</button></legend>
      ${lista.map((m) => `<label data-nombre="${esc(m.nombre)}"><input type="checkbox" value="${esc(m.id)}" ${cursadas.has(m.id) ? "checked" : ""}>
        <span>${esc(m.nombre)}</span></label>`).join("")}</fieldset>`).join("")}</div>`;
};

Vistas.configCarreras = (mias, otras) => `
  <div class="dos-columnas" id="config-carreras"><div class="tarjeta pad"><h2>Mis carreras</h2>
    <ul class="lista-carreras">${mias.map((c) => `<li><a href="#/carrera/${esc(c.id)}">${esc(c.nombre)}</a>
      ${mias.length > 1 ? `<button type="button" class="btn chico" data-quitar="${esc(c.id)}" aria-label="Quitar ${esc(c.nombre)}">Quitar</button>` : ""}</li>`).join("")}</ul>
    <p class="tenue">Las materias que comparten el mismo nombre en dos carreras se informan una sola vez.</p></div>
    ${otras.length ? `<form id="form-carrera" class="tarjeta pad"><h2>Agregar otra carrera</h2>
      <label class="campo"><span>Carrera</span><select name="carrera" required><option value="">Elegí una…</option>
        ${otras.map((c) => `<option value="${esc(c.id)}">${esc(c.nombre)}</option>`).join("")}</select></label>
      <button type="submit" class="btn">Agregar</button></form>` : ""}
  </div>`;

Vistas.configHorarios = (u, periodo) => `
  <form class="tarjeta pad" id="form-horarios"><h2>Mis horarios y preferencias</h2>
    <p class="suave parrafo">Planificar arranca con estos valores.</p>
    <div class="dos-columnas">${camposPreferencias(u.preferencias, periodo)}</div>
    ${guardarConEnter}</form>`;

/** Solo para quien administra. `imp`: la última importación, si hubo. */
Vistas.configPeriodos = (periodos, imp) => `
  <div class="dos-columnas"><div class="tarjeta pad"><h2>Períodos guardados</h2>
    <p class="suave parrafo">Todas las rutas se arman con los horarios del vigente. Los otros se pueden consultar en <a href="#/oferta">Oferta</a>.</p>
    ${periodos.length ? `<ul class="lista-carreras">${periodos.map((p, i) => `<li><span><b>${nombrePeriodo(p)}</b><br>
      <small class="tenue">${p.actividades} actividades${p.url_pdf ? ` · <a href="${esc(p.url_pdf)}" target="_blank" rel="noopener">PDF ↗</a>` : ""}</small></span>
      ${p.vigente ? `<span class="chip ok">Vigente</span>`
        : `<button type="button" class="btn chico" data-vigente="${i}" aria-label="Usar el ${nombrePeriodo(p)} como vigente">Usar como vigente</button>`}</li>`).join("")}</ul>`
      : `<p>Todavía no hay ninguno.</p>`}</div>
  <form id="form-importar" class="tarjeta pad"><h2>Importar horarios</h2>
    <p class="suave parrafo">Lee el PDF de la oferta académica. Si ese período ya estaba, lo reemplaza. Uno más nuevo que el vigente pasa a ser el vigente.</p>
    <label class="campo"><span>Dirección del PDF</span>
      <input type="url" name="url" maxlength="500" placeholder="Vacío: lo busca en la página de la UNGS"></label>
    <fieldset class="campo"><legend>Período</legend><div class="dos-campos">
      <select name="semestre" aria-label="Semestre"><option value="">Según el PDF</option><option value="1">1° semestre</option><option value="2">2° semestre</option></select>
      <input type="number" name="anio" aria-label="Año" min="2000" max="2100" step="1" placeholder="Según el PDF"></div></fieldset>
    <label class="interruptor"><input type="checkbox" name="forzar"> Forzar: guardar aunque parezca incompleto o ya esté importado</label>
    ${errorForm}<button type="submit" class="btn primario" ${imp?.estado === "en_curso" ? "disabled" : ""}>Importar</button>
    <div role="status" style="margin-top:14px">${!imp ? "" : imp.estado === "en_curso" ? cargando("Importando. Puede tardar unos minutos…")
      : `<div class="nota ${imp.estado === "ok" ? "ok" : "error"}"><span>${imp.estado === "ok" ? "✓" : "⚠"}</span><span><b>Última importación${
        imp.fin ? `, ${new Date(imp.fin).toLocaleString("es-AR", { dateStyle: "short", timeStyle: "short", hourCycle: "h23" })}` : ""}.</b> ${esc(imp.mensaje)}</span></div>`}</div>
  </form></div>`;

const fechaCorta = (iso) => (iso ? new Date(iso).toLocaleDateString("es-AR") : "—");
const estadoCuenta = (u) => [u.admin && ["ungs", "Administra"], u.desactivado && ["error", "Desactivada"], u.clave_temporal && ["alerta", "Contraseña temporal"]]
  .filter(Boolean).map(([k, t]) => `<span class="chip ${k}">${t}</span>`).join(" ");

/** `carreras`: { id: nombre } */
Vistas.filasUsuarios = (usuarios, carreras) => usuarios.map((u) => {
  const suyas = u.carreras.map((c) => carreras[c] || c).join(", ");
  return `<tr data-nombre="${esc(`${u.nombre} ${u.email} ${suyas}`)}">
    <td><b>${esc(u.nombre)}</b> ${estadoCuenta(u)}<br><small class="tenue">${esc(u.email)}</small></td>
    <td data-t="Carreras">${esc(suyas)}</td>
    <td data-t="Creada">${fechaCorta(u.creado_en)}</td>
    <td data-t="Último ingreso">${fechaCorta(u.ultimo_ingreso)}</td>
    <td data-t="Materias">${u.materias}</td><td data-t="Rutas">${u.rutas}</td>
    <td>${u.admin ? `<a class="btn chico" href="#/cuenta">Mi cuenta</a>`
      : `<button type="button" class="btn chico" data-usuario="${esc(u.id)}" aria-label="Administrar la cuenta de ${esc(u.nombre)}">Administrar</button>`}</td></tr>`;
}).join("");
Vistas.resumenUsuarios = (usuarios) => {
  const no = usuarios.filter((u) => u.desactivado).length;
  return `<b class="num">${usuarios.length}</b> ${usuarios.length === 1 ? "cuenta" : "cuentas"}${no ? ` · ${no} ${no === 1 ? "desactivada" : "desactivadas"}` : ""}`;
};
Vistas.configUsuarios = (usuarios, carreras) => `
  <div class="filtros"><label class="campo"><span>Buscar</span><input type="search" id="filtro-usuarios" placeholder="Nombre, email o carrera…"></label></div>
  <p class="contador" id="resumen-usuarios">${Vistas.resumenUsuarios(usuarios)}</p>
  <div class="tabla-env"><table class="tabla apilable tabla-usuarios"><thead><tr><th>Usuario</th><th>Carreras</th><th>Creada</th><th>Último ingreso</th>
    <th>Materias</th><th>Rutas</th><th></th></tr></thead>
    <tbody id="tabla-usuarios">${Vistas.filasUsuarios(usuarios, carreras)}</tbody></table></div>
  <dialog class="tarjeta" id="dlg"></dialog>`;

Vistas.administrarUsuario = (u) => `<form>
  <h2>Administrar cuenta</h2>
  <label class="campo"><span>Nombre y apellido</span><input name="nombre" value="${esc(u.nombre)}" autocomplete="off" maxlength="120" required></label>
  <label class="campo"><span>Email</span><input type="email" name="email" value="${esc(u.email)}" autocomplete="off" maxlength="254" required></label>
  ${errorForm}
  <div class="botones"><button type="submit" class="btn primario">Guardar</button><button type="button" class="btn" data-cancelar>Cerrar</button></div>
  <ul class="lista-carreras acciones-cuenta">
    <li><span><b>Contraseña</b><br><small class="tenue">Le das una temporal y, al ingresar, elige otra</small></span>
      <button type="button" class="btn chico" data-accion="blanquear">Blanquear</button></li>
    <li><span><b>${u.desactivado ? "Cuenta desactivada" : "Cuenta activa"}</b><br><small class="tenue">${u.desactivado ? "No puede ingresar. Conserva sus datos" : "Desactivada no puede ingresar, pero conserva sus datos"}</small></span>
      <button type="button" class="btn chico" data-accion="activar">${u.desactivado ? "Activar" : "Desactivar"}</button></li>
    <li><span><b>Borrar</b><br><small class="tenue">Con sus materias, notas y rutas. No se puede deshacer</small></span>
      <button type="button" class="btn chico" data-accion="borrar">Borrar cuenta</button></li>
  </ul></form>`;

Vistas.claveTemporal = (u, clave) => `<form>
  <h2>Contraseña temporal</h2>
  <p class="parrafo">Pasásela a <b>${esc(u.nombre)}</b> (${esc(u.email)}). Cuando ingrese, va a tener que elegir otra.</p>
  <label class="campo"><span>Se muestra esta única vez</span><input name="clave" class="clave-temporal" value="${esc(clave)}" autocomplete="off" readonly></label>
  ${errorForm}<div class="botones"><button type="button" class="btn primario" id="copiar-clave">Copiar</button>
    <button type="submit" class="btn">Listo</button></div></form>`;

/* ============================================================ ayuda */
const AYUDA = [
  ["¿Qué materias marco como cursadas?", `Las que regularizaste (4 o más, aunque te falte el final) y las aprobadas. Con la correlativa
    regularizada ya podés cursar la siguiente. Se marcan en <a href="#/configuracion/materias">Configuración</a> o en el árbol de <a href="#/avance">Mi avance</a>.`],
  ["¿Cuándo se guardan mis cambios?", `Cuando tocás "Guardar cambios", abajo de todo. Ahí mismo dice si ya está todo guardado o si falta algo, y con "Descartar"
    volvés a lo último guardado. Si te vas sin guardar, te preguntamos antes.`],
  ["¿Cómo cargo mis notas y veo qué finales debo?", `En <a href="#/notas">Notas</a>: pasá cada materia a "Aprobada" y poné la nota. Ahí tenés tu promedio y los finales pendientes.
    Si elegís cuánto te dura una regularizada, te avisa cuándo vence cada una.`],
  ["¿Cómo agrego otra carrera?", `En <a href="#/configuracion/carreras">Configuración › Mis carreras</a>. Después la elegís en el selector de cada pantalla.`],
  ["¿Cómo consigo una ruta?", `En <a href="#/planificar">Planificar</a>, ajustá horarios y cantidad de materias y compará los caminos.
    "Elegir este camino" lo guarda como tu ruta; "Guardar y modificar" lo guarda para cambiarlo a gusto. Las dos quedan en <a href="#/rutas">Mis rutas</a>.`],
  ["¿Puedo armar mi propia ruta?", `Sí. En <a href="#/rutas">Mis rutas</a>, "Armar una propia" crea una vacía y vas agregando materias en cada semestre: solo
    aparecen las que podés cursar. Si no querés seguir hasta el final, "Completar lo que falta" ubica el resto sin mover lo tuyo.`],
  ["¿Puedo modificar una ruta?", `Sí, todas. En cada materia, "cambiar" la pasa a otro semestre o comisión y "sacar" la quita; "Agregar materias" suma otras.
    Si alguna queda sin su correlativa o superpuesta, la movemos y te contamos por qué. Podés deshacer el último cambio, y nada queda firme hasta que guardás.`],
  ["¿Cuántas rutas puedo guardar?", `Hasta 20 por carrera. Una es la elegida, la que ves en Inicio, y la cambiás cuando quieras con "Elegir esta ruta".
    Para probar una variante sin perder la original, usá "Duplicar".`],
  ["¿Qué pasa con mis rutas cuando curso una materia?", `Al marcarla como cursada sale de todas. Si un semestre ya pasó y no la marcaste, te proponemos una nueva fecha.`],
  ["¿Puedo cargar mis horarios exactos?", `Sí. En "Cuándo puedo cursar" elegí "Por día y hora" y poné desde y hasta qué hora podés cada día.
    Con el + agregás otro rato el mismo día. Los de siempre se guardan en <a href="#/configuracion/horarios">Configuración</a>.`],
  ["¿Puedo elegir cuándo recibirme?", `Sí, con "Quiero terminar, como mucho, en". Si no se llega, te explicamos por qué y qué podés cambiar para lograrlo.`],
  ["¿Qué hace la prioridad?", `Define qué materias entran primero en cada semestre. Conviene dejar las anuales primero: si perdés la inscripción,
    esperás un año. Con las semestrales primero, el camino suele ser más largo.`],
  ["¿Por qué una materia anual no aparece este semestre?", `La inscripción a las anuales abre solo en el 1° semestre. Por ejemplo, el Taller de Tesina de Sistemas:
    se empieza en el 1° semestre, los jueves a la noche, y sigue en el 2°.`],
  ["¿Qué quiere decir \"Horario estimado\"?", `La UNGS publica la oferta de un semestre por vez. Las rutas se arman siempre con los horarios del período vigente, aunque
    empieces a calcular desde un año anterior. En los otros semestres son una referencia y pueden cambiar.`],
  ["¿Por qué hay materias sin ubicar?", `Porque ninguna comisión entra en tus turnos y días. Probá sumar un turno, un día o los sábados.`],
  ["Me olvidé la contraseña", `Al ingresar, tocá "Olvidé mi contraseña": te mandamos por email un código para elegir otra. Vence a los 15 minutos.
    ¿No te llega? Quien administra la web te puede dar una contraseña temporal.
    Si la sabés y la querés cambiar, está en <a href="#/cuenta">Mi cuenta</a>.`],
];
Vistas.ayuda = () => `<div class="columna">
  <div class="cabecera"><div><h1>Ayuda</h1><p class="suave">Las dudas más comunes para armar tu cursada.</p></div></div>
  <div class="ayuda">${AYUDA.map(([p, r]) => `<details class="tarjeta" name="ayuda"><summary>${p}</summary><p>${r}</p></details>`).join("")}</div>
  <p class="tenue" style="margin-top:16px">Proyecto académico, no oficial. Para inscribirte, confirmá siempre los horarios en
    <a href="https://www.ungs.edu.ar" target="_blank" rel="noopener">ungs.edu.ar</a>.</p></div>`;
