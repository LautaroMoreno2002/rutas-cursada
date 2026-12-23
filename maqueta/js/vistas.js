/* Vistas: cada función devuelve HTML (string) y, si hace falta, engancha eventos en `montar`. */
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];

const COLORES = ["#cc3d27", "#2f6fca", "#a86200", "#187c46", "#0a7681", "#7a4bdc", "#b03a0a", "#be185d", "#4a770e", "#5255dc"];
const DIAS_CORTOS = ["Lu", "Ma", "Mi", "Ju", "Vi", "Sá"];
const ESTRATEGIA = { camino_critico: "Camino crítico", itinerario: "Itinerario oficial", liviana: "Carga liviana" };
const FUENTE = {
  real: ["ok", "Oferta publicada"],
  estimada: ["alerta", "Horario estimado"],
  sin_datos: ["error", "Sin oferta"],
};

function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("visible");
  clearTimeout(toast.t);
  toast.t = setTimeout(() => t.classList.remove("visible"), 3800);
}

const cargando = (texto) => `<div class="vacio cargando" role="status"><img src="img/ungs-simbolo.svg" alt="">${texto}</div>`;

const sinAnimaciones = matchMedia("(prefers-reduced-motion: reduce)");
/** Lleva la cifra y la barra de avance desde el valor anterior hasta el que ya está dibujado. */
function animarAvance(panel, desde) {
  const cifra = $(".cifra", panel), barra = $(".barra-avance > div", panel);
  const hasta = parseFloat(barra.style.width), t0 = performance.now();
  if (sinAnimaciones.matches || desde === hasta) return;
  const paso = (t) => {
    const k = Math.min(1, Math.max(0, t - t0) / 500), v = desde + (hasta - desde) * (1 - (1 - k) ** 3);
    barra.style.width = `${v}%`;
    cifra.textContent = k < 1 ? `${v.toFixed(1)}%` : `${hasta}%`;
    if (k < 1 && cifra.isConnected) requestAnimationFrame(paso);
  };
  paso(t0);
}

function barraAvance(av) {
  return `<div class="barra-avance" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${av.porcentaje_materias}"
            aria-label="Avance de la carrera"><div style="width:${av.porcentaje_materias}%"></div></div>`;
}

function selectorCarrera(carreras, actual) {
  return `<label class="campo"><span>Carrera</span><select id="sel-carrera">${carreras
    .map((c) => `<option value="${esc(c.id)}" ${c.id === actual ? "selected" : ""}>${esc(c.nombre)}</option>`)
    .join("")}</select></label>`;
}

/* ============================================================ inicio */
const Vistas = {};

Vistas.inicio = (carreras, usuario, planes = []) => {
  const mias = (c) => usuario.carreras.includes(c.id);
  const grupos = {};
  carreras.filter(mias).forEach((c) => (grupos["Mis carreras"] ||= []).push(c));
  carreras.filter((c) => !mias(c)).forEach((c) => (grupos[c.tipo] ||= []).push(c));
  const conPlan = carreras.filter((c) => c.plan_cargado).length;
  return `
  ${planes.map(([id, res]) => Vistas.loProximo(id, res)).join("")}
  <section class="hero">
    <div>
      <h1>Armá tu camino hasta el título</h1>
      <p class="lead">Elegí tu carrera, marcá lo que ya cursaste y te proponemos qué cursar cada semestre,
        con horarios reales y sin superposiciones. Después lo descargás en Excel.</p>
      <form class="buscar" role="search" onsubmit="return false">
        <input id="buscar-carrera" type="search" aria-label="Buscar carrera" placeholder="Buscar carrera… (ej. sistemas, ingeniería)" autocomplete="off">
      </form>
      <p class="tenue" style="margin-top:8px">${carreras.length} ${carreras.length === 1 ? "carrera cargada" : "carreras cargadas"} · ${conPlan} con plan de estudios</p>
    </div>
    <div class="pasos">
      <div class="tarjeta paso"><b class="n">1</b><div><b>Elegí tu carrera</b><p class="suave">Plan, correlativas, itinerario y ámbitos de desempeño.</p></div></div>
      <div class="tarjeta paso"><b class="n">2</b><div><b>Marcá lo que ya cursaste</b><p class="suave">En el árbol de correlativas ves tu avance y qué se destraba.</p></div></div>
      <div class="tarjeta paso"><b class="n">3</b><div><b>Planificá y exportá</b><p class="suave">Turno, días, materias por semestre, si trabajás… y descargás el Excel.</p></div></div>
    </div>
  </section>
  <div id="sin-resultados" class="vacio tarjeta oculto">No encontramos carreras con ese nombre.</div>
  ${Object.entries(grupos).map(([tipo, lista]) => `
    <section class="grupo" data-grupo>
      <h2>${esc(tipo)} <span class="tenue">${lista.length}</span></h2>
      <div class="grilla-carreras">
        ${lista.map((c) => `
          <a class="tarjeta carrera-card ${c.plan_cargado ? "" : "sin-plan"}" href="#/carrera/${esc(c.id)}"
             data-nombre="${esc(normalizar(c.nombre))}">
            <b>${esc(c.nombre)}</b>
            <div class="meta">
              ${c.duracion ? `<span class="chip">${esc(c.duracion)}</span>` : ""}
              ${c.modalidad ? `<span class="chip">${esc(c.modalidad)}</span>` : ""}
              ${c.plan_cargado ? `<span class="chip ok">${c.cantidad_materias} materias</span>` : `<span class="chip">Plan sin cargar</span>`}
            </div>
          </a>`).join("")}
      </div>
    </section>`).join("")}`;
};

