/* Router, sesión y estado de la web.
 * Cada ruta pide sus datos y devuelve { html, seccion, montar }: recién ahí se dibuja, y solo si el
 * usuario no se fue a otra pantalla mientras tanto. */
const Estado = {
  usuario: null,       // lo que devuelve GET /yo
  carrera: null,       // última carrera que se miró
  marcarComo: "regular",   // cómo quedan las materias que se marcan: "regular" o "aprobada"
  cache: new Map(),
};

async function cacheado(clave, fn) {
  if (!Estado.cache.has(clave)) Estado.cache.set(clave, await fn());
  return Estado.cache.get(clave);
}
const listaCarreras = () => cacheado("carreras", Datos.carreras);
const detalle = (id) => cacheado(`det-${id}`, () => Datos.carrera(id));
const periodoActual = () => cacheado("periodo", Datos.periodo);

/** Devuelve la carrera pedida o, si no tiene plan cargado, la primera del usuario que lo tenga. */
async function carreraConPlan(id) {
  const conPlan = (await listaCarreras()).filter((c) => c.plan_cargado);
  if (!conPlan.length) throw new Error("La API no tiene carreras cargadas. Mirá \"Cargar datos\" en maqueta/README.md");
  const elegida = [id, Estado.carrera, ...Estado.usuario.carreras].find((x) => conPlan.some((c) => c.id === x));
  return (Estado.carrera = elegida || conPlan[0].id);
}
/** Para los selectores: las carreras del usuario, y la que está mirando si no es suya. */
const carrerasDelSelector = async (actual) => (await listaCarreras())
  .filter((c) => c.plan_cargado && (Estado.usuario.carreras.includes(c.id) || c.id === actual));

const semestreSiguiente = ({ anio, semestre }) => (semestre === 1 ? { anio, semestre: 2 } : { anio: anio + 1, semestre: 1 });

function descargar(blob, nombre) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = nombre;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

/** Para botones que llaman a la API: se bloquean mientras tanto y, si falla, lo avisan. */
const conBoton = (accion) => async (e) => {
  const boton = e.currentTarget;
  boton.disabled = true;
  try { await accion(); } catch (err) { toast(err.message); }
  boton.disabled = false;
};

/** Muestra un formulario en el <dialog>. Se cierra cuando `guardar` termina bien; si falla, el motivo queda a la vista. */
function abrirDialogo(html, guardar) {
  const dlg = $("#dlg");
  dlg.innerHTML = html;
  $("[data-cancelar]", dlg).addEventListener("click", () => dlg.close());
  alEnviar($("form", dlg), async (f) => { await guardar(f); dlg.close(); });
  dlg.showModal();
  return $("form", dlg);
}

/* ------------------------------------------------------------ materias cursadas */
const esCursada = (m) => m?.estado === "aprobada" || m?.estado === "regular";
const cursadasDe = (det) => new Set(det.plan_estudios.map((m) => m.id).filter((id) => esCursada(Estado.usuario.materias[id])));

/** Correlativas de `id` (atras = true) o materias que dependen de ella, en cadena. */
function relacionadas(det, id, atras) {
  const previas = new Map(det.plan_estudios.map((m) => [m.id, m.correlativas.map((c) => c.id)]));
  const directas = (x) => (atras ? previas.get(x) || [] : [...previas].filter(([, reqs]) => reqs.includes(x)).map(([m]) => m));
  const res = new Set(), pila = [id];
  while (pila.length) directas(pila.pop()).forEach((x) => { if (!res.has(x)) { res.add(x); pila.push(x); } });
  return res;
}

let cola = Promise.resolve(), guardados = 0;
/** Marca o desmarca una materia. Se ve al instante y se guarda en la API, en orden. */
function alternarCursada(det, id) {
  const ids = cursadasDe(det), marcar = !ids.has(id);
  const extra = [...relacionadas(det, id, marcar)].filter((x) => ids.has(x) !== marcar);
  [id, ...extra].forEach((x) => (marcar ? ids.add(x) : ids.delete(x)));
  if (extra.length) toast(marcar ? `También se marcaron sus correlativas (${extra.length})` : `También se desmarcaron las que dependen de ella (${extra.length})`);
  guardarCursadas(det, ids);
}
function guardarCursadas(det, ids) {
  const mias = Estado.usuario.materias, estado = Estado.marcarComo;
  det.plan_estudios.forEach(({ id }) => {
    if (!ids.has(id)) { if (esCursada(mias[id])) delete mias[id]; } else if (!esCursada(mias[id])) mias[id] = { estado };
  });
  guardar(() => Datos.guardarCursadas(det.id, [...ids], estado));
}
/** Guarda en orden: cada pedido espera al anterior. `pedido` devuelve el usuario actualizado. */
function guardar(pedido) {
  const n = ++guardados;
  return (cola = cola.then(pedido)
    .then((u) => { if (n === guardados) Estado.usuario = u; })
    .catch(async (e) => {
      if (e.status === 401) return cerrarSesion("Tu sesión venció. Ingresá de nuevo.");
      toast(`No se pudo guardar. ${e.message}`);
      try { Estado.usuario = await Datos.yo(); navegar({ arriba: false }); } catch (_) { /* sigue sin conexión */ }
    }));
}

