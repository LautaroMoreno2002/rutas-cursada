/* Router y estado de la maqueta */
const Estado = {
  carrera: "licenciatura-en-sistemas",
  aprobadas: {},       // { carreraId: Set(ids) }
  notas: {},           // { materiaId: nota }
  escenario: "ultimo-tramo-trabaja",
  camino: 0,
  cache: new Map(),
};

// Persistencia liviana en el navegador (puede no estar disponible)
const guardar = () => {
  try {
    localStorage.setItem("rutas-maqueta", JSON.stringify({
      carrera: Estado.carrera, notas: Estado.notas,
      aprobadas: Object.fromEntries(Object.entries(Estado.aprobadas).map(([k, v]) => [k, [...v]])),
    }));
  } catch (_) { /* sin almacenamiento: queda en memoria */ }
};
try {
  const g = JSON.parse(localStorage.getItem("rutas-maqueta") || "null");
  if (g) {
    Estado.carrera = g.carrera || Estado.carrera;
    Estado.notas = g.notas || {};
    Object.entries(g.aprobadas || {}).forEach(([k, v]) => (Estado.aprobadas[k] = new Set(v)));
  }
} catch (_) { /* nada */ }

async function cacheado(clave, fn) {
  if (!Estado.cache.has(clave)) Estado.cache.set(clave, await fn());
  return Estado.cache.get(clave);
}
const aprobadasDe = (id) => (Estado.aprobadas[id] ||= new Set());

/** Recalcula estados y avance en el cliente (como hace GET /carreras/{id}/correlativas). */
function calcularGrafo(base, detalle, aprobadas) {
  const plan = new Map(detalle.plan_estudios.map((m, i) => [m.id, { ...m, orden: i }]));
  const nodos = base.nodos.map((n) => {
    const m = plan.get(n.id);
    const reqs = m.correlativas.map((c) => c.id);
    const estado = aprobadas.has(n.id) ? "aprobada"
      : reqs.every((r) => aprobadas.has(r)) && (m.requiere_cantidad_materias || 0) <= aprobadas.size ? "disponible" : "bloqueada";
    return { ...n, estado, orden: m.orden, requiere: m.requiere_cantidad_materias };
  });
  const tot = detalle.plan_estudios;
  const ok = tot.filter((m) => aprobadas.has(m.id));
  const hT = tot.reduce((s, m) => s + (m.carga_total || 0), 0), hA = ok.reduce((s, m) => s + (m.carga_total || 0), 0);
  const av = {
    materias_aprobadas: ok.length, materias_totales: tot.length,
    porcentaje_materias: tot.length ? +(100 * ok.length / tot.length).toFixed(1) : 0,
    horas_aprobadas: hA, horas_totales: hT, porcentaje_horas: hT ? +(100 * hA / hT).toFixed(1) : 0,
  };
  return { nodos, aristas: base.aristas, av, disponibles: nodos.filter((n) => n.estado === "disponible").map((n) => n.nombre) };
}