Vistas.inicio.montar = () => {
  const input = $("#buscar-carrera");
  input.addEventListener("input", () => {
    const q = normalizar(input.value);
    let visibles = 0;
    $$("[data-grupo]").forEach((g) => {
      let n = 0;
      $$(".carrera-card", g).forEach((a) => {
        const ok = !q || a.dataset.nombre.includes(q);
        a.classList.toggle("oculto", !ok);
        n += ok;
      });
      g.classList.toggle("oculto", !n);
      visibles += n;
    });
    $("#sin-resultados").classList.toggle("oculto", visibles > 0);
  });
};

/* ============================================================ carrera */
Vistas.carreraSinPlan = (c) => `
  <div class="miga"><a href="#/">Carreras</a> › ${esc(c.nombre)}</div>
  <div class="cabecera"><div><h1>${esc(c.nombre)}</h1>
    <p class="suave">${[c.modalidad, c.duracion].filter(Boolean).map(esc).join(" · ")}</p></div>
    ${c.url ? `<a class="btn" href="${esc(c.url)}" target="_blank" rel="noopener">Ver en ungs.edu.ar ↗</a>` : ""}</div>
  <div class="tarjeta vacio">
    <h2>Todavía no cargamos el plan de esta carrera</h2>
    <p style="margin-top:8px">Cuando corra el scraping de carreras (<code>POST /scraping/carreras</code>) va a aparecer acá
      con su plan, correlativas e itinerario.</p>
  </div>`;

Vistas.carrera = (c, pestana, esMia) => {
  const totalHs = c.carga_horaria_total;
  const conCorr = c.plan_estudios.filter((m) => m.correlativas.length).length;
  const tabs = [["resumen", "Resumen"], ["plan", `Plan (${c.plan_estudios.length})`], ["itinerario", "Itinerario"]];
  let cuerpo = "";
  if (pestana === "plan") {
    cuerpo = `<div class="tabla-env"><table class="tabla apilable">
      <thead><tr><th>Asignatura</th><th>Régimen</th><th class="num">Hs/sem</th><th class="num">Hs totales</th><th>Correlativas</th></tr></thead>
      <tbody>${c.plan_estudios.map((m) => `<tr>
        <td><b>${esc(m.nombre)}</b>${m.itinerario_semestre ? `<div class="tenue">Sugerida en el semestre ${m.itinerario_semestre}</div>` : ""}</td>
        <td data-t="Régimen">${esc(m.regimen || "")}${m.regimen === "Anual" ? ` <span class="chip alerta">empieza en el 1° semestre</span>` : ""}</td>
        <td class="num" data-t="Hs/sem">${m.carga_semanal ?? ""}</td><td class="num" data-t="Hs totales">${m.carga_total ?? ""}</td>
        <td data-t="Correlativas">${m.correlativas.map((r) => `<span class="chip">${esc(r.nombre)}</span>`).join("")}
            ${m.requiere_cantidad_materias ? `<span class="chip info">${m.requiere_cantidad_materias} materias cursadas</span>` : ""}
            ${!m.correlativas.length && !m.requiere_cantidad_materias ? `<span class="tenue">—</span>` : ""}</td>
      </tr>`).join("")}</tbody></table></div>`;
  } else if (pestana === "itinerario") {
    cuerpo = c.itinerarios.map((it) => `
      <section style="margin-bottom:22px"><h3 style="margin-bottom:10px">${esc(it.titulo)}</h3>
      <div class="itinerario">${it.semestres.map((s) => `
        <div class="tarjeta sem"><h4><span>Semestre ${s.orden}</span><span class="tenue">${s.anio}° año · ${s.semestre}° sem.</span></h4>
        <ul>${s.materias.map((m) => `<li class="${m.id ? "" : "sin-match"}" ${m.id ? "" : 'title="El nombre del itinerario no coincide con ninguna materia del plan"'}>${esc(m.nombre)}</li>`).join("")}</ul></div>`).join("")}
      </div></section>`).join("") || `<div class="vacio">Sin itinerario cargado.</div>`;
    if (c.itinerarios.some((it) => it.semestres.some((s) => s.materias.some((m) => !m.id))))
      cuerpo = `<div class="nota alerta">En rojo: nombres del itinerario que no coinciden con el plan de estudios
        (por ejemplo "Organización del computador I" vs "Organización del Computador"). Está así en la web de la UNGS.</div>` + cuerpo;
  } else {
    cuerpo = `
      <div class="datos-rapidos">
        <div class="tarjeta dato"><b>${esc(c.duracion || "—")}</b><span>Duración</span></div>
        <div class="tarjeta dato"><b class="num">${c.plan_estudios.length}</b><span>Materias en el plan</span></div>
        <div class="tarjeta dato"><b class="num">${totalHs}</b><span>Horas totales</span></div>
        <div class="tarjeta dato"><b class="num">${conCorr}</b><span>Con correlativas</span></div>
        <div class="tarjeta dato"><b>${esc(c.modalidad || "—")}</b><span>Modalidad</span></div>
      </div>
      <div class="tarjeta pad"><h2 style="margin-bottom:12px">Ámbitos de desempeño</h2>
        ${c.ambitos_desempeno.length ? `<ul class="ambitos">${c.ambitos_desempeno.map((a) => `<li>${esc(a)}</li>`).join("")}</ul>`
          : `<p class="suave">No cargados para esta carrera.</p>`}</div>`;
  }
  return `
    <div class="miga"><a href="#/">Carreras</a> › ${esc(c.nombre)}</div>
    <div class="cabecera">
      <div><h1>${esc(c.nombre)}</h1><p class="suave">Título: ${esc(c.titulo || "—")}</p></div>
      <div class="botones">
        ${esMia ? `<a class="btn" href="#/avance/${esc(c.id)}">Marcar materias cursadas</a>`
          : `<button type="button" class="btn" id="agregar-carrera">Agregar a mis carreras</button>`}
        <a class="btn primario" href="#/planificar/${esc(c.id)}">Planificar cursada</a>
      </div>
    </div>
    <div class="pestanas">${tabs.map(([k, t]) =>
      `<a href="#/carrera/${esc(c.id)}/${k}" ${k === pestana ? 'aria-current="page"' : ""}>${t}</a>`).join("")}</div>
    ${cuerpo}`;
};

