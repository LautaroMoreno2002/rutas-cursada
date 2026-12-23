/* Tema claro u oscuro. Se carga en el <head> para que la página no aparezca un instante en el otro. */
const Tema = (() => {
  const LLAVE = "rutas-tema", sistema = matchMedia("(prefers-color-scheme: dark)");
  let elegido = null;
  try { elegido = localStorage.getItem(LLAVE); } catch (_) { /* sin almacenamiento: sigue al sistema */ }
  const oscuro = () => (elegido ? elegido === "oscuro" : sistema.matches);

  function aplicar() {
    document.documentElement.dataset.tema = oscuro() ? "oscuro" : "claro";
    const boton = document.querySelector("#btn-tema");
    if (!boton) return;
    boton.textContent = oscuro() ? "☀" : "☾";
    boton.title = oscuro() ? "Usar el tema claro" : "Usar el tema oscuro";
    boton.setAttribute("aria-label", boton.title);
  }
  function cambiar() {
    elegido = oscuro() ? "claro" : "oscuro";
    try { localStorage.setItem(LLAVE, elegido); } catch (_) { /* dura hasta cerrar la página */ }
    aplicar();
  }
  sistema.addEventListener("change", aplicar);
  document.addEventListener("DOMContentLoaded", () => {
    aplicar();
    document.querySelector("#btn-tema").addEventListener("click", cambiar);
  });
  aplicar();
})();
