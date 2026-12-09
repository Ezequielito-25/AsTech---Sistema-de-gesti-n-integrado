"""Cierre automático de la sesión después de un rato sin usar el sistema (10 minutos).

Todo pasa en el navegador, porque es el único que sabe si estás moviendo el mouse o escribiendo:
  1. Cualquier movimiento del mouse, tecla, toque o scroll reinicia la cuenta.
  2. Un minuto antes avisa abajo de la pantalla ("la sesión se cierra en 60 s").
  3. Al llegar a 10 minutos, primero guarda: toca "Guardar" en cada formulario o tabla que modificaste y
     todavía no guardaste (de a uno, esperando que termine cada guardado).
  4. Después recarga la página: el servidor arranca una sesión nueva, sin ingresar, y muestra el login
     con el aviso "se cerró por inactividad".

Lo que escribís en un formulario queda en el navegador hasta que tocás su botón; por eso el guardado lo
hace el navegador tocando ese botón, igual que si lo tocaras vos.
"""
import os

import streamlit as st

MINUTOS = 10
AVISO_SEGUNDOS = 60
PARAMETRO = "salida"
VALOR = "inactividad"

_JS = r"""
export default function (component) {
  const { data } = component;
  let s = window.__autocierre;
  if (!s) {
    s = window.__autocierre = { ultimo: Date.now(), sucios: new Set(), formActivo: null, cerrando: false,
                                corrida: 0, cfg: data };
    const FORM = '[data-testid="stForm"]';
    const formDe = (el) => (el && el.closest ? el.closest(FORM) : null);
    // Selectores, calendarios y el editor de celdas de las tablas se abren fuera de la página principal
    const enPortal = (el) => el && el.closest && !el.closest('[data-testid="stAppViewContainer"]');
    const esBotonGuardar = (el) => el && el.closest && el.closest('[data-testid="stFormSubmitButton"]');

    const actividad = () => {
      if (s.cerrando) return;
      s.ultimo = Date.now();
      ocultarAviso();
    };
    ["mousemove", "mousedown", "pointerdown", "keydown", "wheel", "touchstart", "scroll"].forEach((ev) =>
      document.addEventListener(ev, actividad, { capture: true, passive: true }));

    // ---- Qué formularios tienen cambios sin guardar
    const marcar = (form) => { if (form) s.sucios.add(form); };
    const alCambiar = (e) => {
      const f = formDe(e.target);
      if (f) { s.formActivo = f; marcar(f); }
      else if (enPortal(e.target)) marcar(s.formActivo);
    };
    document.addEventListener("input", alCambiar, true);
    document.addEventListener("change", alCambiar, true);
    document.addEventListener("pointerdown", (e) => {
      const f = formDe(e.target);
      if (f) {
        s.formActivo = f;
        if (esBotonGuardar(e.target)) s.sucios.delete(f);              // lo guardaste vos
        else if (e.target.closest('[data-testid="stDataFrame"]')) marcar(f);  // tocaste una tabla
      } else if (enPortal(e.target)) {
        marcar(s.formActivo);                                          // elegiste de una lista o fecha
      }
    }, true);
    document.addEventListener("keydown", (e) => {
      const f = formDe(e.target);
      if (!f) return;
      s.formActivo = f;
      if (e.key === "Enter" && e.target.tagName === "INPUT") s.sucios.delete(f);  // Enter guarda el formulario
      else if (e.target.closest('[data-testid="stDataFrame"]')) marcar(f);
    }, true);

    // ---- Aviso abajo de la pantalla
    let aviso = null;
    function mostrarAviso(texto, conBoton) {
      if (!aviso) {
        aviso = document.createElement("div");
        aviso.setAttribute("role", "status");
        aviso.style.cssText = "position:fixed;left:50%;bottom:24px;transform:translateX(-50%);z-index:999999;" +
          "background:#1F2937;color:#fff;padding:12px 18px;border-radius:10px;font:15px/1.4 sans-serif;" +
          "box-shadow:0 6px 24px rgba(0,0,0,.25);display:flex;gap:14px;align-items:center;max-width:92vw";
        aviso.innerHTML = '<span></span><button type="button" style="background:#fff;color:#1F2937;border:0;' +
          'border-radius:6px;padding:6px 12px;font-weight:600;cursor:pointer">Seguir usando</button>';
        document.body.appendChild(aviso);
      }
      aviso.querySelector("span").textContent = texto;
      aviso.querySelector("button").style.display = conBoton ? "" : "none";
    }
    function ocultarAviso() { if (aviso) { aviso.remove(); aviso = null; } }

    // ---- Guardar lo pendiente y salir
    const esperar = (ms) => new Promise((r) => setTimeout(r, ms));
    async function esperarGuardado(antes) {
      // Termina cuando la página volvió a dibujarse entera (y quedó quieta un momento), o a los 20 s
      const limite = Date.now() + 20000;
      while (Date.now() < limite && s.corrida === antes) await esperar(200);
      let vista = s.corrida;
      while (Date.now() < limite) {
        await esperar(900);
        if (s.corrida === vista) break;
        vista = s.corrida;
      }
    }
    async function guardarYSalir() {
      s.cerrando = true;
      const pendientes = [...s.sucios];
      let guardados = 0;
      for (const f of pendientes) {
        if (!document.contains(f)) continue;
        const boton = f.querySelector('[data-testid="stFormSubmitButton"] button');
        if (!boton || boton.disabled) continue;
        mostrarAviso("💾 Guardando tus cambios antes de cerrar la sesión…", false);
        const antes = s.corrida;
        boton.click();
        guardados++;
        await esperarGuardado(antes);
      }
      s.sucios.clear();
      mostrarAviso("🔒 Cerrando la sesión por inactividad…", false);
      const url = new URL(window.location.href);
      url.searchParams.set(s.cfg.parametro, s.cfg.valor);
      url.searchParams.set("guardados", String(guardados));
      window.location.replace(url.toString());
    }

    setInterval(() => {
      if (s.cerrando) return;
      const quieto = (Date.now() - s.ultimo) / 1000;
      const total = s.cfg.segundos;
      const resta = Math.ceil(total - quieto);
      if (resta <= 0) guardarYSalir();
      else if (resta <= s.cfg.aviso) {
        mostrarAviso(`⏳ Por inactividad, la sesión se cierra en ${resta} s` +
                     (s.sucios.size ? " (se guardan tus cambios)." : "."), true);
      }
    }, 1000);
  }
  // Se ejecuta de nuevo cada vez que la página termina de dibujarse
  s.cfg = data;
  s.corrida = data.corrida;
}
"""