/* ============================================================ árbol de correlativas */
function partir(t, max) {
  const out = [];
  let l = "";
  t.split(" ").forEach((p) => {
    if ((l + " " + p).trim().length > max) { out.push(l.trim()); l = p; } else l += " " + p;
  });
  out.push(l.trim());
  if (out.length > 2) out[1] = out[1].slice(0, max - 1) + "…";
  return out.slice(0, 2);
}

function svgArbol(nodos, aristas) {
  const W = 196, H = 54, GX = 58, GY = 12, M = 20, TOP = 32;
  const porNivel = new Map();
  nodos.forEach((n) => (porNivel.get(n.nivel) || porNivel.set(n.nivel, []).get(n.nivel)).push(n));
  const niveles = [...porNivel.keys()].sort((a, b) => a - b);
  const reqs = new Map(nodos.map((n) => [n.id, aristas.filter((a) => a.hasta === n.id).map((a) => a.desde)]));
  const pos = new Map();
  niveles.forEach((nv, ci) => {
    const col = porNivel.get(nv);
    col.forEach((n) => {
      const ys = reqs.get(n.id).map((r) => pos.get(r)?.y).filter((y) => y !== undefined);
      n._o = ys.length ? ys.reduce((a, b) => a + b) / ys.length : (n.orden ?? 0) * 3;
    });
    col.sort((a, b) => a._o - b._o);
    col.forEach((n, i) => pos.set(n.id, { x: M + ci * (W + GX), y: TOP + i * (H + GY) }));
  });
  const ancho = M * 2 + niveles.length * (W + GX) - GX;
  const alto = TOP + Math.max(...niveles.map((n) => porNivel.get(n).length)) * (H + GY) + M;
  const p = [`<svg width="${ancho}" height="${alto}" role="group" aria-label="Árbol de correlativas">`];
  niveles.forEach((nv, ci) => p.push(`<text class="col-titulo" x="${M + ci * (W + GX)}" y="18">${nv === 0 ? "Sin correlativas" : "Nivel " + nv}</text>`));
  aristas.forEach((a) => {
    const s = pos.get(a.desde), t = pos.get(a.hasta);
    if (!s || !t) return;
    const x1 = s.x + W, y1 = s.y + H / 2, x2 = t.x, y2 = t.y + H / 2, dx = (x2 - x1) / 2;
    p.push(`<path class="arista" data-d="${esc(a.desde)}" data-h="${esc(a.hasta)}" d="M${x1},${y1} C${x1 + dx},${y1} ${x2 - dx},${y2} ${x2},${y2}"/>`);
  });
  nodos.forEach((n) => {
    const { x, y } = pos.get(n.id);
    const info = `${n.carga_semanal ?? "?"} hs/sem${n.regimen === "Anual" ? " · anual (1° sem.)" : ""}${n.requiere ? ` · ${n.requiere} cursadas` : ""}${n.regular ? " · debo el final" : ""}`;
    p.push(`<g class="nodo ${n.estado}${n.regular ? " regular" : ""}" data-id="${esc(n.id)}" tabindex="0" role="checkbox" aria-checked="${n.estado === "aprobada"}"
      aria-label="${esc(n.nombre)}, ${n.regular ? "regularizada" : n.estado}"><title>${esc(n.nombre)}</title>
      <rect x="${x}" y="${y}" width="${W}" height="${H}" rx="9"/>
      ${partir(n.nombre, 28).map((l, i) => `<text x="${x + 9}" y="${y + 17 + i * 14}" font-weight="600">${esc(l)}</text>`).join("")}
      <text class="info" x="${x + 9}" y="${y + H - 7}">${esc(info)}</text></g>`);
  });
  p.push("</svg>");
  return p.join("");
}

