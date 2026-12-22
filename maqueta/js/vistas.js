/* Vistas de la maqueta: cada función devuelve HTML (string) y, si hace falta, engancha eventos en `montar`. */
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];

const COLORES = ["#e0533d", "#3b7dd8", "#e8930c", "#1f9d55", "#0e9aa7", "#8b5cf6", "#c2410c", "#be185d", "#4d7c0f", "#6366f1"];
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
  t.hidden = false;
  clearTimeout(toast.t);
  toast.t = setTimeout(() => (t.hidden = true), 3800);
}

function barraAvance(av) {
  return `<div class="barra-avance" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${av.porcentaje_materias}"
            aria-label="Avance de la carrera"><div style="width:${av.porcentaje_materias}%"></div></div>`;
}

function selectorCarrera(carreras, actual, id = "sel-carrera") {
  return `<label class="campo"><span>Carrera</span><select id="${id}">${carreras
    .filter((c) => c.plan_cargado)
    .map((c) => `<option value="${esc(c.id)}" ${c.id === actual ? "selected" : ""}>${esc(c.nombre)}</option>`)
    .join("")}</select></label>`;
}

/* ============================================================ inicio */
const Vistas = {};

Vistas.inicio = (carreras) => {
  const grupos = {};
  carreras.forEach((c) => (grupos[c.tipo] ||= []).push(c));
  const conPlan = carreras.filter((c) => c.plan_cargado).length;
  return `
  <section class="hero">
    <div>
      <h1>Armá tu camino hasta el título</h1>
      <p class="lead">Elegí tu carrera, marcá lo que ya aprobaste y te proponemos qué cursar cada semestre,
        con horarios reales y sin superposiciones. Después lo descargás en Excel.</p>
      <form class="buscar" role="search" onsubmit="return false">
        <label class="oculto" for="buscar-carrera">Buscar carrera</label>
        <input id="buscar-carrera" type="search" placeholder="Buscar carrera… (ej. sistemas, ingeniería)" autocomplete="off">
      </form>
      <p class="tenue" style="margin-top:8px">${carreras.length} carreras de la UNGS · ${conPlan} con plan de estudios cargado en esta maqueta</p>
    </div>
    <div class="pasos">
      <div class="tarjeta paso"><b class="n">1</b><div><b>Elegí tu carrera</b><p class="suave">Plan, correlativas, itinerario y ámbitos de desempeño.</p></div></div>
      <div class="tarjeta paso"><b class="n">2</b><div><b>Marcá lo aprobado</b><p class="suave">En el árbol de correlativas ves tu avance y qué se destraba.</p></div></div>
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
             data-nombre="${esc(c.nombre.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, ""))}">
            <b>${esc(c.nombre)}</b>
            <div class="meta">
              <span class="chip ungs" title="${esc(c.instituto_nombre)}">${esc(c.instituto)}</span>
              <span class="chip">${esc(c.duracion)}</span>
              <span class="chip">${esc(c.modalidad)}</span>
              ${c.plan_cargado ? `<span class="chip ok">${c.cantidad_materias} materias</span>` : `<span class="chip">Plan sin cargar</span>`}
            </div>
          </a>`).join("")}
      </div>
    </section>`).join("")}`;
};