_componente = st.components.v2.component("autocierre", js=_JS)


def vigilar():
    """Va al final de la página (solo con la sesión iniciada): cada vez que se dibuja entera, avisa al navegador
    para saber cuándo terminó un guardado."""
    corrida = st.session_state.get("_autocierre_corrida", 0) + 1
    st.session_state["_autocierre_corrida"] = corrida
    segundos = float(os.environ.get("AUTOCIERRE_SEGUNDOS") or MINUTOS * 60)   # la variable es solo para probarlo
    _componente(key="autocierre", data={"corrida": corrida, "segundos": segundos, "aviso": AVISO_SEGUNDOS,
                                        "parametro": PARAMETRO, "valor": VALOR})


def aviso_de_salida():
    """En el login: si la sesión se cerró sola, devuelve el texto para avisarlo (una vez) y limpia la dirección."""
    if st.query_params.get(PARAMETRO) == VALOR:
        try:
            guardados = int(st.query_params.get("guardados", 0))
        except ValueError:
            guardados = 0
        del st.query_params[PARAMETRO]
        if "guardados" in st.query_params:
            del st.query_params["guardados"]
        st.session_state["_autocierre_aviso"] = (
            f"La sesión se cerró sola después de {MINUTOS} minutos sin uso."
            + (f" Antes de salir se guardaron los cambios pendientes ({guardados} "
               f"{'formulario' if guardados == 1 else 'formularios'})." if guardados else ""))
    return st.session_state.get("_autocierre_aviso")