Vistas.avance = (carreras, id, { nodos, aristas, av, disponibles, enPrimerSemestre }) => `
  <div class="cabecera"><div><h1>Mi avance</h1>
    <p class="suave">Tocá las materias que ya tenés regularizadas o aprobadas (también se marcan sus correlativas) y guardá los cambios.
      Para cursar la siguiente alcanza con tenerla regularizada.
      ¿Preferís una lista? <a href="#/configuracion/materias/${esc(id)}">Marcalas en Configuración</a>.
      Las notas y los finales van en <a href="#/notas/${esc(id)}">Notas</a>.</p></div></div>
  <div class="avance-layout">
    <aside class="panel-avance">
      <div class="tarjeta pad">
        ${selectorCarrera(carreras, id)}
        <div class="cifra num">${av.porcentaje_materias}%</div>
        <p class="suave" style="margin-bottom:10px">${av.materias_aprobadas} de ${av.materias_totales} materias ·
          ${av.horas_aprobadas} de ${av.horas_totales} hs (${av.porcentaje_horas}%)</p>
        ${barraAvance(av)}
        <div class="leyenda" style="margin-top:14px">
          <span class="chip ok">Aprobada</span><span class="chip regular">Regularizada</span><span class="chip info">Disponible</span><span class="chip">Bloqueada</span>
        </div>
      </div>
      <div class="tarjeta pad">
        <h3 style="margin-bottom:8px">Podés cursar ahora <span class="tenue">${disponibles.length}</span></h3>
        ${disponibles.length ? `<ul style="margin:0;padding-left:18px">${disponibles.map((m) => `<li>${esc(m)}</li>`).join("")}</ul>` : `<p class="suave">Ninguna por ahora.</p>`}
        ${enPrimerSemestre.length ? `<p class="tenue" style="margin-top:10px">En el 1° semestre, por ser anual: ${enPrimerSemestre.map(esc).join(", ")}.</p>` : ""}
        <div class="botones" style="margin-top:14px">
          <a class="btn primario chico" href="#/planificar/${esc(id)}">Planificar con esto</a>
          <button type="button" class="btn chico" id="btn-todas">Marcar todas</button>
          <button type="button" class="btn chico" id="btn-limpiar">Borrar todo</button>
        </div>
      </div>
    </aside>
    <div class="tarjeta arbol-env" id="arbol">${svgArbol(nodos, aristas)}</div>
  </div>`;

/* ============================================================ planificar */
function grillaSemana(materias, colores) {
  const H0 = 7, H1 = 24, filas = H1 - H0;
  const c = [`<div class="hora"></div>`, ...DIAS_CORTOS.map((d) => `<div class="dia">${d}</div>`)];
  for (let h = 0; h < filas; h++) {
    c.push(`<div class="hora" style="grid-row:${h + 2};grid-column:1">${H0 + h}</div>`);
    for (let d = 0; d < 6; d++) c.push(`<div class="celda" style="grid-row:${h + 2};grid-column:${d + 2}"></div>`);
  }
  materias.forEach((m) => m.clases.forEach((cl) => {
    if (!cl.dia || cl.dia > 6 || !cl.inicio) return;
    const a = +cl.inicio.slice(0, 2), b = +cl.fin.slice(0, 2) + (+cl.fin.slice(3) ? 1 : 0);
    c.push(`<div class="bloque" title="${esc(m.nombre)} · ${esc(m.comision)} · ${cl.inicio} a ${cl.fin}${cl.aula ? " · aula " + esc(cl.aula) : ""}"
      style="grid-row:${a - H0 + 2}/${Math.min(b, H1) - H0 + 2};grid-column:${cl.dia + 1};background:${colores.get(m.id)}">${esc(m.nombre)}</div>`);
  }));
  return `<div class="grilla-semana" style="grid-template-rows:auto repeat(${filas},15px)" aria-hidden="true">${c.join("")}</div>`;
}

/** `ajustable`: con los botones para cambiar, sacar y agregar materias (Mis rutas). */
function vistaSemestre(s, i, ajustable) {
  const colores = new Map(s.materias.map((m, k) => [m.id, COLORES[k % COLORES.length]]));
  const [cls, txt] = FUENTE[s.fuente_oferta];
  return `
  <article class="tarjeta semestre" id="sem-${i}">
    <header><h3>${esc(s.etiqueta)}</h3>
      <div style="display:flex;gap:6px"><span class="chip ${cls}">${txt}</span><span class="chip num">${s.horas_semanales} hs/sem</span></div></header>
    <div class="semestre-cuerpo">
      <div>
        ${s.materias.length ? `<ul class="lista-materias">${s.materias.map((m) => `
          <li><span class="color" style="background:${colores.get(m.id)}"></span>
            <div><b>${esc(m.nombre)}</b> ${m.continuacion ? `<span class="chip alerta">anual · 2ª parte</span>` : m.anual ? `<span class="chip alerta">anual</span>` : ""}
              <div class="det">${m.sin_horario ? "Horario a confirmar: no figura en la oferta publicada"
                : `${esc(m.comision)} · ${esc(m.horario)}`}${ajustable && !m.continuacion
                ? ` · <button type="button" class="enlace" data-cambiar="${esc(m.id)}" aria-label="Cambiar ${esc(m.nombre)}">cambiar</button>
                  · <button type="button" class="enlace" data-sacar="${esc(m.id)}" aria-label="Sacar ${esc(m.nombre)}">sacar</button>` : ""}</div></div></li>`).join("")}</ul>`
          : `<p class="suave">Sin materias este semestre.</p>`}
        ${ajustable ? `<button type="button" class="btn chico agregar" data-agregar="${i}">+ Agregar materias</button>` : ""}
        <details class="pendientes"><summary>Estado de las materias pendientes (como en el Excel)</summary>
          <div class="tabla-env" style="margin-top:8px"><table class="tabla tabla-pendientes apilable">
            <thead><tr><th>Cursar</th><th>Disp</th><th>Materia</th><th>Días / horario</th><th>Le falta</th></tr></thead>
            <tbody>${s.pendientes.map((p) => `<tr>
              <td class="cursar" data-t="Cursar">${esc(p.cursar)}</td>
              <td data-t="Disponible">${p.disponible ? `<span class="chip ok">SI</span>` : `<span class="chip">NO</span>`}</td>
              <td class="principal">${esc(p.nombre)}</td><td class="tenue" data-t="Días / horario">${esc(p.dias)} ${esc(p.horarios)}</td>
              <td class="tenue" data-t="Le falta">${esc(p.correlativas_faltantes.join(", "))}</td></tr>`).join("")}</tbody></table></div>
        </details>
      </div>
      ${grillaSemana(s.materias, colores)}
    </div>
  </article>`;
}

