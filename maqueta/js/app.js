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
function abrirDialogo(html, guardar = () => {}) {
  const dlg = $("#dlg");
  dlg.innerHTML = html;
  $("[data-cancelar]", dlg)?.addEventListener("click", () => dlg.close());
  alEnviar($("form", dlg), async (f) => { await guardar(f); dlg.close(); });
  if (!dlg.open) dlg.showModal();
  return $("form", dlg);
}

/** Solo quien administra. `listo(aviso)` se llama después de cada cambio. */
function administrarUsuario(u, listo) {
  const form = abrirDialogo(Vistas.administrarUsuario(u), async (f) => {
    await Datos.cambiarUsuario(u.id, { nombre: f.nombre.value, email: f.email.value });
    await listo("Cuenta guardada");
  });
  const acciones = {
    async blanquear() {
      if (!confirm(`¿Blanquear la contraseña de ${u.nombre}? La que tiene deja de servir y se cierran sus sesiones.`)) return;
      const clave = await Datos.blanquearClave(u.id);
      const campo = abrirDialogo(Vistas.claveTemporal(u, clave)).clave;
      campo.select();
      $("#copiar-clave").addEventListener("click", async () => {
        campo.select();
        try { await navigator.clipboard.writeText(clave); toast("Copiada"); } catch (_) { toast("Está seleccionada: copiala con Ctrl + C"); }
      });
      await listo();
    },
    async activar() {
      if (!u.desactivado && !confirm(`¿Desactivar la cuenta de ${u.nombre}? Se cierran sus sesiones y no puede ingresar hasta que la actives.`)) return;
      await Datos.cambiarUsuario(u.id, { desactivado: !u.desactivado });
      $("#dlg").close();
      await listo(u.desactivado ? "Cuenta activada" : "Cuenta desactivada");
    },
    async borrar() {
      if (!confirm(`¿Borrar la cuenta de ${u.nombre} (${u.email}) con todos sus datos? No se puede deshacer.`)) return;
      await Datos.borrarUsuario(u.id);
      $("#dlg").close();
      await listo("Cuenta borrada");
    },
  };
  $$("[data-accion]", form).forEach((b) => b.addEventListener("click", conBoton(acciones[b.dataset.accion])));
}

/* ------------------------------------------------------------ materias cursadas */
const esCursada = (m) => m?.estado === "aprobada" || m?.estado === "regular";
const cursadasDe = (det, materias = Estado.usuario.materias) => new Set(det.plan_estudios.map((m) => m.id).filter((id) => esCursada(materias[id])));

/** Correlativas de `id` (atras = true) o materias que dependen de ella, en cadena. */
function relacionadas(det, id, atras) {
  const previas = new Map(det.plan_estudios.map((m) => [m.id, m.correlativas.map((c) => c.id)]));
  const directas = (x) => (atras ? previas.get(x) || [] : [...previas].filter(([, reqs]) => reqs.includes(x)).map(([m]) => m));
  const res = new Set(), pila = [id];
  while (pila.length) directas(pila.pop()).forEach((x) => { if (!res.has(x)) { res.add(x); pila.push(x); } });
  return res;
}

/* Las pantallas trabajan sobre `mias`, una copia de las materias del usuario: recién al guardar pasa a la API. */
const copiaDeMaterias = () => structuredClone(Estado.usuario.materias);
/** Las que quedaron distintas de lo guardado. null = se desmarcó. */
function cambiosDe(det, mias) {
  const guardadas = Estado.usuario.materias, igual = (a, b) => ["estado", "nota", "anio", "semestre"].every((k) => (a?.[k] ?? null) === (b?.[k] ?? null));
  return Object.fromEntries(det.plan_estudios.filter(({ id }) => !igual(mias[id], guardadas[id])).map(({ id }) => [id, mias[id] ?? null]));
}
function avisarMaterias(det, mias) {
  const n = Object.keys(cambiosDe(det, mias)).length;
  Edicion.marcar(n, n === 1 ? "1 materia sin guardar" : `${n} materias sin guardar`);
}
async function guardarMaterias(det, mias) {
  const cambios = cambiosDe(det, mias);
  if (Object.keys(cambios).length) Estado.usuario = await Datos.guardarMaterias(det.id, cambios);
}

