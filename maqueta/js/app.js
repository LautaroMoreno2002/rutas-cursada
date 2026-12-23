/* Router y estado de la web */
const Estado = {
  carrera: "licenciatura-en-sistemas",
  aprobadas: {},       // { carreraId: Set(ids) }  materias regularizadas o aprobadas
  cache: new Map(),
};

// Persistencia liviana en el navegador (puede no estar disponible)
const guardar = () => {
  try {
    localStorage.setItem("rutas-maqueta", JSON.stringify({
      carrera: Estado.carrera,
      aprobadas: Object.fromEntries(Object.entries(Estado.aprobadas).map(([k, v]) => [k, [...v]])),
    }));
  } catch (_) { /* sin almacenamiento: queda en memoria */ }
};
try {
  const g = JSON.parse(localStorage.getItem("rutas-maqueta") || "null");
  if (g) {
    Estado.carrera = g.carrera || Estado.carrera;
    Object.entries(g.aprobadas || {}).forEach(([k, v]) => (Estado.aprobadas[k] = new Set(v)));
  }
} catch (_) { /* nada */ }

async function cacheado(clave, fn) {
  if (!Estado.cache.has(clave)) Estado.cache.set(clave, await fn());
  return Estado.cache.get(clave);
}
const aprobadasDe = (id) => (Estado.aprobadas[id] ||= new Set());

const listaCarreras = () => cacheado("carreras", Datos.carreras);

/** Devuelve la carrera pedida o, si no tiene plan cargado, la primera que lo tenga. */
async function carreraConPlan(id) {
  const conPlan = (await listaCarreras()).filter((c) => c.plan_cargado);
  if (!conPlan.length) throw new Error("La API no tiene carreras cargadas. Mirá \"Cargar datos\" en maqueta/README.md");
  const c = conPlan.find((x) => x.id === id) || conPlan[0];
  Estado.carrera = c.id;
  return c.id;
}

const semestreSiguiente = ({ anio, semestre }) => (semestre === 1 ? { anio, semestre: 2 } : { anio: anio + 1, semestre: 1 });