Vistas.inicio.montar = () => {
  const input = $("#buscar-carrera");
  input.addEventListener("input", () => {
    const q = input.value.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim();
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
    <p class="suave">${esc(c.instituto_nombre)} · ${esc(c.modalidad)} · ${esc(c.duracion)}</p></div>
    <a class="btn" href="${esc(c.url)}" target="_blank" rel="noopener">Ver en ungs.edu.ar ↗</a></div>
  <div class="tarjeta vacio">
    <h2>Todavía no cargamos el plan de esta carrera</h2>
    <p style="margin-top:8px">Cuando corra el scraping de carreras (<code>POST /scraping/carreras</code>) va a aparecer acá
      con su plan, correlativas e itinerario.</p>
  </div>`;

Vistas.carrera = (c, pestana) => {
  const totalHs = c.carga_horaria_total;
  const conCorr = c.plan_estudios.filter((m) => m.correlativas.length).length;
  const tabs = [["resumen", "Resumen"], ["plan", `Plan de estudios (${c.plan_estudios.length})`], ["itinerario", "Itinerario sugerido"]];
  let cuerpo = "";
  if (pestana === "plan") {
    cuerpo = `<div class="tabla-env"><table class="tabla">
      <thead><tr><th>Asignatura</th><th>Régimen</th><th class="num">Hs/sem</th><th class="num">Hs totales</th><th>Correlativas</th></tr></thead>
      <tbody>${c.plan_estudios.map((m) => `<tr>
        <td><b>${esc(m.nombre)}</b>${m.itinerario_semestre ? `<div class="tenue">Sugerida en el semestre ${m.itinerario_semestre}</div>` : ""}</td>
        <td>${esc(m.regimen || "")}${m.regimen === "Anual" ? ` <span class="chip alerta">2 semestres</span>` : ""}</td>
        <td class="num">${m.carga_semanal ?? ""}</td><td class="num">${m.carga_total ?? ""}</td>
        <td>${m.correlativas.map((r) => `<span class="chip" style="margin:2px">${esc(r.nombre)}</span>`).join("")}
            ${m.requiere_cantidad_materias ? `<span class="chip info">${m.requiere_cantidad_materias} materias aprobadas</span>` : ""}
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
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <a class="btn" href="#/avance/${esc(c.id)}">Marcar materias aprobadas</a>
        <a class="btn primario" href="#/planificar/${esc(c.id)}">Planificar cursada</a>
      </div>
    </div>
    <div class="pestanas" role="tablist">${tabs.map(([k, t]) =>
      `<button role="tab" aria-selected="${k === pestana}" data-tab="${k}">${t}</button>`).join("")}</div>
    ${cuerpo}`;
};

Vistas.carrera.montar = (c) => {
  $$(".pestanas [data-tab]").forEach((b) => b.addEventListener("click", () => (location.hash = `#/carrera/${c.id}/${b.dataset.tab}`)));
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
    const info = `${n.carga_semanal ?? "?"} hs/sem${n.regimen === "Anual" ? " · anual" : ""}${n.requiere ? ` · ${n.requiere} aprobadas` : ""}`;
    p.push(`<g class="nodo ${n.estado}" data-id="${esc(n.id)}" tabindex="0" role="checkbox" aria-checked="${n.estado === "aprobada"}"
      aria-label="${esc(n.nombre)}, ${n.estado}"><title>${esc(n.nombre)}</title>
      <rect x="${x}" y="${y}" width="${W}" height="${H}" rx="9"/>
      ${partir(n.nombre, 28).map((l, i) => `<text x="${x + 9}" y="${y + 17 + i * 14}" font-weight="600">${esc(l)}</text>`).join("")}
      <text class="info" x="${x + 9}" y="${y + H - 7}">${esc(info)}</text></g>`);
  });
  p.push("</svg>");
  return p.join("");
}

Vistas.avance = (carreras, id, grafo, av, disponibles) => `
  <div class="cabecera"><div><h1>Mi avance</h1>
    <p class="suave">Tocá una materia para marcarla como aprobada (también se marcan sus correlativas).
      Pasá el mouse para ver qué la habilita y qué destraba.</p></div></div>
  <div class="avance-layout">
    <aside class="panel-avance">
      <div class="tarjeta pad">
        ${selectorCarrera(carreras, id)}
        <div class="cifra num">${av.porcentaje_materias}%</div>
        <p class="suave" style="margin-bottom:10px">${av.materias_aprobadas} de ${av.materias_totales} materias ·
          ${av.horas_aprobadas} de ${av.horas_totales} hs (${av.porcentaje_horas}%)</p>
        ${barraAvance(av)}
        <div class="leyenda" style="margin-top:14px">
          <span class="chip ok">Aprobada</span><span class="chip info">Disponible</span><span class="chip">Bloqueada</span>
        </div>
      </div>
      <div class="tarjeta pad">
        <h3 style="margin-bottom:8px">Podés cursar ahora <span class="tenue">${disponibles.length}</span></h3>
        ${disponibles.length ? `<ul style="margin:0;padding-left:18px">${disponibles.map((m) => `<li>${esc(m)}</li>`).join("")}</ul>` : `<p class="suave">¡Nada pendiente!</p>`}
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:14px">
          <a class="btn primario chico" href="#/planificar/${esc(id)}">Planificar con esto</a>
          <button class="btn chico" id="btn-limpiar">Borrar todo</button>
        </div>
      </div>
    </aside>
    <div class="tarjeta arbol-env" id="arbol">${svgArbol(grafo.nodos, grafo.aristas)}</div>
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

function vistaSemestre(s, i) {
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
                : `${esc(m.comision)} · ${esc(m.dias)} ${esc(m.horarios_texto)}`}</div></div></li>`).join("")}</ul>`
          : `<p class="suave">Sin materias este semestre.</p>`}
        <details class="pendientes"><summary>Estado de las materias pendientes (como en el Excel)</summary>
          <div class="tabla-env" style="margin-top:8px"><table class="tabla tabla-pendientes">
            <thead><tr><th>Cursar</th><th>Disp</th><th>Materia</th><th>Días / horario</th><th>Le falta</th></tr></thead>
            <tbody>${s.pendientes.map((p) => `<tr>
              <td class="cursar">${esc(p.cursar)}</td>
              <td>${p.disponible ? `<span class="chip ok">SI</span>` : `<span class="chip">NO</span>`}</td>
              <td>${esc(p.nombre)}</td><td class="tenue">${esc(p.dias)} ${esc(p.horarios)}</td>
              <td class="tenue">${esc(p.correlativas_faltantes.join(", "))}</td></tr>`).join("")}</tbody></table></div>
        </details>
      </div>
      ${grillaSemana(s.materias, colores)}
    </div>
  </article>`;
}