/** Deja como cursadas exactamente las de `ids`. */
function ponerCursadas(det, mias, ids) {
  det.plan_estudios.forEach(({ id }) => {
    if (ids.has(id) === esCursada(mias[id])) return;
    if (!ids.has(id)) { delete mias[id]; return; }
    // si la desmarcó sin querer y la vuelve a marcar, conserva la nota y cuándo la cursó
    const antes = Estado.usuario.materias[id];
    mias[id] = { ...(esCursada(antes) && antes), estado: antes?.estado === "aprobada" ? "aprobada" : Estado.marcarComo };
  });
  avisarMaterias(det, mias);
}
/** Marca o desmarca una materia, con sus correlativas o las que dependen de ella. */
function alternarCursada(det, mias, id) {
  const ids = cursadasDe(det, mias), marcar = !ids.has(id);
  const extra = [...relacionadas(det, id, marcar)].filter((x) => ids.has(x) !== marcar);
  [id, ...extra].forEach((x) => (marcar ? ids.add(x) : ids.delete(x)));
  if (extra.length) toast(marcar ? `También se marcaron sus correlativas (${extra.length})` : `También se desmarcaron las que dependen de ella (${extra.length})`);
  ponerCursadas(det, mias, ids);
}
/** Para quien ya cursó casi todo: marca el plan entero y después saca las que le faltan. */
function marcarTodas(det, mias) {
  ponerCursadas(det, mias, new Set(det.plan_estudios.map((m) => m.id)));
  toast("Marcamos todas. Sacá las que no cursaste y guardá.");
}