/** ¿Se llega a la fecha elegida? Si no, los motivos y los cambios para lograrlo. */
const vistaObjetivo = (o) => !o ? "" : o.viable
  ? `<div class="nota ok"><span>✓</span><span>Llegás a terminar en el <b>${esc(o.etiqueta)}</b> o antes.</span></div>`
  : `<div class="nota error objetivo"><span>⚠</span><div><b>${o.imposible ? "No se puede" : "No encontramos cómo"} terminar en el ${esc(o.etiqueta)}</b>
      <ul>${o.motivos.map((m) => `<li>${esc(m)}</li>`).join("")}</ul>
      ${o.sugerencias.length ? `<p>Podés probar con:</p><div class="botones">${o.sugerencias.map((s, i) =>
        `<button type="button" class="btn chico" data-sugerencia="${i}">${esc(s.texto)}</button>`).join("")}</div>` : ""}
      <p>Abajo están los mejores caminos con lo que elegiste.</p></div></div>`;

const notaEstimados = (res, p) => p.semestres.some((s) => s.fuente_oferta !== "real")
  ? `<div class="nota alerta"><span>ℹ</span><span>Todos los horarios son los del período vigente, ${nombrePeriodo(res.periodo_oferta)}.
      En los otros semestres son una estimación; las materias que no figuran se ubican "a confirmar".</span></div>` : "";
const lineaTiempo = (p) => `
    <div class="linea-tiempo">${p.semestres.map((s, i) => `
      <button class="hito" data-ir="${i}"><b>${s.semestre}° ${s.anio}</b>${s.materias.length} materia${s.materias.length === 1 ? "" : "s"}</button>`).join("")}
      ${p.finaliza ? `<span class="hito" style="background:var(--aprobada-bg);border-color:transparent"><b>🎓 Título</b>${esc(p.finaliza.toLowerCase())}</span>` : ""}
    </div>`;

Vistas.camino = (res, idx) => {
  const p = res.planes[idx];
  return `
    ${vistaObjetivo(res.objetivo)}
    <div class="caminos-tabs" role="tablist">${res.planes.map((q, i) => `
      <button class="camino-tab" role="tab" aria-selected="${i === idx}" data-camino="${i}">
        <b>Camino ${i + 1} · ${ESTRATEGIA[q.estrategia] || q.estrategia}</b>
        <small>${q.cantidad_semestres} semestres · ${q.finaliza ? "termina " + q.finaliza.toLowerCase() : "no se completa"}</small>
      </button>`).join("")}</div>
    <div class="resumen-plan">
      <p class="suave">${esc(p.descripcion)}</p>
      <div class="botones"><button type="button" class="btn" id="btn-excel">⬇ Descargar Excel</button>
        <button type="button" class="btn" id="btn-modificar">Guardar y modificar</button>
        <button type="button" class="btn primario" id="btn-elegir">Elegir este camino</button></div>
    </div>
    ${p.sin_ubicar.length ? `<div class="nota error"><span>⚠</span><span><b>Materias sin ubicar (${p.sin_ubicar.length})</b> con estas preferencias:
      ${p.sin_ubicar.map((m) => esc(m.nombre)).join(", ")}. Probá sumar turnos o días.</span></div>` : ""}
    ${notaEstimados(res, p)}
    ${lineaTiempo(p)}
    ${p.semestres.map((s, i) => vistaSemestre(s, i)).join("")}`;
};