/* ------------------------------------------------------------ rutas */
const rutas = {
  async inicio() {
    const carreras = await cacheado("carreras", Datos.carreras);
    render(Vistas.inicio(carreras), "inicio");
    Vistas.inicio.montar();
  },

  async carrera(id, pestana = "resumen") {
    const carreras = await cacheado("carreras", Datos.carreras);
    const c = carreras.find((x) => x.id === id);
    if (!c) return render(`<div class="vacio tarjeta">No existe esa carrera. <a href="#/">Volver</a></div>`, "inicio");
    if (!Datos.tienePlan(id)) return render(Vistas.carreraSinPlan(c), "inicio");
    const det = await cacheado(`det-${id}`, () => Datos.carrera(id));
    Estado.carrera = id;
    render(Vistas.carrera(det, pestana), "inicio");
    Vistas.carrera.montar(det);
  },

  async avance(id = Estado.carrera) {
    if (!Datos.tienePlan(id)) id = "licenciatura-en-sistemas";
    Estado.carrera = id;
    const [carreras, det, base] = await Promise.all([
      cacheado("carreras", Datos.carreras), cacheado(`det-${id}`, () => Datos.carrera(id)),
      cacheado(`cor-${id}`, () => Datos.correlativas(id))]);
    const aprob = aprobadasDe(id);
    const g = calcularGrafo(base, det, aprob);
    render(Vistas.avance(carreras, id, g, g.av, g.disponibles), "avance");

    $("#sel-carrera").addEventListener("change", (e) => (location.hash = `#/avance/${e.target.value}`));
    $("#btn-limpiar").addEventListener("click", () => { aprob.clear(); guardar(); rutas.avance(id); });
    const arbol = $("#arbol");
    const scroll = { x: arbol.scrollLeft, y: arbol.scrollTop };
    const vecinos = (n, atras) => {
      const res = new Set(), pila = [n];
      while (pila.length) {
        const x = pila.pop();
        base.aristas.forEach((a) => {
          const [de, a2] = atras ? [a.hasta, a.desde] : [a.desde, a.hasta];
          if (de === x && !res.has(a2)) { res.add(a2); pila.push(a2); }
        });
      }
      return res;
    };
    $$(".nodo", arbol).forEach((n) => {
      const mid = n.dataset.id;
      const alternar = () => {
        if (aprob.has(mid)) [mid, ...vecinos(mid, false)].forEach((x) => aprob.delete(x));
        else [mid, ...vecinos(mid, true)].forEach((x) => aprob.add(x));
        guardar();
        const sx = arbol.scrollLeft, sy = arbol.scrollTop;
        rutas.avance(id).then(() => { $("#arbol").scrollLeft = sx; $("#arbol").scrollTop = sy; $(`.nodo[data-id="${mid}"]`)?.focus(); });
      };
      n.addEventListener("click", alternar);
      n.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); alternar(); } });
      const marcar = (on) => {
        arbol.classList.toggle("foco", on);
        $$(".marcado,.marcada", arbol).forEach((x) => x.classList.remove("marcado", "marcada"));
        if (!on) return;
        const set = new Set([mid, ...vecinos(mid, true), ...vecinos(mid, false)]);
        set.forEach((x) => $(`.nodo[data-id="${x}"]`, arbol)?.classList.add("marcado"));
        $$(".arista", arbol).forEach((a) => set.has(a.dataset.d) && set.has(a.dataset.h) && a.classList.add("marcada"));
      };
      n.addEventListener("mouseenter", () => marcar(true));
      n.addEventListener("mouseleave", () => marcar(false));
      n.addEventListener("focus", () => marcar(true));
      n.addEventListener("blur", () => marcar(false));
    });
    arbol.scrollLeft = scroll.x;
  },

  async planificar(id = Estado.carrera) {
    if (!Datos.tienePlan(id)) id = "licenciatura-en-sistemas";
    Estado.carrera = id;
    const [carreras, escenarios] = await Promise.all([cacheado("carreras", Datos.carreras), cacheado("esc", Datos.escenarios)]);
    const deCarrera = escenarios.filter((e) => e.carrera === id);
    if (!deCarrera.some((e) => e.id === Estado.escenario)) Estado.escenario = deCarrera[0]?.id;
    render(Vistas.planificar(carreras, id, escenarios, Estado.escenario, aprobadasDe(id).size), "planificar");

    const mostrar = async (escId) => {
      Estado.escenario = escId;
      const e = escenarios.find((x) => x.id === escId);
      $$(".escenario").forEach((b) => b.setAttribute("aria-pressed", b.dataset.escenario === escId));
      const res = await cacheado(`esc-${escId}`, () => Datos.escenario(escId));
      // reflejar en el formulario las preferencias del escenario
      const pref = res.pedido.preferencias;
      $("#max-materias").value = pref.max_materias ?? 3;
      $("#out-max").textContent = $("#max-materias").value;
      $("#trabaja").checked = !!pref.trabaja;
      const turnos = pref.turnos?.length ? pref.turnos : pref.trabaja ? ["noche"] : ["manana", "tarde", "noche"];
      $$("input[name=turno]").forEach((c) => (c.checked = turnos.includes(c.value)));
      if (e.carrera !== $("#plan-carrera").value) $("#plan-carrera").value = e.carrera;
      const pintar = () => {
        $("#resultado").innerHTML = `<div class="nota info"><span>👤</span><span><b>${esc(res.titulo)}</b> · ${res.avance.porcentaje_materias}% aprobado</span></div>`
          + Vistas.camino(res, Estado.camino, e.excel);
        $$("[data-camino]").forEach((b) => b.addEventListener("click", () => { Estado.camino = +b.dataset.camino; pintar(); }));
        $$("[data-ir]").forEach((b) => b.addEventListener("click", () => $(`#sem-${b.dataset.ir}`).scrollIntoView({ behavior: "smooth", block: "start" })));
      };
      Estado.camino = Math.min(Estado.camino, res.planes.length - 1);
      pintar();
    };

    $$(".escenario").forEach((b) => b.addEventListener("click", () => { Estado.camino = 0; mostrar(b.dataset.escenario); }));
    $("#plan-carrera").addEventListener("change", (e) => (location.hash = `#/planificar/${e.target.value}`));
    $("#max-materias").addEventListener("input", (e) => ($("#out-max").textContent = e.target.value));
    $("#trabaja").addEventListener("change", (e) => {
      if (e.target.checked) $$("input[name=turno]").forEach((c) => (c.checked = c.value === "noche"));
    });
    $("#btn-planificar").addEventListener("click", () => {
      const turnos = $$("input[name=turno]:checked").map((c) => c.value);
      const max = +$("#max-materias").value;
      const trabaja = $("#trabaja").checked;
      // elegir el escenario precalculado más parecido (en producción: POST /planificar)
      const candidatos = escenarios.filter((x) => x.carrera === id);
      const puntaje = async (x) => {
        const p = (await cacheado(`esc-${x.id}`, () => Datos.escenario(x.id))).pedido.preferencias;
        const t = p.turnos?.length ? p.turnos : p.trabaja ? ["noche"] : ["manana", "tarde", "noche"];
        return (p.max_materias === max) + 2 * (!!p.trabaja === trabaja) + 2 * (t.sort().join() === turnos.sort().join());
      };
      Promise.all(candidatos.map(puntaje)).then((ps) => {
        const mejor = candidatos[ps.indexOf(Math.max(...ps))];
        toast("Maqueta: se muestra el camino precalculado más parecido a tus preferencias");
        Estado.camino = 0;
        mostrar(mejor.id);
      });
    });
    if (Estado.escenario) mostrar(Estado.escenario);
    else $("#resultado").innerHTML = `<div class="tarjeta vacio">No hay caminos precalculados para esta carrera.</div>`;
  },

  async oferta(id = Estado.carrera) {
    if (!Datos.tienePlan(id)) id = "licenciatura-en-sistemas";
    Estado.carrera = id;
    const [carreras, of] = await Promise.all([cacheado("carreras", Datos.carreras), cacheado(`of-${id}`, () => Datos.oferta(id))]);
    render(Vistas.oferta(carreras, id, of), "oferta");
    const pintar = () => ($("#of-cuerpo").innerHTML = Vistas.filasOferta(of.materias, $("#of-q").value, $("#of-dia").value, $("#of-turno").value));
    ["#of-q", "#of-dia", "#of-turno"].forEach((s) => $(s).addEventListener("input", pintar));
    $("#of-carrera").addEventListener("change", (e) => (location.hash = `#/oferta/${e.target.value}`));
    pintar();
  },

  async aulas() {
    const periodo = await cacheado("periodo", Datos.periodo);
    render(Vistas.aulas(periodo), "aulas");
    let puntaje = 0;
    $$("#res-estrellas button").forEach((b) => b.addEventListener("click", () => {
      puntaje = +b.dataset.n;
      $$("#res-estrellas button").forEach((x) => x.classList.toggle("on", +x.dataset.n <= puntaje));
    }));
    $("#btn-resena").addEventListener("click", () => {
      if (!$("#res-aula").value.trim() || !puntaje) return toast("Completá el aula y el puntaje");
      toast("Maqueta: la opinión se enviaría a la API (POST /resenas)");
    });
  },

  async perfil() {
    const id = Datos.tienePlan(Estado.carrera) ? Estado.carrera : "licenciatura-en-sistemas";
    const det = await cacheado(`det-${id}`, () => Datos.carrera(id));
    const base = await cacheado(`cor-${id}`, () => Datos.correlativas(id));
    const aprob = aprobadasDe(id);
    const g = calcularGrafo(base, det, aprob);
    const materias = det.plan_estudios.map((m) => ({ ...m, aprobada: aprob.has(m.id) }));
    render(Vistas.perfil(det, materias, Estado.notas, g.av), "perfil");
    $$(".nota-input").forEach((inp) => inp.addEventListener("change", () => {
      const v = inp.value === "" ? null : Math.max(0, Math.min(10, +inp.value));
      if (v === null) delete Estado.notas[inp.dataset.id]; else Estado.notas[inp.dataset.id] = v;
      guardar();
      const con = materias.filter((m) => m.aprobada && Estado.notas[m.id] != null);
      $("#promedio").textContent = con.length ? (con.reduce((s, m) => s + Estado.notas[m.id], 0) / con.length).toFixed(2) : "—";
    }));
  },
};