Vistas.camino = (res, idx, excel) => {
  const p = res.planes[idx];
  const estimados = p.semestres.some((s) => s.fuente_oferta !== "real");
  return `
    <div class="caminos-tabs" role="tablist">${res.planes.map((q, i) => `
      <button class="camino-tab" role="tab" aria-selected="${i === idx}" data-camino="${i}">
        <b>Camino ${i + 1} · ${ESTRATEGIA[q.estrategia] || q.estrategia}</b>
        <small>${q.cantidad_semestres} semestres · ${q.finaliza ? "termina " + q.finaliza.toLowerCase() : "no se completa"}</small>
      </button>`).join("")}</div>
    <div class="resumen-plan">
      <p class="suave">${esc(p.descripcion)}</p>
      <a class="btn" href="../ejemplos-excel/${encodeURIComponent(excel)}" download>⬇ Descargar Excel</a>
    </div>
    ${p.sin_ubicar.length ? `<div class="nota error"><span>⚠</span><span><b>No se pudieron ubicar ${p.sin_ubicar.length} materias</b> con estas preferencias:
      ${p.sin_ubicar.map((m) => esc(m.nombre)).join(", ")}. Probá sumar turnos o días.</span></div>` : ""}
    ${estimados ? `<div class="nota alerta"><span>ℹ</span><span>Solo está publicada la oferta del ${res.periodo_oferta.semestre}° semestre ${res.periodo_oferta.anio}.
      Para los semestres siguientes se usa como estimación; las materias que no figuran se ubican "a confirmar".</span></div>` : ""}
    <div class="linea-tiempo">${p.semestres.map((s, i) => `
      <button class="hito" data-ir="${i}"><b>${s.semestre}° ${s.anio}</b>${s.materias.length} materia${s.materias.length === 1 ? "" : "s"}</button>`).join("")}
      ${p.finaliza ? `<span class="hito" style="background:var(--aprobada-bg);border-color:transparent"><b>🎓 Título</b>${esc(p.finaliza.toLowerCase())}</span>` : ""}
    </div>
    ${p.semestres.map(vistaSemestre).join("")}`;
};