/** Para quien ya cursó casi todo: marca el plan entero y después saca las que le faltan. */
function marcarTodas(det) {
  const n = cursadasDe(det).size, total = det.plan_estudios.length;
  if (n && n < total && !confirm(`Ya tenés ${n} materias marcadas. ¿Marcar las ${total} de ${det.nombre}?`)) return false;
  guardarCursadas(det, new Set(det.plan_estudios.map((m) => m.id)));
  toast("Marcamos todas. Ahora sacá las que no cursaste.");
  return true;
}
function desmarcarTodas(det) {
  if (!confirm(`¿Desmarcar todas las materias de ${det.nombre}?`)) return false;
  guardarCursadas(det, new Set());
  return true;
}

/** Recalcula estados y avance en el cliente (como hace GET /carreras/{id}/correlativas). */
function calcularGrafo(base, det, cursadas, periodo) {
  const plan = new Map(det.plan_estudios.map((m, i) => [m.id, { ...m, orden: i }]));
  const nodos = base.nodos.map((n) => {
    const m = plan.get(n.id);
    const habilitada = m.correlativas.every((c) => cursadas.has(c.id)) && (m.requiere_cantidad_materias || 0) <= cursadas.size;
    // las anuales solo abren inscripción en el 1° semestre
    const espera = habilitada && m.regimen === "Anual" && periodo.semestre === 2;
    const estado = cursadas.has(n.id) ? "aprobada" : habilitada && !espera ? "disponible" : "bloqueada";
    const regular = Estado.usuario.materias[n.id]?.estado === "regular";
    return { ...n, estado, regular, espera, orden: m.orden, requiere: m.requiere_cantidad_materias };
  });
  const suma = (lista) => lista.reduce((s, m) => s + (m.carga_total || 0), 0);
  const tot = det.plan_estudios, ok = tot.filter((m) => cursadas.has(m.id)), hT = suma(tot), hA = suma(ok);
  const av = {
    materias_aprobadas: ok.length, materias_totales: tot.length,
    porcentaje_materias: tot.length ? +(100 * ok.length / tot.length).toFixed(1) : 0,
    horas_aprobadas: hA, horas_totales: hT, porcentaje_horas: hT ? +(100 * hA / hT).toFixed(1) : 0,
  };
  const nombres = (f) => nodos.filter(f).map((n) => n.nombre);
  return { nodos, aristas: base.aristas, av, disponibles: nombres((n) => n.estado === "disponible"),
           enPrimerSemestre: nombres((n) => n.espera && n.estado !== "aprobada") };
}