/** Recalcula estados y avance en el cliente (como hace GET /carreras/{id}/correlativas). */
function calcularGrafo(base, det, mias, periodo) {
  const cursadas = cursadasDe(det, mias);
  const plan = new Map(det.plan_estudios.map((m, i) => [m.id, { ...m, orden: i }]));
  const nodos = base.nodos.map((n) => {
    const m = plan.get(n.id);
    const habilitada = m.correlativas.every((c) => cursadas.has(c.id)) && (m.requiere_cantidad_materias || 0) <= cursadas.size;
    // las anuales solo abren inscripción en el 1° semestre
    const espera = habilitada && m.regimen === "Anual" && periodo.semestre === 2;
    const estado = cursadas.has(n.id) ? "aprobada" : habilitada && !espera ? "disponible" : "bloqueada";
    const regular = mias[n.id]?.estado === "regular";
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
    const mias = copiaDeMaterias();
    let g = calcularGrafo(base, det, mias, periodo);
    const montar = () => {
      const arbol = $("#arbol");
      /** Cambia el borrador y vuelve a dibujar, sin perder el lugar ni repetir la animación de entrada. */
      const cambiar = (accion) => {
        const { scrollLeft, scrollTop } = arbol, y = scrollY, antes = g;
        accion();
        g = calcularGrafo(base, det, mias, periodo);
        $("#contenido").classList.remove("entra");
        $("#contenido").innerHTML = Vistas.avance(carreras, id, g);
        montar();
        Object.assign($("#arbol"), { scrollLeft, scrollTop });
        window.scrollTo(0, y);
        animarAvance($(".panel-avance"), antes.av.porcentaje_materias);
        // se destacan las que cambiaron: la marcada, sus correlativas y las que se destrabaron
        const eran = new Map(antes.nodos.map((x) => [x.id, x.estado]));
        $$(".nodo", $("#arbol")).forEach((x) => x.classList.toggle("cambio", !x.classList.contains(eran.get(x.dataset.id))));
      };
      $("#sel-carrera").addEventListener("change", (e) => (location.hash = `#/avance/${e.target.value}`));
      $("#btn-todas").addEventListener("click", () => cambiar(() => marcarTodas(det, mias)));
      $("#btn-limpiar").addEventListener("click", () => cambiar(() => ponerCursadas(det, mias, new Set())));
      $$(".nodo", arbol).forEach((n) => {
        const mid = n.dataset.id;
        const alternar = () => {
          cambiar(() => alternarCursada(det, mias, mid));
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
    };
    return { html: Vistas.avance(carreras, id, g), seccion: "avance", montar, guardar: () => guardarMaterias(det, mias) };
  },

  async notas(id) {
    id = await carreraConPlan(id);
    const [carreras, det, periodo, avances] = await Promise.all([carrerasDelSelector(id), detalle(id), periodoActual(), Datos.avance()]);
    const mias = copiaDeMaterias();
    let filtrar = () => {};
    return { html: Vistas.notas(carreras, det, Estado.usuario, periodo, avances.find((a) => a.carrera_id === id)), seccion: "notas", montar() {
      const tabla = $("#tabla-notas"), anios = $("#anios-regularidad"), filas = tabla ? $$("tr", tabla) : [];
      $("#sel-carrera").addEventListener("change", (e) => (location.hash = `#/notas/${e.target.value}`));
      const avisar = () => {
        const n = Object.keys(cambiosDe(det, mias)).length;
        Edicion.marcar(n || +anios.value !== (Estado.usuario.anios_regularidad || 0),
          n ? `${n} ${n === 1 ? "materia" : "materias"} sin guardar` : undefined);
      };
      const pintarVence = (fila) => ($(".vence", fila).innerHTML = chipVence(mias[fila.dataset.id], +anios.value, periodo));
      /** Pasa lo que dice la fila al borrador. */
      const leer = (fila) => {
        const campo = (n) => $(`[name=${n}]`, fila), nota = campo("nota"), aprobada = campo("estado").value === "aprobada";
        nota.disabled = !aprobada;
        if (!aprobada) nota.value = "";
        const [anio, semestre] = campo("cuando").value.split("-").map(Number);
        Object.assign(mias[fila.dataset.id], { estado: campo("estado").value, nota: nota.value ? +nota.value : null, anio: anio || null, semestre: semestre || null });
        pintarVence(fila);
      };
      anios.addEventListener("change", () => { filas.forEach(pintarVence); avisar(); });
      if (!tabla) return;
      filtrar = () => filas.forEach((f) => f.classList.toggle("oculto", $("#solo-finales").checked && $("[name=estado]", f).value !== "regular"));
      $("#solo-finales").addEventListener("change", filtrar);
      tabla.addEventListener("change", (e) => {
        leer(e.target.closest("tr"));
        e.target.reportValidity();
        avisar();
      });
      $("#btn-aprobar").addEventListener("click", () => {
        filas.forEach((f) => { $("[name=estado]", f).value = "aprobada"; leer(f); });
        filtrar();
        avisar();
      });
    }, async guardar() {
      const mal = $("#tabla-notas :invalid");
      if (mal) {
        $("#solo-finales").checked = false;      // que se vea, aunque estuviera filtrada
        filtrar();
        mal.reportValidity();
        throw new Error("Revisá la nota marcada: va de 4 a 10.");
      }
      const anios_regularidad = +$("#anios-regularidad").value;
      await guardarMaterias(det, mias);
      if (anios_regularidad !== (Estado.usuario.anios_regularidad || 0)) Estado.usuario = await Datos.cambiarCuenta({ anios_regularidad });
      const nuevo = (await Datos.avance().catch(() => [])).find((a) => a.carrera_id === id);      // ya está guardado: si falla, no es un error
      if (nuevo && $("#resumen-notas")) $("#resumen-notas").innerHTML = Vistas.resumenNotas(nuevo);
    } };
  },

  async planificar(id) {
    id = await carreraConPlan(id);
    const [carreras, det, periodo] = await Promise.all([carrerasDelSelector(id), detalle(id), periodoActual()]);
    const cursadas = [...cursadasDe(det)];
    return { html: Vistas.planificar(carreras, id, cursadas.length, Estado.usuario.preferencias, periodo), seccion: "planificar", montar() {
      const form = $("#form-plan"), resultado = $("#resultado"), boton = $("#btn-planificar");
      $("#sel-carrera").addEventListener("change", (e) => (location.hash = `#/planificar/${e.target.value}`));
      montarInicio(form, periodo);
      montarPreferencias(form);
      $("#btn-guardar-preferencias").addEventListener("click", conBoton(async () => {
        Estado.usuario = await Datos.guardarPreferencias(leerPreferencias(form));
        toast("Preferencias guardadas: Planificar va a arrancar así");
      }));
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
          pedido = { aprobadas: cursadas, preferencias: { ...leerPreferencias(form), ...leerInicio(form, periodo) } };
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
    const esta = vuelta;
    id = await carreraConPlan(id);
    const [carreras, det, periodo] = await Promise.all([carrerasDelSelector(id), detalle(id), periodoActual()]);
    const elegirCarrera = (e) => (location.hash = `#/rutas/${e.target.value}`);
    /** Va a otra ruta (o a la elegida) con los datos del usuario al día. */
    const abrir = async (ruta = "") => {
      Estado.usuario = await Datos.yo();
      const hash = `#/rutas/${id}/${ruta}`;
      if (location.hash === hash) navegar(); else location.hash = hash;
    };
    const nueva = () => abrirDialogo(Vistas.nombreRuta("Mi ruta", periodo), async (f) => {
      const preferencias = { ...Estado.usuario.preferencias, ...leerInicio(f, periodo) };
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

    let actual = res, guardada = res;      // lo que se ve, con cambios o no, y lo último que está en la base
    const lugares = (r) => JSON.stringify(r.materias.map((m) => [m.id, m.anio, m.semestre, m.comision]).sort());
    const avisar = () => {
      if (lugares(actual) !== lugares(guardada)) Edicion.marcar(true, "Tu ruta tiene cambios sin guardar");
      // al abrirla ya venía distinta: por algo que se cursó o por la oferta nueva
      else Edicion.marcar(guardada.avisos.length, "Tu ruta tiene ajustes sin guardar", true);
    };
    const mostrar = (nueva, antes) => {
      if (esta !== vuelta) return;       // mientras tanto se fue a otra pantalla
      const y = scrollY;
      actual = nueva;
      $("#contenido").classList.remove("entra");       // es la misma pantalla: no repite la animación
      $("#contenido").innerHTML = Vistas.ruta(carreras, id, nueva, { deshacer: Boolean(antes), alAbrir: nueva === guardada });
      montar(antes);
      window.scrollTo(0, nueva.avisos.length ? 0 : y);
    };
    /** Muestra cómo quedaría la ruta. No la guarda. */
    const probar = async (cambios, antes = actual.materias) =>
      mostrar(await Datos.cambiarRuta(id, actual.id, { ...cambios, guardar: false }), antes);
    /** Lo que recarga la pantalla o usa la ruta guardada: si hay cambios, primero pregunta qué hacer con ellos. */
    const conTodoGuardado = (accion) => async () => {
      const sigue = await Edicion.resolver();
      if (sigue === "descartado") mostrar(guardada);
      if (sigue) await accion();
    };

    const montar = (antes) => {
      const alTocar = (sel, fn) => $(sel)?.addEventListener("click", conBoton(fn));
      const sin = (ids) => actual.materias.filter((m) => !ids.includes(m.id));
      avisar();

      $("#sel-carrera").addEventListener("change", elegirCarrera);
      alTocar("#btn-nueva", conTodoGuardado(nueva));
      $$("[data-ir]").forEach((b) => b.addEventListener("click", () => $(`#sem-${b.dataset.ir}`).scrollIntoView({ behavior: "smooth", block: "start" })));
      alTocar("#btn-excel", conTodoGuardado(async () => descargar(await Datos.excelDeRuta(id, actual.id), `mi-ruta-${id}.xlsx`)));
      alTocar("#btn-elegir-ruta", conTodoGuardado(async () => {
        await Datos.elegirRuta(id, actual.id);
        await abrir(actual.id);
        toast("Es tu ruta elegida");
      }));
      alTocar("#btn-nombre", conTodoGuardado(() => { abrirDialogo(Vistas.nombreRuta(actual.nombre), async (f) => {
        await Datos.cambiarRuta(id, actual.id, { nombre: f.nombre.value });
        await abrir(actual.id);
      }); }));
      alTocar("#btn-duplicar", conTodoGuardado(async () => {
        const { nombre, preferencias, materias } = actual;
        await abrir((await Datos.crearRuta(id, { nombre, preferencias, materias, elegir: false })).id);
        toast("Copia lista para modificar");
      }));
      alTocar("#btn-borrar-ruta", async () => {
        if (!confirm(`¿Borrar la ruta "${actual.nombre}"? Las materias cursadas no se tocan.`)) return;
        await Datos.borrarRuta(id, actual.id);
        Edicion.marcar(false);
        await abrir();
        toast("Ruta borrada");
      });
      alTocar("#btn-completar", () => probar({ materias: actual.materias, completar: true }));
      alTocar("#btn-deshacer", () => probar({ materias: antes }, null));
      $$("[data-sacar]").forEach((b) => b.addEventListener("click", conBoton(() => probar({ materias: sin([b.dataset.sacar]) }))));

      const { semestres } = actual.planes[0];
      $$("[data-agregar]").forEach((b) => b.addEventListener("click", () => {
        const s = semestres[+b.dataset.agregar] || actual.proximo;
        const donde = new Map(actual.materias.map((m) => [m.id, `${m.semestre}° ${m.anio}`]));
        abrirDialogo(Vistas.agregarMaterias(s, donde), async (f) => {
          const ids = $$("[name=materia]:checked", f).map((c) => c.value);
          if (!ids.length) throw new Error("Marcá al menos una materia");
          // van al final: si algo se superpone, queda lo que ya estaba
          await probar({ materias: [...sin(ids), ...ids.map((x) => ({ id: x, anio: s.anio, semestre: s.semestre }))] });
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
          await probar({ materias: [{ id: materia.id, anio, semestre, comision: f.comision?.value || null }, ...sin([materia.id])] });
        });
        // en otro semestre puede no entrar la misma comisión: por defecto, que busque la mejor
        f.cuando.addEventListener("change", () => { if (f.comision) f.comision.value = ""; });
      }));
    };
    return { html: Vistas.ruta(carreras, id, res, { alAbrir: true }), seccion: "rutas", montar, async guardar() {
      const nueva = await Datos.cambiarRuta(id, actual.id, { materias: actual.materias });
      guardada = { ...nueva, avisos: [] };
      mostrar(nueva);
    } };
  },
  plan: (id) => rutas.rutas(id),      // así se llamaba antes esta pantalla

  async oferta(id, cual = "") {
    id = await carreraConPlan(id);
    const periodos = await cacheado("periodos", Datos.periodos);
    if (!periodos.some((p) => p.id === cual && !p.vigente)) cual = "";
    const [carreras, of] = await Promise.all([carrerasDelSelector(id), cacheado(`of-${id}${cual}`, () => Datos.oferta(id, cual))]);
    return { html: Vistas.oferta(carreras, id, of, periodos), seccion: "oferta", montar() {
      const pintar = () => ($("#of-cuerpo").innerHTML = Vistas.filasOferta(of.materias, $("#of-q").value, $("#of-dia").value, $("#of-turno").value));
      ["#of-q", "#of-dia", "#of-turno"].forEach((s) => $(s).addEventListener("input", pintar));
      $("#sel-carrera").addEventListener("change", (e) => (location.hash = `#/oferta/${e.target.value}/${cual}`));
      $("#of-periodo")?.addEventListener("change", (e) => (location.hash = `#/oferta/${id}/${e.target.value}`));
      pintar();
    } };
  },

  async aulas() {
    const [periodo, aulas] = await Promise.all([periodoActual(), cacheado("aulas", Datos.aulas)]);
    return { html: Vistas.aulas(periodo, aulas), seccion: "aulas" };
  },

  async cuenta() {
    const avances = await Datos.avance();
    let foto = Estado.usuario.foto ?? null;
    return { html: Vistas.cuenta(Estado.usuario, avances), seccion: "cuenta", montar() {
      const form = $("#form-datos");
      const avisar = () => Edicion.marcar(form.nombre.value !== Estado.usuario.nombre || form.email.value !== Estado.usuario.email
        || foto !== (Estado.usuario.foto ?? null));
      const ponerFoto = (nueva) => {
        foto = nueva;
        $(".foto .avatar").outerHTML = avatar({ ...Estado.usuario, foto }, "grande");
        $("#quitar-foto").classList.toggle("oculto", !foto);
        avisar();
      };
      form.addEventListener("input", avisar);
      form.addEventListener("submit", (e) => { e.preventDefault(); Edicion.guardar(); });
      $("#foto").addEventListener("change", async (e) => {
        const [archivo] = e.target.files;
        e.target.value = "";       // para poder elegir la misma otra vez
        if (!archivo) return;
        try {
          const nueva = await achicarFoto(archivo);
          if (form.isConnected) ponerFoto(nueva);
        } catch (err) { toast(err.message); }
      });
      $("#quitar-foto").addEventListener("click", () => ponerFoto(null));
      alEnviar($("#form-clave"), async (f) => {
        Estado.usuario = await Datos.cambiarClave(f.actual.value, f.nueva.value);
        f.reset();
        toast("Contraseña cambiada. Se cerraron tus otras sesiones.");
      });
    }, async guardar() {
      const form = $("#form-datos"), nombre = form.nombre.value, email = form.email.value;
      if (!form.reportValidity()) throw new Error("Revisá tu nombre y tu email.");
      if (nombre !== Estado.usuario.nombre || email !== Estado.usuario.email) Estado.usuario = await Datos.cambiarCuenta({ nombre, email });
      if (foto !== (Estado.usuario.foto ?? null)) Estado.usuario = await Datos.cambiarFoto(foto);
      form.nombre.value = Estado.usuario.nombre;
      form.email.value = Estado.usuario.email;
      pintarUsuario();
    } };
  },

  async configuracion(seccion = "materias", id) {
    if (seccion === "carreras") {
      const todas = (await listaCarreras()).filter((c) => c.plan_cargado);
      let mias = [...Estado.usuario.carreras];
      const cuerpo = () => Vistas.configCarreras(mias.map((x) => todas.find((c) => c.id === x) || { id: x, nombre: x }), todas.filter((c) => !mias.includes(c.id)));
      const cambiar = (nuevas) => {
        mias = nuevas;
        $("#config-carreras").outerHTML = cuerpo();
        montar();
        Edicion.marcar([...mias].sort().join() !== [...Estado.usuario.carreras].sort().join());
      };
      const montar = () => {
        $$("[data-quitar]").forEach((b) => b.addEventListener("click", () => cambiar(mias.filter((c) => c !== b.dataset.quitar))));
        $("#form-carrera")?.addEventListener("submit", (e) => { e.preventDefault(); cambiar([...mias, e.target.carrera.value]); });
      };
      return { html: Vistas.configuracion(seccion, cuerpo()), seccion: "configuracion", montar, async guardar() {
        Estado.usuario = await Datos.cambiarCuenta({ carreras: mias });
        if (!mias.includes(Estado.carrera)) Estado.carrera = null;
      } };
    }
    if (seccion === "horarios") {
      const periodo = await periodoActual();
      let guardado = null;
      return { html: Vistas.configuracion(seccion, Vistas.configHorarios(Estado.usuario, periodo)), seccion: "configuracion", montar() {
        const form = $("#form-horarios");
        const leer = () => { try { return JSON.stringify(leerPreferencias(form)); } catch (e) { return e.message; } };
        montarPreferencias(form);
        const alAbrir = leer();
        ["input", "click"].forEach((tipo) => form.addEventListener(tipo, () => Edicion.marcar(leer() !== (guardado || alAbrir))));
        form.addEventListener("submit", (e) => { e.preventDefault(); Edicion.guardar(); });
      }, async guardar() {
        const preferencias = leerPreferencias($("#form-horarios"));
        Estado.usuario = await Datos.guardarPreferencias(preferencias);
        guardado = JSON.stringify(preferencias);
      } };
    }
    if (seccion === "periodos" && Estado.usuario.admin) {
      const esta = vuelta, [periodos, imp] = await Promise.all([Datos.periodos(), Datos.importacion()]);
      /** Cambiaron los horarios: lo que estaba en memoria ya no sirve. */
      const recargar = () => { Estado.cache.clear(); return navegar({ arriba: false }); };
      const seguir = async () => {
        while (esta === vuelta) {
          await new Promise((listo) => setTimeout(listo, 2000));
          const estado = await Datos.importacion().catch(() => ({ estado: "en_curso" }));      // si se cortó la conexión, insiste
          if (estado.estado !== "en_curso") return esta === vuelta && recargar();
        }
      };
      return { html: Vistas.configuracion(seccion, Vistas.configPeriodos(periodos, imp)), seccion: "configuracion", montar() {
        if (imp?.estado === "en_curso") seguir();
        $$("[data-vigente]").forEach((b) => b.addEventListener("click", conBoton(async () => {
          const p = periodos[b.dataset.vigente];
          if (!confirm(`¿Usar los horarios del ${nombrePeriodo(p)} como vigentes? Las rutas de todas las cuentas pasan a calcularse con esos.`)) return;
          await Datos.elegirVigente(p);
          await recargar();
          toast(`El período vigente es el ${nombrePeriodo(p)}`);
        })));
        alEnviar($("#form-importar"), async (f) => {
          if (!f.anio.value !== !f.semestre.value) throw new Error("Completá el semestre y el año, o dejá los dos según el PDF");
          await Datos.importarPeriodo({ url_pdf: f.url.value.trim() || null, anio: +f.anio.value || null, semestre: +f.semestre.value || null, forzar: f.forzar.checked });
          await navegar({ arriba: false });
        });
      } };
    }
    if (seccion === "usuarios" && Estado.usuario.admin) {
      let [usuarios, carreras] = await Promise.all([Datos.usuarios(), listaCarreras()]);
      carreras = Object.fromEntries(carreras.map((c) => [c.id, c.nombre]));
      return { html: Vistas.configuracion(seccion, Vistas.configUsuarios(usuarios, carreras)), seccion: "configuracion", montar() {
        const tabla = $("#tabla-usuarios"), filtro = $("#filtro-usuarios");
        montarFiltro(filtro, tabla);
        const repintar = async (aviso) => {
          usuarios = await Datos.usuarios();
          tabla.innerHTML = Vistas.filasUsuarios(usuarios, carreras);
          if (tabla.isConnected) $("#resumen-usuarios").innerHTML = Vistas.resumenUsuarios(usuarios);
          filtro.dispatchEvent(new Event("input"));
          if (aviso) toast(aviso);
        };
        tabla.addEventListener("click", (e) => {
          const u = usuarios.find((x) => x.id === e.target.closest("[data-usuario]")?.dataset.usuario);
          if (u) administrarUsuario(u, repintar);
        });
      } };
    }
    id = await carreraConPlan(id);
    const [carreras, det] = await Promise.all([carrerasDelSelector(id), detalle(id)]);
    const mias = copiaDeMaterias();
    return { html: Vistas.configuracion("materias", Vistas.configMaterias(carreras, det, cursadasDe(det), Estado.marcarComo)), seccion: "configuracion", guardar: () => guardarMaterias(det, mias), montar() {
      const lista = $("#lista-materias");
      $("#sel-carrera").addEventListener("change", (e) => (location.hash = `#/configuracion/materias/${e.target.value}`));
      montarFiltro($("#filtro-materias"), lista);
      const pintar = () => {
        const ids = cursadasDe(det, mias);
        $$("input", lista).forEach((c) => (c.checked = ids.has(c.value)));
        $(".contador b").textContent = ids.size;
        $$("[data-grupo-todas]", lista).forEach((b) => (b.textContent =
          $("input:not(:checked)", b.closest("fieldset")) ? "marcar todas" : "desmarcar"));
      };
      pintar();
      $$("[name=marcar-como]").forEach((r) => r.addEventListener("change", () => (Estado.marcarComo = r.value)));
      lista.addEventListener("change", (e) => { alternarCursada(det, mias, e.target.value); pintar(); });
      $("#btn-todas").addEventListener("click", () => { marcarTodas(det, mias); pintar(); });
      $("#btn-ninguna").addEventListener("click", () => { ponerCursadas(det, mias, new Set()); pintar(); });
      $$("[data-grupo-todas]", lista).forEach((b) => b.addEventListener("click", () => {
        // un semestre entero, con sus correlativas (o, al sacarlo, con las que dependen de él)
        const suyas = $$("input", b.closest("fieldset")), marcar = suyas.some((c) => !c.checked), ids = cursadasDe(det, mias);
        suyas.flatMap((c) => [c.value, ...relacionadas(det, c.value, marcar)]).forEach((x) => (marcar ? ids.add(x) : ids.delete(x)));
        ponerCursadas(det, mias, ids);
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

const pantallaClaveNueva = () => ({ html: Vistas.claveNueva(Estado.usuario), montar() {
  $("#salir-clave").addEventListener("click", async () => { await Datos.salir(); cerrarSesion(); });
  alEnviar($("#form-clave-nueva"), async (f) => {
    Estado.usuario = await Datos.cambiarClave(undefined, f.nueva.value);
    toast("Contraseña guardada");
    navegar();
  });
} });

function cerrarSesion(aviso) {
  Datos.olvidarSesion();
  Edicion.abrir(null);
  Estado.usuario = Estado.carrera = null;
  if (aviso) toast(aviso);
  if (location.hash === "#/" || location.hash === "") navegar(); else location.hash = "#/";
}

/** Barra superior: con sesión, la navegación y el menú del usuario. */
function pintarUsuario() {
  const u = Estado.usuario;
  document.body.classList.toggle("sin-sesion", !u || Boolean(u.clave_temporal));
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
let pantallaActual = null, lugar = -1;      // qué se está viendo y en qué lugar del historial está
async function navegar({ arriba = true } = {}) {
  const esta = ++vuelta, main = $("#contenido");
  pantallaActual = location.hash;
  lugar = history.state?.lugar ?? lugar + 1;
  history.replaceState({ lugar }, "");
  const [, ruta = "", ...args] = (location.hash || "#/").split("/");
  // si tarda, se avisa: nunca queda la pantalla en blanco
  const aviso = setTimeout(() => { if (esta === vuelta) { main.innerHTML = cargando("Cargando…"); Edicion.abrir(null); } }, 200);
  let vista;
  try {
    if (!Estado.usuario && Datos.haySesion()) {
      try { Estado.usuario = await Datos.yo(); } catch (e) { if (e.status !== 401) throw e; Datos.olvidarSesion(); }
    }
    if (Estado.usuario && ["registro", "olvide"].includes(ruta)) { clearTimeout(aviso); location.hash = "#/"; return; }
    const fn = Object.hasOwn(rutas, ruta) ? rutas[ruta] : rutas.inicio;
    vista = !Estado.usuario ? await rutaSinSesion(ruta) : Estado.usuario.clave_temporal ? pantallaClaveNueva() : await fn(...args.map(decodeURIComponent));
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
  Edicion.abrir(vista.guardar);
  vista.montar?.();
  $(".pestanas [aria-current]")?.scrollIntoView({ block: "nearest", inline: "nearest" });      // en el celular no entran todas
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
$("#btn-salir").addEventListener("click", async () => { if (await Edicion.resolver()) { await Datos.salir(); cerrarSesion(); } });
window.addEventListener("hashchange", async () => {
  if (location.hash === pantallaActual) return;      // recién volvió, porque se quedó editando
  const destino = history.state?.lugar ?? lugar + 1;
  if (await Edicion.resolver()) return navegar();
  // se queda editando: la dirección y el selector vuelven a lo que se está viendo
  history.go(lugar - destino);
  const carrera = $("#sel-carrera");
  if (carrera) carrera.value = $("option[selected]", carrera).value;
});

navegar();