Vistas.planificar = (carreras, id, escenarios, actual, aprobadas) => `
  <div class="cabecera"><div><h1>Planificar cursada</h1>
    <p class="suave">Contanos cómo podés cursar y te mostramos caminos posibles hasta el título.</p></div></div>
  <div class="plan-layout">
    <form class="tarjeta pad form-plan" id="form-plan" onsubmit="return false">
      <h3>Tus preferencias</h3>
      ${selectorCarrera(carreras, id, "plan-carrera")}
      <p class="tenue" style="margin:-6px 0 14px">${aprobadas} materias marcadas como aprobadas · <a href="#/avance/${esc(id)}">editar</a></p>
      <div class="campo"><span>Empiezo en</span>
        <div class="segmentado"><label><input type="radio" name="sem" value="2" checked> 2° sem. 2026</label>
          <label><input type="radio" name="sem" value="1"> 1° sem. 2027</label></div></div>
      <label class="campo"><span>Materias por semestre: <output id="out-max">3</output></span>
        <input type="range" min="1" max="6" value="3" id="max-materias" style="accent-color:var(--ungs)"></label>
      <label class="interruptor"><input type="checkbox" id="trabaja"> Trabajo (noche y sábados)</label>
      <div class="campo"><span>Turnos</span><div class="segmentado">
        <label><input type="checkbox" name="turno" value="manana" checked> Mañana</label>
        <label><input type="checkbox" name="turno" value="tarde" checked> Tarde</label>
        <label><input type="checkbox" name="turno" value="noche" checked> Noche</label></div></div>
      <div class="campo"><span>Días</span><div class="segmentado">${DIAS_CORTOS.map((d, i) =>
        `<label><input type="checkbox" name="dia" value="${i + 1}" checked> ${d}</label>`).join("")}</div></div>
      <button class="btn primario" id="btn-planificar" style="width:100%;justify-content:center">Armar caminos</button>
      <p class="tenue" style="margin-top:10px">En la maqueta se muestran caminos precalculados con la API. Elegí un perfil:</p>
      <div class="escenarios" style="margin-top:8px">${escenarios.map((e) => `
        <button type="button" class="escenario" data-escenario="${esc(e.id)}" aria-pressed="${e.id === actual}">
          <b>${esc(e.titulo)}</b>
          <small>${e.avance}% aprobado · ${e.finaliza ? "termina " + esc(e.finaliza.toLowerCase()) : `${e.sin_ubicar.length} materias sin ubicar`}</small>
        </button>`).join("")}</div>
    </form>
    <section id="resultado" aria-live="polite"></section>
  </div>`;

/* ============================================================ oferta */
Vistas.oferta = (carreras, id, of) => `
  <div class="cabecera"><div><h1>Oferta del ${of.periodo.semestre}° semestre ${of.periodo.anio}</h1>
    <p class="suave">Comisiones, días y horarios de las materias del plan.
      <a href="${esc(of.periodo.url_pdf || "#")}" target="_blank" rel="noopener">PDF oficial ↗</a></p></div></div>
  <div class="filtros">
    ${selectorCarrera(carreras, id, "of-carrera")}
    <label class="campo"><span>Materia</span><input type="search" id="of-q" placeholder="Filtrar…"></label>
    <label class="campo"><span>Día</span><select id="of-dia"><option value="">Todos</option>
      ${["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"].map((d, i) => `<option value="${i + 1}">${d}</option>`).join("")}</select></label>
    <label class="campo"><span>Turno</span><select id="of-turno"><option value="">Todos</option>
      <option value="manana">Mañana</option><option value="tarde">Tarde</option><option value="noche">Noche</option></select></label>
  </div>
  ${of.sin_oferta.length ? `<div class="nota info"><span>ℹ</span><span>Sin comisiones este semestre: ${of.sin_oferta.map((m) => esc(m.nombre)).join(", ")}.</span></div>` : ""}
  <div class="tabla-env"><table class="tabla"><thead><tr><th>Materia</th><th class="num">Comisiones</th><th>Horarios</th></tr></thead>
    <tbody id="of-cuerpo"></tbody></table></div>`;

Vistas.filasOferta = (materias, q, dia, turno) => {
  const rangos = { manana: ["07:00", "13:00"], tarde: ["13:00", "18:00"], noche: ["18:00", "23:59"] };
  const norm = (s) => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  const okClase = (c) => (!dia || c.dia === +dia) &&
    (!turno || (c.inicio && c.inicio >= rangos[turno][0] && c.fin <= rangos[turno][1]));
  const filas = materias
    .filter((m) => !q || norm(m.nombre).includes(norm(q)))
    .map((m) => ({ ...m, comisiones: m.comisiones.filter((c) => !dia && !turno ? true : c.clases.some(okClase)) }))
    .filter((m) => m.comisiones.length);
  if (!filas.length) return `<tr><td colspan="3" class="vacio">No hay comisiones con esos filtros.</td></tr>`;
  return filas.map((m) => `<tr><td><b>${esc(m.nombre)}</b></td><td class="num">${m.comisiones.length}</td><td>
    ${m.comisiones.map((c) => `<div class="comision-linea"><span class="chip ungs">${esc(c.comision)}</span>
      ${c.clases.map((cl) => cl.dia ? `<span class="chip">${esc(cl.dia_nombre)} ${cl.inicio}–${cl.fin}</span>` : `<span class="chip alerta">${esc(cl.tipo || "Sin horario")}</span>`).join("")}
      ${c.clases.some((cl) => cl.tipo === "Bimodal") ? `<span class="chip info">Bimodal</span>` : ""}</div>`).join("")}
  </td></tr>`).join("");
};