/* ------------------------------------------------------------ rutas */
const rutas = {
  async inicio() {
    const carreras = await listaCarreras();
    await cola;
    // si una ruta no se puede leer, la pantalla se muestra igual
    const conRuta = Estado.usuario.carreras.filter((id) => Estado.usuario.rutas[id]);
    const elegidas = (await Promise.all(conRuta.map((id) => Datos.ruta(id, "elegida").then((r) => [id, r], () => null)))).filter(Boolean);
    return { html: Vistas.inicio(carreras, Estado.usuario, elegidas), seccion: "inicio", montar: Vistas.inicio.montar };
  },

  async carrera(id, pestana = "resumen") {
    const c = (await listaCarreras()).find((x) => x.id === id);
    if (!c) return { html: `<div class="vacio tarjeta">No existe esa carrera. <a href="#/">Volver</a></div>`, seccion: "inicio" };
    const det = await detalle(id);
    if (!c.plan_cargado) return { html: Vistas.carreraSinPlan(det), seccion: "inicio" };
    Estado.carrera = id;
    return { html: Vistas.carrera(det, pestana, Estado.usuario.carreras.includes(id)), seccion: "inicio", montar() {
      $("#agregar-carrera")?.addEventListener("click", async () => {
        try {
          Estado.usuario = await Datos.cambiarCuenta({ carreras: [...Estado.usuario.carreras, id] });
          toast(`Agregamos ${c.nombre} a tus carreras`);
          navegar({ arriba: false });
        } catch (e) { toast(e.message); }
      });
    } };
  },

  async avance(id) {
    id = await carreraConPlan(id);
    const [carreras, det, base, periodo] = await Promise.all([
      carrerasDelSelector(id), detalle(id), cacheado(`cor-${id}`, () => Datos.correlativas(id)), periodoActual()]);
    const g = calcularGrafo(base, det, cursadasDe(det), periodo);
    return { html: Vistas.avance(carreras, id, g), seccion: "avance", montar() {
      $("#sel-carrera").addEventListener("change", (e) => (location.hash = `#/avance/${e.target.value}`));
      $("#btn-todas").addEventListener("click", () => marcarTodas(det) && navegar({ arriba: false }));
      $("#btn-limpiar").addEventListener("click", () => desmarcarTodas(det) && navegar({ arriba: false }));
      const arbol = $("#arbol");
      $$(".nodo", arbol).forEach((n) => {
        const mid = n.dataset.id;
        const alternar = async () => {
          const { scrollLeft, scrollTop } = arbol, antes = new Map(g.nodos.map((x) => [x.id, x.estado]));
          alternarCursada(det, mid);
          await navegar({ arriba: false });
          if (!$("#arbol")) return;
          Object.assign($("#arbol"), { scrollLeft, scrollTop });
          animarAvance($(".panel-avance"), g.av.porcentaje_materias);
          // se destacan las que cambiaron: la marcada, sus correlativas y las que se destrabaron
          $$(".nodo", $("#arbol")).forEach((x) => x.classList.toggle("cambio", !x.classList.contains(antes.get(x.dataset.id))));
          $(`.nodo[data-id="${mid}"]`)?.focus({ preventScroll: true });
        };
        n.addEventListener("click", alternar);
        n.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); alternar(); } });
        const marcar = (on) => {
          arbol.classList.toggle("foco", on);
          $$(".marcado,.marcada", arbol).forEach((x) => x.classList.remove("marcado", "marcada"));
          if (!on) return;
          const set = new Set([mid, ...relacionadas(det, mid, true), ...relacionadas(det, mid, false)]);
          $$(".nodo", arbol).forEach((x) => x.classList.toggle("marcado", set.has(x.dataset.id)));
          $$(".arista", arbol).forEach((a) => set.has(a.dataset.d) && set.has(a.dataset.h) && a.classList.add("marcada"));
        };
        n.addEventListener("mouseenter", () => marcar(true));
        n.addEventListener("mouseleave", () => marcar(false));
        n.addEventListener("focus", () => marcar(true));
        n.addEventListener("blur", () => marcar(false));
      });
    } };
  },

  async notas(id) {
    id = await carreraConPlan(id);
    await cola;       // que el promedio incluya lo último que se marcó
    const [carreras, det, periodo, avances] = await Promise.all([carrerasDelSelector(id), detalle(id), periodoActual(), Datos.avance()]);
    return { html: Vistas.notas(carreras, det, Estado.usuario, periodo, avances.find((a) => a.carrera_id === id)), seccion: "notas", montar() {
      $("#sel-carrera").addEventListener("change", (e) => (location.hash = `#/notas/${e.target.value}`));
      $("#anios-regularidad")?.addEventListener("change", async (e) => {
        const anios_regularidad = +e.target.value;
        await guardar(() => Datos.cambiarCuenta({ anios_regularidad }));
        navegar({ arriba: false });
      });
      $("#btn-aprobar")?.addEventListener("click", async () => {
        if (!confirm("¿Pasar a aprobadas todas las regularizadas de esta carrera?")) return;
        await guardar(() => Datos.aprobarRegularizadas(id));
        navegar({ arriba: false });
      });
      const tabla = $("#tabla-notas");
      if (!tabla) return;
      const filtrar = () => $$("tr", tabla).forEach((f) => f.classList.toggle("oculto", $("#solo-finales").checked && $("[name=estado]", f).value !== "regular"));
      $("#solo-finales").addEventListener("change", filtrar);
      tabla.addEventListener("change", async (e) => {
        const fila = e.target.closest("tr"), mid = fila.dataset.id, campo = (n) => $(`[name=${n}]`, fila);
        campo("nota").disabled = campo("estado").value !== "aprobada";
        if (!campo("nota").reportValidity()) return;
        const [anio, semestre] = campo("cuando").value.split("-").map(Number);
        const m = { ...Estado.usuario.materias[mid], estado: campo("estado").value, anio: anio || null, semestre: semestre || null,
                    nota: campo("nota").disabled || !campo("nota").value ? null : +campo("nota").value };
        if (campo("nota").disabled) campo("nota").value = "";
        await guardar(() => Datos.guardarMateria(mid, m));
        const nuevo = (await Datos.avance()).find((a) => a.carrera_id === id);
        if (!tabla.isConnected) return;
        if (nuevo) $("#resumen-notas").innerHTML = Vistas.resumenNotas(nuevo);
        $(".vence", fila).innerHTML = chipVence(Estado.usuario.materias[mid] || {}, Estado.usuario.anios_regularidad, periodo);
      });
    } };
  },

  async planificar(id) {
    id = await carreraConPlan(id);
    const [carreras, det, periodo] = await Promise.all([carrerasDelSelector(id), detalle(id), periodoActual()]);
    const cursadas = [...cursadasDe(det)];
    const inicios = [periodo, semestreSiguiente(periodo)];
    return { html: Vistas.planificar(carreras, id, inicios, cursadas.length, Estado.usuario.preferencias, periodo), seccion: "planificar", montar() {
      const form = $("#form-plan"), resultado = $("#resultado"), boton = $("#btn-planificar");
      $("#sel-carrera").addEventListener("change", (e) => (location.hash = `#/planificar/${e.target.value}`));
      montarPreferencias(form);
      if (cursadas.length === det.plan_estudios.length) {
        boton.disabled = true;
        resultado.innerHTML = `<div class="tarjeta vacio">🎓 Ya cursaste todas las materias del plan.</div>`;
        return;
      }

      const mostrar = (res, pedido, camino = 0) => {
        resultado.innerHTML = Vistas.camino(res, camino);
        $$("[data-camino]", resultado).forEach((b) => b.addEventListener("click", () => mostrar(res, pedido, +b.dataset.camino)));
        $$("[data-ir]", resultado).forEach((b) => b.addEventListener("click", () => $(`#sem-${b.dataset.ir}`).scrollIntoView({ behavior: "smooth", block: "start" })));
        $$("[data-sugerencia]", resultado).forEach((b) => b.addEventListener("click", () => {
          const { cambios } = res.objetivo.sugerencias[+b.dataset.sugerencia];
          $("#campos-plan").innerHTML = camposPreferencias({ ...pedido.preferencias, ...cambios }, periodo);
          montarPreferencias(form);
          calcular();
        }));
        $("#btn-excel").addEventListener("click", conBoton(async () => descargar(await Datos.excel(id, pedido), `rutas-${id}.xlsx`)));
        const guardarCamino = (elegir) => conBoton(async () => {
          await cola;     // la ruta se guarda con lo último que se marcó
          const materias = res.planes[camino].semestres.flatMap((s) => s.materias.filter((m) => !m.continuacion)
            .map((m) => ({ id: m.id, anio: s.anio, semestre: s.semestre, comision: m.clave })));
          if (!materias.length) throw new Error("Este camino no tiene materias: probá con otros horarios");
          const nombre = ESTRATEGIA[res.planes[camino].estrategia] || "Mi ruta";
          const nueva = await Datos.crearRuta(id, { nombre, preferencias: pedido.preferencias, materias, elegir });
          Estado.usuario = await Datos.yo();
          toast(nueva.elegida ? "Guardada como tu ruta elegida" : "Ruta guardada. Ya podés modificarla");
          location.hash = `#/rutas/${id}/${nueva.id}`;
        });
        $("#btn-elegir").addEventListener("click", guardarCamino(true));
        $("#btn-modificar").addEventListener("click", guardarCamino(false));
      };
      const calcular = async (e) => {
        e?.preventDefault();
        let pedido;
        try {
          const inicio = inicios[+form.inicio.value];
          pedido = { aprobadas: cursadas, preferencias: { ...leerPreferencias(form), inicio_anio: inicio.anio, inicio_semestre: inicio.semestre } };
        } catch (err) { return toast(err.message); }
        boton.disabled = true;
        resultado.innerHTML = `<div class="tarjeta">${cargando("Armando caminos…")}</div>`;
        try {
          mostrar(await Datos.planificar(id, pedido), pedido);
        } catch (err) {
          resultado.innerHTML = `<div class="nota error"><span>⚠</span><span>${esc(err.message)}</span></div>`;
        }
        boton.disabled = false;
      };
      form.addEventListener("submit", calcular);
      calcular();     // primer resultado con las preferencias guardadas
    } };
  },

  async rutas(id, cual) {
    id = await carreraConPlan(id);
    await cola;
    const [carreras, det, periodo] = await Promise.all([carrerasDelSelector(id), detalle(id), periodoActual()]);
    const elegirCarrera = (e) => (location.hash = `#/rutas/${e.target.value}`);
    const inicios = [periodo, semestreSiguiente(periodo)];
    /** Va a otra ruta (o a la elegida) con los datos del usuario al día. */
    const abrir = async (ruta = "") => {
      Estado.usuario = await Datos.yo();
      const hash = `#/rutas/${id}/${ruta}`;
      if (location.hash === hash) navegar(); else location.hash = hash;
    };
    const nueva = () => abrirDialogo(Vistas.nombreRuta("Mi ruta", inicios), async (f) => {
      const inicio = inicios[+f.inicio.value];
      const preferencias = { ...Estado.usuario.preferencias, inicio_anio: inicio.anio, inicio_semestre: inicio.semestre };
      await abrir((await Datos.crearRuta(id, { nombre: f.nombre.value, preferencias, elegir: false })).id);
    });
    if (!Estado.usuario.rutas[id]) return { html: Vistas.sinRutas(carreras, id), seccion: "rutas", montar() {
      $("#sel-carrera").addEventListener("change", elegirCarrera);
      $("#btn-nueva").addEventListener("click", nueva);
    } };

    const pedida = Datos.ruta(id, cual || "elegida").catch((e) => {     // si la borró, muestra la elegida
      if (e.status !== 404 || !cual) throw e;
      return Datos.ruta(id, "elegida");
    });
    const [res, of] = await Promise.all([pedida, cacheado(`of-${id}`, () => Datos.oferta(id))]);
    const comisiones = new Map([...of.materias, ...of.solo_primer_semestre].map((m) => [m.id, m.comisiones]));

    const montar = (actual, antes) => {
      const alTocar = (sel, fn) => $(sel)?.addEventListener("click", conBoton(fn));
      const mostrar = (nueva, materiasAntes, aviso) => {
        if (!$("#btn-borrar-ruta")) return;       // mientras guardaba, se fue a otra pantalla
        const y = scrollY;
        $("#contenido").classList.remove("entra");       // es la misma pantalla: no repite la animación
        $("#contenido").innerHTML = Vistas.ruta(carreras, id, nueva, { deshacer: Boolean(materiasAntes) });
        montar(nueva, materiasAntes);
        window.scrollTo(0, nueva.avisos.length ? 0 : y);
        toast(aviso);
      };
      const guardarRuta = async (cambios, aviso = "Cambio guardado", materiasAntes = actual.materias) =>
        mostrar(await Datos.cambiarRuta(id, actual.id, cambios), materiasAntes, aviso);
      const sin = (ids) => actual.materias.filter((m) => !ids.includes(m.id));

      $("#sel-carrera").addEventListener("change", elegirCarrera);
      $("#btn-nueva").addEventListener("click", nueva);
      $$("[data-ir]").forEach((b) => b.addEventListener("click", () => $(`#sem-${b.dataset.ir}`).scrollIntoView({ behavior: "smooth", block: "start" })));
      alTocar("#btn-excel", async () => descargar(await Datos.excelDeRuta(id, actual.id), `mi-ruta-${id}.xlsx`));
      alTocar("#btn-elegir-ruta", async () => {
        await Datos.elegirRuta(id, actual.id);
        await abrir(actual.id);
        toast("Es tu ruta elegida");
      });
      $("#btn-nombre").addEventListener("click", () => abrirDialogo(Vistas.nombreRuta(actual.nombre), async (f) => {
        await Datos.cambiarRuta(id, actual.id, { nombre: f.nombre.value });
        await abrir(actual.id);
      }));
      alTocar("#btn-duplicar", async () => {
        const { nombre, preferencias, materias } = actual;
        await abrir((await Datos.crearRuta(id, { nombre, preferencias, materias, elegir: false })).id);
        toast("Copia lista para modificar");
      });
      alTocar("#btn-borrar-ruta", async () => {
        if (!confirm(`¿Borrar la ruta "${actual.nombre}"? Las materias cursadas no se tocan.`)) return;
        await Datos.borrarRuta(id, actual.id);
        await abrir();
        toast("Ruta borrada");
      });
      alTocar("#btn-completar", () => guardarRuta({ materias: actual.materias, completar: true }, "Completamos tu ruta"));
      alTocar("#btn-aceptar", () => guardarRuta({ materias: actual.materias }, "Ruta guardada", null));
      alTocar("#btn-deshacer", () => guardarRuta({ materias: antes }, "Listo, volvió a como estaba", null));
      $$("[data-sacar]").forEach((b) => b.addEventListener("click", conBoton(() => guardarRuta({ materias: sin([b.dataset.sacar]) }))));

      const { semestres } = actual.planes[0];
      $$("[data-agregar]").forEach((b) => b.addEventListener("click", () => {
        const s = semestres[+b.dataset.agregar] || actual.proximo;
        const donde = new Map(actual.materias.map((m) => [m.id, `${m.semestre}° ${m.anio}`]));
        abrirDialogo(Vistas.agregarMaterias(s, donde), async (f) => {
          const ids = $$("[name=materia]:checked", f).map((c) => c.value);
          if (!ids.length) throw new Error("Marcá al menos una materia");
          // van al final: si algo se superpone, queda lo que ya estaba
          await guardarRuta({ materias: [...sin(ids), ...ids.map((x) => ({ id: x, anio: s.anio, semestre: s.semestre }))] });
        });
      }));

      const opciones = [], ultimo = semestres.at(-1) || actual.inicio;
      for (let s = actual.inicio; s.anio <= ultimo.anio + 2; s = semestreSiguiente(s)) opciones.push(s);
      $$("[data-cambiar]").forEach((b) => b.addEventListener("click", () => {
        const materia = det.plan_estudios.find((m) => m.id === b.dataset.cambiar), suya = actual.materias.find((m) => m.id === materia.id);
        const posibles = opciones.filter((s) => s.semestre === 1 || materia.regimen !== "Anual");
        const f = abrirDialogo(Vistas.cambiarMateria(materia, suya, posibles, comisiones.get(materia.id) || []), async () => {
          const [anio, semestre] = f.cuando.value.split("-").map(Number);
          // va primera: si algo se superpone, se corre lo demás
          await guardarRuta({ materias: [{ id: materia.id, anio, semestre, comision: f.comision?.value || null }, ...sin([materia.id])] });
        });
        // en otro semestre puede no entrar la misma comisión: por defecto, que busque la mejor
        f.cuando.addEventListener("change", () => { if (f.comision) f.comision.value = ""; });
      }));
    };
    return { html: Vistas.ruta(carreras, id, res, { sinGuardar: true }), seccion: "rutas", montar: () => montar(res) };
  },
  plan: (id) => rutas.rutas(id),      // así se llamaba antes esta pantalla

  async oferta(id) {
    id = await carreraConPlan(id);
    const [carreras, of] = await Promise.all([carrerasDelSelector(id), cacheado(`of-${id}`, () => Datos.oferta(id))]);
    return { html: Vistas.oferta(carreras, id, of), seccion: "oferta", montar() {
      const pintar = () => ($("#of-cuerpo").innerHTML = Vistas.filasOferta(of.materias, $("#of-q").value, $("#of-dia").value, $("#of-turno").value));
      ["#of-q", "#of-dia", "#of-turno"].forEach((s) => $(s).addEventListener("input", pintar));
      $("#sel-carrera").addEventListener("change", (e) => (location.hash = `#/oferta/${e.target.value}`));
      pintar();
    } };
  },

  async aulas() {
    const [periodo, aulas] = await Promise.all([periodoActual(), cacheado("aulas", Datos.aulas)]);
    return { html: Vistas.aulas(periodo, aulas), seccion: "aulas" };
  },

  async cuenta() {
    await cola;       // que el avance incluya lo último que se marcó
    const avances = await Datos.avance();
    return { html: Vistas.cuenta(Estado.usuario, avances), seccion: "cuenta", montar() {
      const cambiarFoto = async (foto) => {
        try {
          Estado.usuario = await Datos.cambiarFoto(await foto);
          navegar({ arriba: false });
        } catch (e) { toast(e.message); }
      };
      $("#foto").addEventListener("change", (e) => e.target.files[0] && cambiarFoto(achicarFoto(e.target.files[0])));
      $("#quitar-foto")?.addEventListener("click", () => cambiarFoto(null));
      alEnviar($("#form-datos"), async (f) => {
        Estado.usuario = await Datos.cambiarCuenta({ nombre: f.nombre.value, email: f.email.value });
        pintarUsuario();
        toast("Datos guardados");
      });
      alEnviar($("#form-clave"), async (f) => {
        Estado.usuario = await Datos.cambiarClave(f.actual.value, f.nueva.value);
        f.reset();
        toast("Contraseña cambiada. Se cerraron tus otras sesiones.");
      });
    } };
  },

  async configuracion(seccion = "materias", id) {
    if (seccion === "carreras") {
      const todas = (await listaCarreras()).filter((c) => c.plan_cargado);
      const mias = Estado.usuario.carreras.map((x) => todas.find((c) => c.id === x) || { id: x, nombre: x });
      const guardar = async (carreras, aviso) => {
        Estado.usuario = await Datos.cambiarCuenta({ carreras });
        toast(aviso);
        navegar({ arriba: false });
      };
      const cuerpo = Vistas.configCarreras(mias, todas.filter((c) => !Estado.usuario.carreras.includes(c.id)));
      return { html: Vistas.configuracion(seccion, cuerpo), seccion: "configuracion", montar() {
        $$("[data-quitar]").forEach((b) => b.addEventListener("click", () => {
          const sacar = b.dataset.quitar;
          if (Estado.carrera === sacar) Estado.carrera = null;
          guardar(Estado.usuario.carreras.filter((c) => c !== sacar), "Carrera quitada").catch((e) => toast(e.message));
        }));
        if ($("#form-carrera")) alEnviar($("#form-carrera"), (f) => guardar([...Estado.usuario.carreras, f.carrera.value], "Carrera agregada"));
      } };
    }
    if (seccion === "horarios") {
      const periodo = await periodoActual();
      return { html: Vistas.configuracion(seccion, Vistas.configHorarios(Estado.usuario, periodo)), seccion: "configuracion", montar() {
        montarPreferencias($("#form-horarios"));
        alEnviar($("#form-horarios"), async (f) => {
          Estado.usuario = await Datos.guardarPreferencias(leerPreferencias(f));
          toast("Preferencias guardadas");
        });
      } };
    }
    id = await carreraConPlan(id);
    const [carreras, det] = await Promise.all([carrerasDelSelector(id), detalle(id)]);
    return { html: Vistas.configuracion("materias", Vistas.configMaterias(carreras, det, cursadasDe(det), Estado.marcarComo)), seccion: "configuracion", montar() {
      const lista = $("#lista-materias");
      $("#sel-carrera").addEventListener("change", (e) => (location.hash = `#/configuracion/materias/${e.target.value}`));
      montarFiltro($("#filtro-materias"), lista);
      const pintar = () => {
        const ids = cursadasDe(det);
        $$("input", lista).forEach((c) => (c.checked = ids.has(c.value)));
        $(".contador b").textContent = ids.size;
        $$("[data-grupo-todas]", lista).forEach((b) => (b.textContent =
          $("input:not(:checked)", b.closest("fieldset")) ? "marcar todas" : "desmarcar"));
      };
      pintar();
      $$("[name=marcar-como]").forEach((r) => r.addEventListener("change", () => (Estado.marcarComo = r.value)));
      lista.addEventListener("change", (e) => { alternarCursada(det, e.target.value); pintar(); });
      $("#btn-todas").addEventListener("click", () => marcarTodas(det) && pintar());
      $("#btn-ninguna").addEventListener("click", () => desmarcarTodas(det) && pintar());
      $$("[data-grupo-todas]", lista).forEach((b) => b.addEventListener("click", () => {
        // un semestre entero, con sus correlativas (o, al sacarlo, con las que dependen de él)
        const suyas = $$("input", b.closest("fieldset")), marcar = suyas.some((c) => !c.checked), ids = cursadasDe(det);
        suyas.flatMap((c) => [c.value, ...relacionadas(det, c.value, marcar)]).forEach((x) => (marcar ? ids.add(x) : ids.delete(x)));
        guardarCursadas(det, ids);
        pintar();
      }));
    } };
  },

  async ayuda() { return { html: Vistas.ayuda(), seccion: "ayuda" }; },
};
rutas.perfil = rutas.cuenta;     // dirección anterior

