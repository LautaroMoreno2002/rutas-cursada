/*
 * Capa de datos de la maqueta.
 *
 * Hoy lee window.DATOS (datos/datos.js, generado por datos/generar.py con las mismas
 * respuestas que devuelve la API). Para conectar la API real alcanza con cambiar
 * USAR_API a true y API_BASE: las vistas no cambian, porque todas piden los datos acá.
 */
const Datos = (() => {
  const USAR_API = false;
  const API_BASE = "http://localhost:8000";

  async function api(ruta, opciones) {
    const r = await fetch(API_BASE + ruta, opciones);
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
    return r.json();
  }

  const local = (clave) => {
    const v = window.DATOS?.[clave];
    if (v === undefined) throw new Error(`Sin datos de ejemplo para "${clave}"`);
    return structuredClone(v);
  };

  return {
    periodo: async () => (USAR_API ? api("/estado") : local("estado")).oferta.periodo,
    carreras: async () => (USAR_API ? api("/carreras") : local("carreras")),
    carrera: async (id) => (USAR_API ? api(`/carreras/${id}`) : local(`${id}/detalle`)),
    correlativas: async (id) => (USAR_API ? api(`/carreras/${id}/correlativas`) : local(`${id}/correlativas`)),
    oferta: async (id) => (USAR_API ? api(`/carreras/${id}/oferta`) : local(`${id}/oferta`)),
    escenarios: async () => local("escenarios/indice"),
    escenario: async (id) => local(`escenarios/${id}`),
    /** POST /carreras/{id}/planificar. En la maqueta devuelve el escenario precalculado más parecido. */
    planificar: async (carreraId, pedido, escenarioId) =>
      USAR_API
        ? api(`/carreras/${carreraId}/planificar`, {
            method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(pedido),
          })
        : local(`escenarios/${escenarioId}`),
    tienePlan: (id) => Boolean(window.DATOS?.[`${id}/detalle`]) || USAR_API,
  };
})();