Vistas.planificar = (carreras, id, cursadas, preferencias, periodo) => `
  <div class="cabecera"><div><h1>Planificar cursada</h1>
    <p class="suave">Contanos cómo podés cursar y te mostramos caminos posibles hasta el título.
      ¿Preferís armarla a mano? <a href="#/rutas/${esc(id)}">Creá tu propia ruta</a>.</p></div></div>
  <div class="plan-layout">
    <form class="tarjeta pad form-plan" id="form-plan">
      <h3>Tus preferencias</h3>
      ${selectorCarrera(carreras, id)}
      <p class="tenue" style="margin:-6px 0 14px">${cursadas} ${cursadas === 1 ? "materia cursada" : "materias cursadas"} · <a href="#/configuracion/materias/${esc(id)}">editar</a></p>
      ${camposInicio(periodo)}
      <div id="campos-plan">${camposPreferencias(preferencias, periodo)}</div>
      <button type="submit" class="btn primario ancho" id="btn-planificar">Armar caminos</button>
      <p class="tenue centrado">Lo que cambies acá vale para esta vez, salvo que lo guardes.</p>
      <button type="button" class="btn ancho" id="btn-guardar-preferencias">Guardar como mis preferencias</button>
    </form>
    <section id="resultado" aria-live="polite"></section>
  </div>`;

/* ============================================================ mis rutas */
Vistas.sinRutas = (carreras, id) => `
  <div class="cabecera"><div><h1>Mis rutas</h1></div></div>
  <div class="filtros">${selectorCarrera(carreras, id)}</div>
  <div class="tarjeta vacio"><h2>Todavía no guardaste ninguna ruta</h2>
    <p>Podés partir de un camino sugerido y modificarlo, o armar la tuya materia por materia.</p>
    <div class="botones centrados"><a class="btn primario" href="#/planificar/${esc(id)}">Ver caminos sugeridos</a>
      <button type="button" class="btn" id="btn-nueva">Armar la mía</button></div></div>
  <dialog class="tarjeta" id="dlg"></dialog>`;

const duracion = (r) => `${r.cantidad_semestres} ${r.cantidad_semestres === 1 ? "semestre" : "semestres"} · ${
  r.sin_ubicar ? `${r.sin_ubicar === 1 ? "falta" : "faltan"} ${r.sin_ubicar} ${r.sin_ubicar === 1 ? "materia" : "materias"}` : r.finaliza ? `termina ${esc(r.finaliza.toLowerCase())}` : "completa"}`;

/** `alAbrir`: si hay avisos es porque cambió sola, por lo que se cursó o por la oferta, y falta guardarlo. */
Vistas.ruta = (carreras, id, res, { deshacer, alAbrir }) => {
  const p = res.planes[0], faltan = p.sin_ubicar, prox = res.proximo;
  return `
  <div class="cabecera"><div><h1>Mis rutas</h1>
    <p class="suave">Guardá las que quieras y elegí una: es la que ves en Inicio.</p></div>
    <div class="botones"><a class="btn" href="#/planificar/${esc(id)}">Ver caminos sugeridos</a>
      <button type="button" class="btn" id="btn-nueva">+ Armar una propia</button></div></div>
  <div class="filtros">${selectorCarrera(carreras, id)}</div>
  <div class="caminos-tabs" role="group" aria-label="Rutas guardadas">${res.rutas.map((r) => `
    <a class="camino-tab" href="#/rutas/${esc(id)}/${esc(r.id)}" ${r.id === res.id ? `aria-current="page"` : ""}>
      <b>${esc(r.nombre)}</b>${r.elegida ? ` <span class="chip ok">Elegida</span>` : ""}<small>${duracion(r)}</small></a>`).join("")}</div>
  <div class="resumen-plan">
    <h2>${esc(res.nombre)}</h2>
    <div class="botones">
      ${res.elegida ? "" : `<button type="button" class="btn primario" id="btn-elegir-ruta">Elegir esta ruta</button>`}
      <button type="button" class="btn" id="btn-nombre">Cambiar nombre</button>
      <button type="button" class="btn" id="btn-duplicar">Duplicar</button>
      <button type="button" class="btn" id="btn-excel">⬇ Excel</button>
      <button type="button" class="btn" id="btn-borrar-ruta">Borrar</button></div>
  </div>
  ${res.avisos.length ? `<div class="nota alerta objetivo"><span>ℹ</span><div><b>${alAbrir ? "Tu ruta necesita ajustes" : "Se acomodó el resto de la ruta"}</b>
    <ul>${res.avisos.map((a) => `<li>${esc(a)}</li>`).join("")}</ul>
    ${alAbrir ? `<p>Si te sirve así, guardá los cambios.</p>` : ""}</div></div>` : ""}
  ${deshacer ? `<p class="parrafo"><button type="button" class="btn chico" id="btn-deshacer">↶ Deshacer el último cambio</button></p>` : ""}
  ${faltan.length ? `<div class="nota info objetivo"><span>ℹ</span><div><b>${faltan.length === 1 ? "Falta ubicar 1 materia" : `Faltan ubicar ${faltan.length} materias`}</b>
    <p>Agregalas en cada semestre, o dejá que ubiquemos las que faltan sin mover lo que ya elegiste.</p>
    <button type="button" class="btn chico" id="btn-completar">Completar lo que falta</button>
    <details class="pendientes" ${faltan.length <= 5 ? "open" : ""}><summary>Ver cuáles</summary>
      <ul>${faltan.map((m) => `<li>${esc(m.nombre)} · <button type="button" class="enlace" data-cambiar="${esc(m.id)}" aria-label="Ubicar ${esc(m.nombre)}">ubicar</button></li>`).join("")}</ul></details></div></div>` : ""}
  ${p.semestres.length ? lineaTiempo(p) : faltan.length ? "" : `<div class="tarjeta vacio">🎓 Ya cursaste todas las materias del plan.</div>`}
  ${p.semestres.map((s, i) => vistaSemestre(s, i, true)).join("")}
  ${faltan.length ? `<article class="tarjeta semestre siguiente"><header><h3>${prox.semestre}° SEMESTRE ${prox.anio}</h3></header>
    <button type="button" class="btn ${p.semestres.length ? "" : "primario"}" data-agregar="${p.semestres.length}">+ Agregar materias</button></article>` : ""}
  ${notaEstimados(res, p)}
  <dialog class="tarjeta" id="dlg"></dialog>`;
};