/* ------------------------------------------------------------ sesión */
async function rutaSinSesion(ruta) {
  if (ruta === "registro") {
    const carreras = await listaCarreras();
    return { html: Vistas.registro(carreras), montar() {
      const form = $("#form-registro");
      montarPreferencias(form);
      if ($("#filtro-carreras")) montarFiltro($("#filtro-carreras"), $("#opciones-carreras"));
      alEnviar(form, async (f) => {
        const elegidas = $$("[name=carrera]:checked", f).map((c) => c.value);
        if (!elegidas.length) throw new Error("Elegí al menos una carrera");
        const preferencias = leerPreferencias(f);
        Estado.usuario = await Datos.registrar({ nombre: f.nombre.value, email: f.email.value, clave: f.clave.value, carreras: elegidas, preferencias });
        toast("¡Listo! Ahora marcá las materias que ya cursaste.");
        location.hash = "#/configuracion/materias";
      });
    } };
  }
  if (ruta === "olvide") return { html: Vistas.olvide(), montar() {
    alEnviar($("#form-olvide"), async (f) => {
      const email = f.email.value.trim(), { por_email } = await Datos.pedirCodigo(email);
      $("#contenido").innerHTML = Vistas.restablecer(email, por_email);
      $("#otro-codigo").addEventListener("click", () => navegar());
      $("#form-restablecer").codigo.focus();
      alEnviar($("#form-restablecer"), async (g) => {
        Estado.usuario = await Datos.restablecer(email, g.codigo.value, g.nueva.value);
        toast("Contraseña cambiada. Ya estás adentro.");
        location.hash = "#/";
      });
    });
  } };
  return { html: Vistas.ingresar(), montar() {
    alEnviar($("#form-ingresar"), async (f) => {
      Estado.usuario = await Datos.ingresar(f.email.value, f.clave.value);
      navegar();       // sigue en la pantalla que había pedido
    });
  } };
}

