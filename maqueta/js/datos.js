/*
 * Capa de datos: todas las vistas piden la información acá, y acá se llama a la API (src/api).
 * Si la API corre en otra dirección, alcanza con cambiar API_BASE.
 */
const Datos = (() => {
  const API_BASE = "http://localhost:8000";
  const LLAVE = "rutas-sesion";

  // El token de la sesión queda en el navegador, así no hay que ingresar cada vez
  let token = null;
  try { token = localStorage.getItem(LLAVE); } catch (_) { /* sin almacenamiento: dura hasta cerrar la página */ }
  function guardarToken(t) {
    token = t;
    try { t ? localStorage.setItem(LLAVE, t) : localStorage.removeItem(LLAVE); } catch (_) { /* nada */ }
  }

  async function pedir(ruta, cuerpo, metodo = cuerpo ? "POST" : "GET") {
    const headers = {};
    if (cuerpo) headers["Content-Type"] = "application/json";
    if (token) headers.Authorization = `Bearer ${token}`;
    let r;
    try {
      r = await fetch(API_BASE + ruta, { method: metodo, headers, body: cuerpo && JSON.stringify(cuerpo) });
    } catch (_) {
      throw new Error(`No hay conexión con la API en ${API_BASE}. Levantala desde la raíz del repo con: python iniciar.py`);
    }
    if (!r.ok) {
      const { detail } = await r.json().catch(() => ({}));
      // FastAPI devuelve un texto, o una lista de errores de validación
      const error = new Error(Array.isArray(detail) ? detail.map(mensajeValidacion).join(" ") : detail || `Error ${r.status}`);
      error.status = r.status;
      throw error;
    }
    return r;
  }
  const mensajeValidacion = (d) => ({
    email: "Revisá el email.", nombre: "Completá tu nombre.", carreras: "Elegí al menos una carrera.",
    clave: "La contraseña tiene que tener entre 8 y 128 caracteres.", nueva: "La contraseña tiene que tener entre 8 y 128 caracteres.",
    foto: "La imagen es demasiado grande.",
  }[d.loc?.[1]] || `${d.msg}.`);
  const json = async (...args) => (await pedir(...args)).json();
  const de = (id) => `/carreras/${encodeURIComponent(id)}`;
  const plan = (id) => `/yo/planes/${encodeURIComponent(id)}`;
  const entrar = async (ruta, cuerpo, metodo) => {
    const r = await json(ruta, cuerpo, metodo);
    guardarToken(r.token);
    return r.usuario;
  };

  /** La API no informa el tipo de carrera: se deduce del nombre para agrupar el listado. */
  function tipoDeCarrera(nombre) {
    const tipos = [["Tecnicatura", "Tecnicaturas"], ["Licenciatura", "Licenciaturas"], ["Ingeniería", "Ingenierías"],
                   ["Profesorado", "Profesorados"]];
    return tipos.find(([inicio]) => nombre.startsWith(inicio))?.[1] || "Otras carreras";
  }

  return {
    // ---- sesión y cuenta
    haySesion: () => Boolean(token),
    olvidarSesion: () => guardarToken(null),
    registrar: (datos) => entrar("/auth/registro", datos),
    ingresar: (email, clave) => entrar("/auth/login", { email, clave }),
    pedirCodigo: (email) => json("/auth/olvide", { email }),
    restablecer: (email, codigo, nueva) => entrar("/auth/restablecer", { email, codigo, nueva }),
    salir: () => pedir("/auth/salir", undefined, "POST").catch(() => {}).finally(() => guardarToken(null)),
    yo: () => json("/yo"),
    cambiarCuenta: (cambios) => json("/yo", cambios, "PATCH"),
    cambiarClave: (actual, nueva) => entrar("/yo/clave", { actual, nueva }, "PUT"),
    cambiarFoto: (foto) => json("/yo/foto", { foto }, "PUT"),
    guardarPreferencias: (p) => json("/yo/preferencias", p, "PUT"),
    guardarCursadas: (carrera_id, materias, estado) => json("/yo/cursadas", { carrera_id, materias, estado }, "PUT"),
    guardarMateria: (id, m) => json(`/yo/materias/${encodeURIComponent(id)}`, m, "PUT"),
    aprobarRegularizadas: (carrera_id) => json("/yo/aprobadas", { carrera_id }, "PUT"),
    avance: () => json("/yo/avance"),
    // ---- mi plan: { preferencias, materias: [{ id, anio, semestre, comision }] }
    plan: (id) => json(plan(id)),
    guardarPlan: (id, p) => json(plan(id), p, "PUT"),
    borrarPlan: (id) => pedir(plan(id), undefined, "DELETE"),
    excelDelPlan: async (id) => (await pedir(`${plan(id)}/excel`)).blob(),
    // ---- carreras y oferta
    periodo: () => json("/oferta/periodo"),
    carreras: async () => (await json("/carreras")).map((c) => ({
      ...c, tipo: tipoDeCarrera(c.nombre), plan_cargado: c.cantidad_materias > 0 })),
    carrera: (id) => json(de(id)),
    correlativas: (id) => json(`${de(id)}/correlativas`),
    oferta: (id) => json(`${de(id)}/oferta`),
    aulas: () => json("/aulas"),
    /** pedido: { aprobadas: [ids], preferencias: {...} } */
    planificar: (id, pedido) => json(`${de(id)}/planificar`, pedido),
    excel: async (id, pedido) => (await pedir(`${de(id)}/planificar/excel`, pedido)).blob(),
  };
})();