/* ============================================================ aulas y perfil */
Vistas.aulas = (periodo) => `
  <div class="cabecera"><div><h1>Aulas</h1><p class="suave">Opiniones de estudiantes sobre aulas y comisiones.</p></div></div>
  <div class="dos-col">
    <div class="tarjeta pad">
      <h2 style="margin-bottom:10px">Aulas del ${periodo.semestre}° semestre ${periodo.anio}</h2>
      <div class="vacio" style="padding:28px 8px">
        <p><b>La oferta publicada todavía no trae aulas.</b></p>
        <p class="suave" style="margin-top:6px">La UNGS publica primero la versión "sin aulas" del PDF. Cuando salga la versión
          con aulas, acá vas a ver cada aula con sus materias y su puntaje promedio.</p>
      </div>
    </div>
    <form class="tarjeta pad" id="form-resena" onsubmit="return false">
      <h2 style="margin-bottom:14px">Dejar una opinión</h2>
      <label class="campo"><span>Aula</span><input type="text" id="res-aula" placeholder="Ej. 7114" maxlength="20"></label>
      <div class="campo"><span>Puntaje</span><div class="estrellas" id="res-estrellas">${[1, 2, 3, 4, 5].map((n) =>
        `<button type="button" data-n="${n}" aria-label="${n} de 5">★</button>`).join("")}</div></div>
      <label class="campo"><span>Comentario</span><textarea id="res-texto" rows="4" maxlength="500" placeholder="Ventilación, proyector, enchufes, ruido…"></textarea></label>
      <button class="btn primario" id="btn-resena">Publicar opinión</button>
      <p class="tenue" style="margin-top:10px">Se guardaría con <code>POST /resenas</code>.</p>
    </form>
  </div>`;

Vistas.perfil = (carrera, materias, notas, av) => {
  const aprob = materias.filter((m) => m.aprobada);
  const conNota = aprob.filter((m) => notas[m.id] != null);
  const prom = conNota.length ? (conNota.reduce((s, m) => s + +notas[m.id], 0) / conNota.length).toFixed(2) : "—";
  return `
  <div class="cabecera"><div><h1>Mi perfil</h1><p class="suave">Estudiante de ejemplo · ${esc(carrera.nombre)}</p></div></div>
  <div class="datos-rapidos">
    <div class="tarjeta dato"><b class="num">${av.porcentaje_materias}%</b><span>de la carrera</span></div>
    <div class="tarjeta dato"><b class="num">${av.materias_aprobadas}/${av.materias_totales}</b><span>materias aprobadas</span></div>
    <div class="tarjeta dato"><b class="num" id="promedio">${prom}</b><span>promedio</span></div>
    <div class="tarjeta dato"><b class="num">${av.horas_aprobadas}</b><span>horas aprobadas</span></div>
  </div>
  <div class="tarjeta pad">
    <div class="cabecera" style="margin-bottom:12px"><h2>Historia académica</h2>
      <a class="btn chico" href="#/avance/${esc(carrera.id)}">Marcar materias en el árbol</a></div>
    ${aprob.length ? `<div class="tabla-env"><table class="tabla"><thead><tr><th>Materia</th><th>Estado</th><th style="width:120px">Nota</th></tr></thead>
      <tbody>${aprob.map((m) => `<tr><td>${esc(m.nombre)}</td><td><span class="chip ok">Aprobada</span></td>
        <td><input type="number" min="0" max="10" step="1" class="nota-input" data-id="${esc(m.id)}" value="${notas[m.id] ?? ""}" aria-label="Nota de ${esc(m.nombre)}"></td></tr>`).join("")}
      </tbody></table></div>` : `<div class="vacio">Todavía no marcaste materias aprobadas.</div>`}
    <p class="tenue" style="margin-top:10px">Cada nota se guardaría con <code>PUT /usuarios/{id}/materias/{materia}</code>.</p>
  </div>`;
};