function descargar(blob, nombre) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = nombre;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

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
    const carreras = await listaCarreras();
    render(Vistas.inicio(carreras), "inicio");
    Vistas.inicio.montar();
  },

  async carrera(id, pestana = "resumen") {
    const carreras = await listaCarreras();
    const c = carreras.find((x) => x.id === id);
    if (!c) return render(`<div class="vacio tarjeta">No existe esa carrera. <a href="#/">Volver</a></div>`, "inicio");
    const det = await cacheado(`det-${id}`, () => Datos.carrera(id));
    if (!c.plan_cargado) return render(Vistas.carreraSinPlan(det), "inicio");
    Estado.carrera = id;
    render(Vistas.carrera(det, pestana), "inicio");
    Vistas.carrera.montar(det);
  },

  async avance(id) {
    id = await carreraConPlan(id || Estado.carrera);
    const [carreras, det, base] = await Promise.all([
      listaCarreras(), cacheado(`det-${id}`, () => Datos.carrera(id)),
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

  async planificar(id) {
    id = await carreraConPlan(id || Estado.carrera);
    const [carreras, det, periodo] = await Promise.all([
      listaCarreras(), cacheado(`det-${id}`, () => Datos.carrera(id)), cacheado("periodo", Datos.periodo)]);
    // solo ids del plan: lo guardado en el navegador puede ser de una versión anterior
    const cursadas = det.plan_estudios.map((m) => m.id).filter((x) => aprobadasDe(id).has(x));
    const inicios = [periodo, semestreSiguiente(periodo)];
    render(Vistas.planificar(carreras, id, inicios, cursadas.length), "planificar");
    const resultado = $("#resultado");
    if (cursadas.length === det.plan_estudios.length) {
      $("#btn-planificar").disabled = true;
      resultado.innerHTML = `<div class="tarjeta vacio">🎓 Ya cursaste todas las materias del plan.</div>`;
      return;
    }

    const marcados = (nombre) => $$(`input[name=${nombre}]:checked`).map((c) => c.value);
    const armarPedido = () => {
      const turnos = marcados("turno"), dias = marcados("dia").map(Number);
      if (!turnos.length || !dias.length) return null;
      const inicio = inicios[+marcados("inicio")[0]];
      return { aprobadas: cursadas, preferencias: {
        inicio_anio: inicio.anio, inicio_semestre: inicio.semestre,
        max_materias: +$("#max-materias").value, trabaja: $("#trabaja").checked, turnos, dias } };
    };

    const mostrar = (res, pedido, camino = 0) => {
      resultado.innerHTML = Vistas.camino(res, camino);
      $$("[data-camino]", resultado).forEach((b) => b.addEventListener("click", () => mostrar(res, pedido, +b.dataset.camino)));
      $$("[data-ir]", resultado).forEach((b) => b.addEventListener("click", () => $(`#sem-${b.dataset.ir}`).scrollIntoView({ behavior: "smooth", block: "start" })));
      $("#btn-excel").addEventListener("click", async (e) => {
        const boton = e.currentTarget;
        boton.disabled = true;
        try { descargar(await Datos.excel(id, pedido), `rutas-${id}.xlsx`); } catch (err) { toast(err.message); }
        boton.disabled = false;
      });
    };

    const calcular = async () => {
      const pedido = armarPedido();
      if (!pedido) return toast("Elegí al menos un turno y un día");
      $("#btn-planificar").disabled = true;
      resultado.innerHTML = `<div class="tarjeta vacio">Armando caminos…</div>`;
      try {
        const res = await Datos.planificar(id, pedido);
        if (resultado.isConnected) mostrar(res, pedido);
      } catch (err) {
        resultado.innerHTML = `<div class="nota error"><span>⚠</span><span>${esc(err.message)}</span></div>`;
      }
      if (resultado.isConnected) $("#btn-planificar").disabled = false;
    };

    $("#plan-carrera").addEventListener("change", (e) => (location.hash = `#/planificar/${e.target.value}`));
    $("#max-materias").addEventListener("input", (e) => ($("#out-max").textContent = e.target.value));
    $("#trabaja").addEventListener("change", (e) => {
      if (e.target.checked) $$("input[name=turno]").forEach((c) => (c.checked = c.value === "noche"));
    });
    $("#btn-planificar").addEventListener("click", calcular);
    calcular();     // primer resultado con las preferencias por defecto
  },

  async oferta(id) {
    id = await carreraConPlan(id || Estado.carrera);
    const [carreras, of] = await Promise.all([listaCarreras(), cacheado(`of-${id}`, () => Datos.oferta(id))]);
    render(Vistas.oferta(carreras, id, of), "oferta");
    const pintar = () => ($("#of-cuerpo").innerHTML = Vistas.filasOferta(of.materias, $("#of-q").value, $("#of-dia").value, $("#of-turno").value));
    ["#of-q", "#of-dia", "#of-turno"].forEach((s) => $(s).addEventListener("input", pintar));
    $("#of-carrera").addEventListener("change", (e) => (location.hash = `#/oferta/${e.target.value}`));
    pintar();
  },

  async aulas() {
    const [periodo, aulas] = await Promise.all([cacheado("periodo", Datos.periodo), cacheado("aulas", Datos.aulas)]);
    render(Vistas.aulas(periodo, aulas), "aulas");
  },

  async perfil() {
    const id = await carreraConPlan(Estado.carrera);
    const [det, base] = await Promise.all([
      cacheado(`det-${id}`, () => Datos.carrera(id)), cacheado(`cor-${id}`, () => Datos.correlativas(id))]);
    const aprob = aprobadasDe(id);
    render(Vistas.perfil(det, det.plan_estudios.filter((m) => aprob.has(m.id)), calcularGrafo(base, det, aprob).av), "perfil");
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
Datos.periodo().then((p) => ($("#pie-periodo").textContent = `${p.semestre}° semestre ${p.anio}`)).catch(() => {});   // si la API no responde, el error lo muestra navegar()

navegar();
