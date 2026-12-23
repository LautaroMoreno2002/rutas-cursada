/*
 * Capa de datos: todas las vistas piden la información acá, y acá se llama a la API (src/api).
 * Si la API corre en otra dirección, alcanza con cambiar API_BASE.
 */
const Datos = (() => {
  const API_BASE = "http://localhost:8000";

  async function pedir(ruta, cuerpo) {
    const opciones = cuerpo && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cuerpo) };
    let r;
    try {
      r = await fetch(API_BASE + ruta, opciones);
    } catch (_) {
      throw new Error(`No hay conexión con la API en ${API_BASE}. Levantala desde src/ con: uvicorn api.main:app`);
    }
    if (!r.ok) {
      const { detail } = await r.json().catch(() => ({}));
      // FastAPI devuelve un texto, o una lista de errores de validación
      throw new Error(Array.isArray(detail) ? detail.map((d) => d.msg).join(". ") : detail || `Error ${r.status}`);
    }
    return r;
  }
  const json = async (ruta, cuerpo) => (await pedir(ruta, cuerpo)).json();
  const de = (id) => `/carreras/${encodeURIComponent(id)}`;

  /** La API no informa el tipo de carrera: se deduce del nombre para agrupar el listado. */
  function tipoDeCarrera(nombre) {
    const tipos = [["Tecnicatura", "Tecnicaturas"], ["Licenciatura", "Licenciaturas"], ["Ingeniería", "Ingenierías"],
                   ["Profesorado", "Profesorados"]];
    return tipos.find(([inicio]) => nombre.startsWith(inicio))?.[1] || "Otras carreras";
  }

  return {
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