function cerrarSesion(aviso) {
  Datos.olvidarSesion();
  Estado.usuario = Estado.carrera = null;
  if (aviso) toast(aviso);
  if (location.hash === "#/" || location.hash === "") navegar(); else location.hash = "#/";
}

/** Barra superior: con sesión, la navegación y el menú del usuario. */
function pintarUsuario() {
  const u = Estado.usuario;
  document.body.classList.toggle("sin-sesion", !u);
  if (!u) return;
  $("#btn-usuario").innerHTML = avatar(u);
  $("#menu-quien").innerHTML = `${avatar(u)}<span><b>${esc(u.nombre)}</b><small>${esc(u.email)}</small></span>`;
}
function abrirMenu(boton, panel, abrir) {
  panel.classList.toggle("abierto", abrir);
  boton.setAttribute("aria-expanded", abrir);
}
const cerrarMenus = () => $$("[aria-controls]", $(".barra")).forEach((b) => abrirMenu(b, $(`#${b.getAttribute("aria-controls")}`), false));

/* ------------------------------------------------------------ navegación */
let vuelta = 0;
async function navegar({ arriba = true } = {}) {
  const esta = ++vuelta, main = $("#contenido");
  const [, ruta = "", ...args] = (location.hash || "#/").split("/");
  // si tarda, se avisa: nunca queda la pantalla en blanco
  const aviso = setTimeout(() => { if (esta === vuelta) main.innerHTML = cargando("Cargando…"); }, 200);
  let vista;
  try {
    if (!Estado.usuario && Datos.haySesion()) {
      try { Estado.usuario = await Datos.yo(); } catch (e) { if (e.status !== 401) throw e; Datos.olvidarSesion(); }
    }
    if (Estado.usuario && ["registro", "olvide"].includes(ruta)) { clearTimeout(aviso); location.hash = "#/"; return; }
    const fn = Object.hasOwn(rutas, ruta) ? rutas[ruta] : rutas.inicio;
    vista = Estado.usuario ? await fn(...args.map(decodeURIComponent)) : await rutaSinSesion(ruta);
  } catch (e) {
    if (e.status === 401) { clearTimeout(aviso); if (esta === vuelta) cerrarSesion("Tu sesión venció. Ingresá de nuevo."); return; }
    console.error(e);
    vista = { html: `<div class="tarjeta vacio"><h2>No se pudo cargar esta sección</h2><p class="suave">${esc(e.message)}</p>
      <button type="button" class="btn" id="reintentar">Reintentar</button></div>`,
      montar: () => $("#reintentar").addEventListener("click", () => navegar()) };
  }
  clearTimeout(aviso);
  if (esta !== vuelta) return;      // mientras cargaba, se fue a otra pantalla
  main.innerHTML = vista.html;
  main.classList.remove("entra");
  if (arriba) { void main.offsetWidth; main.classList.add("entra"); }     // reinicia la animación de entrada
  pintarUsuario();
  $$("[data-ruta]").forEach((a) => {
    const actual = a.dataset.ruta === vista.seccion;
    a.classList.toggle("activo", actual);
    actual ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
  });
  cerrarMenus();
  vista.montar?.();
  if (arriba) window.scrollTo(0, 0);
  periodoActual().then((p) => ($("#pie-periodo").textContent = `${p.semestre}° semestre ${p.anio}`)).catch(() => {});
}

$$("[aria-controls]", $(".barra")).forEach((b) => b.addEventListener("click", (e) => {
  const panel = $(`#${b.getAttribute("aria-controls")}`), abrir = !panel.classList.contains("abierto");
  cerrarMenus();
  abrirMenu(b, panel, abrir);
  e.stopPropagation();
}));
document.addEventListener("click", (e) => { if (!e.target.closest("#nav") || e.target.closest("a")) cerrarMenus(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") cerrarMenus(); });
$("#btn-salir").addEventListener("click", async () => { await cola; await Datos.salir(); cerrarSesion(); });
window.addEventListener("hashchange", () => navegar());

navegar();
