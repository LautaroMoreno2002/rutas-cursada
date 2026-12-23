/*
 * Capa de datos: todas las vistas piden la información acá, y acá se llama a la API (src/api).
 * La web la entrega la propia API, así que es la misma dirección en una PC o en un servidor.
 * Solo si la web se publica aparte hay que poner acá la dirección de la API (y la de la web en CORS_ORIGENES).
 */
const Datos = (() => {
  const API_BASE = "";
  const LLAVE = "rutas-sesion";

  // Abierta con doble clic no puede hablar con la API: si está levantada en esta PC, se pasa a esa dirección
  const archivo = location.protocol === "file:";
  if (archivo) fetch("http://localhost:8000/estado", { mode: "no-cors" }).then(() => location.replace("http://localhost:8000/" + location.hash), () => {});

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
      throw new Error(archivo ? "Para abrir la web corré, desde la raíz del repo: python iniciar.py"
        : "No hay conexión con el servidor. Probá de nuevo en un momento.");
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
    email: "Revisá el email.", nombre: "Completá el nombre.", carreras: "Elegí al menos una carrera.",
    clave: "La contraseña tiene que tener entre 8 y 128 caracteres.", nueva: "La contraseña tiene que tener entre 8 y 128 caracteres.",
    foto: "La imagen es demasiado grande.",
  }[d.loc?.[1]] || `${d.msg}.`);
  const json = async (...args) => (await pedir(...args)).json();
  const de = (id) => `/carreras/${encodeURIComponent(id)}`;
  const rutas = (id, ruta) => `/yo/rutas/${encodeURIComponent(id)}${ruta ? `/${encodeURIComponent(ruta)}` : ""}`;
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
    /** `actual` no hace falta si ingresó con una contraseña temporal */
    cambiarClave: (actual, nueva) => entrar("/yo/clave", { actual, nueva }, "PUT"),
    cambiarFoto: (foto) => json("/yo/foto", { foto }, "PUT"),
    guardarPreferencias: (p) => json("/yo/preferencias", p, "PUT"),
    /** cambios: { id: { estado, nota, anio, semestre } } solo con las que cambiaron. null = ya no está cursada */
    guardarMaterias: (carrera_id, cambios) => json("/yo/materias", { carrera_id, cambios }, "PUT"),
    avance: () => json("/yo/avance"),
    // ---- mis rutas: { nombre, preferencias, materias: [{ id, anio, semestre, comision }] }. `ruta`: su id o "elegida"
    ruta: (id, ruta) => json(rutas(id, ruta)),
    crearRuta: (id, r) => json(rutas(id), r),
    /** Con `guardar: false` en los cambios, devuelve cómo quedaría sin guardarla. */
    cambiarRuta: (id, ruta, cambios) => json(rutas(id, ruta), cambios, "PUT"),
    elegirRuta: (id, ruta) => json(`${rutas(id, ruta)}/elegir`, undefined, "PUT"),
    borrarRuta: (id, ruta) => pedir(rutas(id, ruta), undefined, "DELETE"),
    excelDeRuta: async (id, ruta) => (await pedir(`${rutas(id, ruta)}/excel`)).blob(),
    // ---- carreras y oferta
    periodo: () => json("/oferta/periodo"),        // el vigente
    periodos: () => json("/oferta/periodos"),      // todos los guardados
    carreras: async () => (await json("/carreras")).map((c) => ({
      ...c, tipo: tipoDeCarrera(c.nombre), plan_cargado: c.cantidad_materias > 0 })),
    carrera: (id) => json(de(id)),
    correlativas: (id) => json(`${de(id)}/correlativas`),
    /** `periodo`: uno guardado, ej. "2026-1". Sin él, el vigente. */
    oferta: (id, periodo) => json(`${de(id)}/oferta${periodo ? `?periodo=${encodeURIComponent(periodo)}` : ""}`),
    aulas: () => json("/aulas"),
    /** pedido: { aprobadas: [ids], preferencias: {...} } */
    planificar: (id, pedido) => json(`${de(id)}/planificar`, pedido),
    excel: async (id, pedido) => (await pedir(`${de(id)}/planificar/excel`, pedido)).blob(),
    // ---- solo quien administra
    elegirVigente: ({ anio, semestre }) => json("/oferta/periodo", { anio, semestre }, "PUT"),
    /** pedido: { url_pdf, anio, semestre, forzar }, todos opcionales. Sigue en segundo plano: ver `importacion` */
    importarPeriodo: (pedido) => json("/scraping/periodo", pedido),
    importacion: async () => (await json("/scraping/estado")).periodo,
    usuarios: () => json("/usuarios"),
    /** cambios: { nombre, email, desactivado }, los que hagan falta */
    cambiarUsuario: (id, cambios) => json(`/usuarios/${id}`, cambios, "PATCH"),
    /** Devuelve la contraseña temporal: no se puede volver a ver */
    blanquearClave: async (id) => (await json(`/usuarios/${id}/blanquear`, undefined, "POST")).clave,
    borrarUsuario: (id) => pedir(`/usuarios/${id}`, undefined, "DELETE"),
  };
})();
