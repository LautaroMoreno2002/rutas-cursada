/* Guardado de lo que se edita. Las pantallas con datos editables devuelven una función `guardar` y avisan acá
 * cuando algo cambia. Nada llega a la base de datos hasta tocar "Guardar cambios". */
const Edicion = (() => {
  const barra = $("#barra-guardar"), mensaje = $("p", barra), dialogo = $("#dlg-salir");
  let pantalla = null;      // { guardar, hay, texto, sugerido, error }. null: no hay nada para editar
  let enCurso = null, pregunta = null;

  function pintar() {
    const { hay, texto, sugerido, error } = pantalla || {}, estado = enCurso ? "Guardando…" : error ? `No se pudo guardar. ${error}` : hay ? texto : "Todo guardado";
    barra.className = `barra-guardar ${!pantalla ? "oculto" : enCurso ? "" : error ? "error" : hay ? "pendiente" : ""}`;
    if (mensaje.textContent !== estado) mensaje.textContent = estado;
    $("#btn-guardar").disabled = !hay || Boolean(enCurso);
    $("#btn-descartar").classList.toggle("oculto", !hay || Boolean(sugerido || enCurso));
  }

  /** Al dibujar una pantalla: empieza sin cambios. Sin `guardar`, la barra no se ve. */
  function abrir(guardar) {
    pantalla = guardar ? { guardar } : null;
    pintar();
  }
  /** `sugerido`: el cambio no lo hizo la persona. Se puede guardar, pero no frena al irse. */
  function marcar(hay, texto = "Tenés cambios sin guardar", sugerido = false) {
    if (!pantalla) return;
    Object.assign(pantalla, { hay: Boolean(hay), texto, sugerido, error: "" });
    pintar();
  }

  async function mandar(esta) {
    try {
      await esta.guardar();
      Object.assign(esta, { hay: false, error: "" });
      toast("Cambios guardados");
      return true;
    } catch (e) {
      if (e.status === 401) cerrarSesion("Tu sesión venció y los últimos cambios no se guardaron. Ingresá de nuevo.");
      esta.error = e.message;
      return false;
    } finally {
      enCurso = null;
      $("#contenido").inert = false;
      pintar();
    }
  }
  /** Devuelve si quedó todo guardado. Si falla, los cambios siguen en la pantalla y se ve el motivo. */
  function guardar() {
    if (!enCurso && pantalla?.hay) {
      enCurso = mandar(pantalla);
      $("#contenido").inert = true;      // mientras guarda no se puede seguir editando
      pintar();
    }
    return enCurso || Promise.resolve(true);
  }

  /** Antes de irse o de recargar la pantalla. Devuelve false si prefiere quedarse, o "descartado" si no los guardó. */
  async function resolver() {
    await enCurso;
    if (!pantalla?.hay || pantalla.sugerido) return true;
    pregunta ||= new Promise((listo) => {
      dialogo.returnValue = "";
      dialogo.addEventListener("close", () => { pregunta = null; listo(dialogo.returnValue); }, { once: true });
      dialogo.showModal();
    });
    const respuesta = await pregunta;
    if (respuesta === "guardar") return guardar();
    if (respuesta !== "descartar") return false;
    marcar(false);
    return "descartado";
  }

  $("#btn-guardar").addEventListener("click", guardar);
  $("#btn-descartar").addEventListener("click", () => { marcar(false); navegar({ arriba: false }); });
  window.addEventListener("beforeunload", (e) => { if (enCurso || (pantalla?.hay && !pantalla.sugerido)) e.preventDefault(); });
  return { abrir, marcar, guardar, resolver };
})();