/* ------------------------------------------------------------ infraestructura */
function render(html, seccion) {
  const main = $("#contenido");
  main.innerHTML = html;
  $$("nav a").forEach((a) => a.classList.toggle("activo", a.dataset.ruta === seccion));
  $("#nav").classList.remove("abierto");
  $(".menu-btn").setAttribute("aria-expanded", "false");
}

async function navegar() {
  const [, ruta = "", ...args] = (location.hash || "#/").split("/");
  const fn = { "": rutas.inicio, carrera: rutas.carrera, avance: rutas.avance, planificar: rutas.planificar,
               oferta: rutas.oferta, aulas: rutas.aulas, perfil: rutas.perfil }[ruta] || rutas.inicio;
  try {
    await fn(...args.map(decodeURIComponent));
    window.scrollTo(0, 0);
  } catch (e) {
    console.error(e);
    render(`<div class="tarjeta vacio"><h2>No se pudo cargar esta sección</h2><p class="suave" style="margin-top:6px">${esc(e.message)}</p></div>`, "");
  }
}

$(".menu-btn").addEventListener("click", () => {
  const abierto = $("#nav").classList.toggle("abierto");
  $(".menu-btn").setAttribute("aria-expanded", abierto);
});
window.addEventListener("hashchange", navegar);
Datos.periodo().then((p) => ($("#pie-periodo").textContent = `${p.semestre}° semestre ${p.anio}`)).catch(() => {});

// Primera visita: precargar el ejemplo "último tramo" para que el árbol no arranque vacío
if (!Object.keys(Estado.aprobadas).length && window.DATOS) {
  const esc0 = window.DATOS["escenarios/ultimo-tramo-trabaja"];
  if (esc0) Estado.aprobadas["licenciatura-en-sistemas"] = new Set(esc0.pedido.aprobadas);
}
navegar();