/** Sin `texto`, solo se puede cerrar. */
const botonesDialogo = (texto) => `<p class="error-form" role="alert"></p>
    <div class="botones">${texto ? `<button type="submit" class="btn primario">${texto}</button>` : ""}
      <button type="button" class="btn" data-cancelar>${texto ? "Cancelar" : "Cerrar"}</button></div></form>`;

/** `periodo`: para una ruta nueva, desde cuándo puede empezar. Sin eso, solo cambia el nombre. */
Vistas.nombreRuta = (nombre, periodo) => `
  <form><h2>${periodo ? "Armar una ruta propia" : "Cambiar nombre"}</h2>
    <label class="campo"><span>Nombre</span><input name="nombre" maxlength="60" required value="${esc(nombre)}"></label>
    ${periodo ? `${camposInicio(periodo)}
    <p class="tenue parrafo">Arranca vacía. Después agregás las materias semestre por semestre.</p>` : ""}
    ${botonesDialogo(periodo ? "Crear ruta" : "Guardar")}`;

/** Materias que se pueden cursar en ese semestre. `donde`: id → semestre en el que ya está. */
Vistas.agregarMaterias = (s, donde) => {
  const posibles = s.pendientes.filter((m) => m.disponible && m.se_dicta && m.cursar !== "SI");
  const lista = (ms) => ms.map((m) => `<label><input type="checkbox" name="materia" value="${esc(m.id)}">
    <span><b>${esc(m.nombre)}</b><small>${m.carga_semanal ?? "?"} hs/sem${donde.has(m.id) ? ` · ahora en el ${donde.get(m.id)}` : ""}</small></span></label>`).join("");
  const nuevas = posibles.filter((m) => !donde.has(m.id)), otras = posibles.filter((m) => donde.has(m.id));
  return `
  <form><h2>Agregar al ${s.semestre}° semestre ${s.anio}</h2>
    ${posibles.length ? `<div class="elegir-materias">${lista(nuevas)}
      ${otras.length ? `<h3>Traer de otro semestre</h3>${lista(otras)}` : ""}</div>` : `<p class="parrafo">No hay otra materia que puedas cursar en ese semestre.</p>`}
    <p class="tenue parrafo">Si falta alguna, es porque le queda una correlativa o no se dicta en ese semestre.
      ${posibles.length ? "Buscamos la comisión que mejor entre; después la podés cambiar." : ""}</p>
    ${botonesDialogo(posibles.length ? "Agregar" : "")}`;
};

/** Formulario para mover una materia. `semestres`: [{ anio, semestre }] posibles. */
Vistas.cambiarMateria = (materia, actual, semestres, comisiones) => `
  <form><h2>${esc(materia.nombre)}</h2>
    <label class="campo"><span>Semestre</span><select name="cuando">${semestres.map((s) => `<option value="${s.anio}-${s.semestre}"
      ${actual && s.anio === actual.anio && s.semestre === actual.semestre ? "selected" : ""}>${s.semestre}° semestre ${s.anio}</option>`).join("")}</select></label>
    ${comisiones.length ? `<label class="campo"><span>Comisión</span><select name="comision"><option value="">La que mejor entre</option>
      ${[...new Set(comisiones.map((c) => c.clave))].map((c) => `<option ${c === actual?.comision ? "selected" : ""}>${esc(c)}</option>`).join("")}</select></label>`
      : `<p class="tenue parrafo">No figura en la oferta vigente: el horario queda a confirmar.</p>`}
    <p class="tenue parrafo">${materia.regimen === "Anual" ? "Es anual: empieza en un 1° semestre. " : ""}Si otra materia queda superpuesta o sin su correlativa, la reubicamos y te avisamos.</p>
    ${botonesDialogo("Cambiar")}`;

/** Tarjeta de Inicio con lo que toca cursar según la ruta elegida. */
Vistas.loProximo = (id, res) => {
  const s = res.planes[0].semestres[0];
  return !s ? "" : `<div class="tarjeta pad proximo"><div><h2>Te toca cursar · ${esc(s.semestre)}° semestre ${esc(s.anio)}</h2>
      <p class="suave">${esc(res.carrera.nombre)}</p></div>
    <ul>${s.materias.map((m) => `<li><b>${esc(m.nombre)}</b> <span class="suave">${m.sin_horario ? "a confirmar" : esc(m.horario)}</span></li>`).join("")}</ul>
    <a class="btn chico" href="#/rutas/${esc(id)}">Ver mi ruta</a></div>`;
};

/* ============================================================ oferta */
Vistas.oferta = (carreras, id, of, periodos) => `
  <div class="cabecera"><div><h1>Oferta del ${nombrePeriodo(of.periodo)}</h1>
    <p class="suave">Comisiones, días y horarios de las materias del plan.
      ${of.periodo.url_pdf ? `<a href="${esc(of.periodo.url_pdf)}" target="_blank" rel="noopener">PDF oficial ↗</a>` : ""}</p></div></div>
  ${of.periodo.id && !of.periodo.vigente ? `<div class="nota info"><span>ℹ</span><span>Es para consultar: las rutas se arman con el período vigente,
    ${nombrePeriodo(periodos.find((p) => p.vigente))}.</span></div>` : ""}
  <div class="filtros">
    ${selectorCarrera(carreras, id)}
    ${periodos.length > 1 ? `<label class="campo"><span>Período</span><select id="of-periodo">${periodos.map((p) =>
      `<option value="${p.vigente ? "" : p.id}" ${p.id === of.periodo.id ? "selected" : ""}>${nombrePeriodo(p)}${p.vigente ? " (vigente)" : ""}</option>`).join("")}</select></label>` : ""}
    <label class="campo"><span>Materia</span><input type="search" id="of-q" placeholder="Filtrar…"></label>
    <label class="campo"><span>Día</span><select id="of-dia"><option value="">Todos</option>
      ${["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"].map((d, i) => `<option value="${i + 1}">${d}</option>`).join("")}</select></label>
    <label class="campo"><span>Turno</span><select id="of-turno"><option value="">Todos</option>
      <option value="manana">Mañana</option><option value="tarde">Tarde</option><option value="noche">Noche</option></select></label>
  </div>
  ${of.sin_oferta.length ? `<div class="nota info"><span>ℹ</span><span>Sin comisiones en ese semestre: ${of.sin_oferta.map((m) => esc(m.nombre)).join(", ")}.</span></div>` : ""}
  ${of.solo_primer_semestre.length ? `<div class="nota alerta"><span>ℹ</span><span>Anuales, se inscriben solo en el 1° semestre: ${of.solo_primer_semestre.map((m) =>
    esc(m.nombre) + (m.comisiones.length ? ` (${m.comisiones[0].clases.map((c) => `${c.dia_nombre.toLowerCase()} ${c.inicio} a ${c.fin}`).join(", ")})` : "")).join(", ")}.</span></div>` : ""}
  <div class="tabla-env"><table class="tabla apilable"><thead><tr><th>Materia</th><th class="num">Comisiones</th><th>Horarios</th></tr></thead>
    <tbody id="of-cuerpo"></tbody></table></div>`;

Vistas.filasOferta = (materias, q, dia, turno) => {
  const rangos = { manana: ["07:00", "13:00"], tarde: ["13:00", "18:00"], noche: ["18:00", "23:59"] };
  const okClase = (c) => (!dia || c.dia === +dia) &&
    (!turno || (c.inicio && c.inicio >= rangos[turno][0] && c.fin <= rangos[turno][1]));
  const filas = materias
    .filter((m) => !q || normalizar(m.nombre).includes(normalizar(q)))
    .map((m) => ({ ...m, comisiones: m.comisiones.filter((c) => !dia && !turno ? true : c.clases.some(okClase)) }))
    .filter((m) => m.comisiones.length);
  if (!filas.length) return `<tr><td colspan="3" class="vacio">No hay comisiones con esos filtros.</td></tr>`;
  return filas.map((m) => `<tr><td><b>${esc(m.nombre)}</b></td><td class="num" data-t="Comisiones">${m.comisiones.length}</td><td>
    <div class="comisiones">${m.comisiones.map((c) => `<div class="comision-linea"><span class="chip ungs">${esc(c.comision)}</span>
      ${c.clases.map((cl) => cl.dia ? `<span class="chip">${esc(cl.dia_nombre)} ${cl.inicio}–${cl.fin}</span>` : `<span class="chip alerta">${esc(cl.tipo || "Sin horario")}</span>`).join("")}
      ${c.clases.some((cl) => cl.tipo === "Bimodal") ? `<span class="chip info">Bimodal</span>` : ""}</div>`).join("")}
  </div></td></tr>`).join("");
};

/* ============================================================ aulas */
Vistas.aulas = (periodo, aulas) => `
  <div class="cabecera"><div><h1>Aulas</h1>
    <p class="suave">Aulas del ${periodo.semestre}° semestre ${periodo.anio} y qué se cursa en cada una.</p></div></div>
  ${aulas.length ? `<div class="tabla-env"><table class="tabla apilable"><thead><tr><th>Aula</th><th>Edificio</th><th>Materias</th></tr></thead>
    <tbody>${aulas.map((a) => `<tr><td><b>${esc(a.aula)}</b></td><td data-t="Edificio">${esc(a.edificacion || "—")}</td>
      <td data-t="Materias">${esc(a.materias.join(", "))}</td></tr>`).join("")}</tbody></table></div>`
    : `<div class="tarjeta vacio"><p><b>La oferta cargada todavía no trae aulas.</b></p>
      <p class="suave" style="margin-top:6px">La UNGS publica primero el PDF sin aulas. Cuando se cargue la versión completa,
        aparecen acá.</p></div>`}`;
