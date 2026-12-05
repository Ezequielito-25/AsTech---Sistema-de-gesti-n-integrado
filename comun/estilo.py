"""Estilo visual: moderno, claro y limpio, inspirado en iPhone (iOS).

- Fondo gris muy claro con brillos de color suaves.
- Tarjetas blancas tipo vidrio esmerilado, con sombras suaves y bordes redondeados.
- Botones "flotantes": forma de píldora, sombra que crece al pasar el mouse y efecto de presión al tocar.
- Menús como control segmentado de iPhone. Sin barra lateral.
- El color de acento (--acento) cambia según el sistema: azul AsTech, violeta Finanzas, verde Amway.
"""
import streamlit as st

CSS = """
:root {
    --acento: #007AFF;
    --acento-2: #4DA3FF;
    --acento-sombra: rgba(0, 122, 255, .35);
    --tinta: #1C1C1E;
    --tinta-2: #3A3A3C;
    --gris: #8E8E93;
    --fondo: #F2F2F7;
    --linea: rgba(60, 60, 67, .12);
    --vidrio: rgba(255, 255, 255, .72);
    --sombra-1: 0 1px 2px rgba(0, 0, 0, .04), 0 6px 18px rgba(0, 0, 0, .06);
    --sombra-2: 0 4px 10px rgba(0, 0, 0, .06), 0 16px 36px rgba(0, 0, 0, .12);
    --suave: cubic-bezier(.2, .8, .2, 1);
}

html, body, [data-testid="stApp"] { -webkit-font-smoothing: antialiased; }

[data-testid="stApp"] {
    background:
        radial-gradient(900px 520px at 8% -12%, rgba(90, 200, 250, .20), transparent 60%),
        radial-gradient(820px 520px at 105% 0%, rgba(175, 82, 222, .13), transparent 58%),
        radial-gradient(1000px 640px at 50% 125%, rgba(52, 199, 89, .10), transparent 60%),
        var(--fondo);
    background-attachment: fixed;
    color: var(--tinta);
}

/* Sin barra lateral ni barra de herramientas de Streamlit */
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="stExpandSidebarButton"],
header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"] {
    display: none !important;
}

.block-container {
    max-width: 1180px !important;
    padding: 1.4rem 2rem 5rem !important;
    padding-bottom: calc(5rem + env(safe-area-inset-bottom)) !important;
}

/* ---------- Títulos ---------- */
h1 {
    font-weight: 700 !important;
    letter-spacing: -.028em;
    color: var(--tinta) !important;
    font-size: 2.05rem !important;
}
h2, h3 {
    font-weight: 650 !important;
    letter-spacing: -.018em;
    color: var(--tinta) !important;
}
[data-testid="stCaptionContainer"] p { color: var(--gris) !important; }

/* ---------- Botones flotantes ---------- */
button[kind="secondary"], button[kind="secondaryFormSubmit"], [data-testid="stDownloadButton"] button {
    background: var(--vidrio) !important;
    -webkit-backdrop-filter: blur(20px) saturate(180%);
    backdrop-filter: blur(20px) saturate(180%);
    border: 1px solid rgba(255, 255, 255, .75) !important;
    border-radius: 999px !important;
    padding: .5rem 1.25rem !important;
    color: var(--tinta) !important;
    font-weight: 600 !important;
    box-shadow: var(--sombra-1), inset 0 1px 0 rgba(255, 255, 255, .9);
    transition: transform .2s var(--suave), box-shadow .2s var(--suave), background .2s;
}
button[kind="secondary"] p, button[kind="secondaryFormSubmit"] p, [data-testid="stDownloadButton"] button p {
    color: var(--tinta) !important;
    font-weight: 600 !important;
}
button[kind^="primary"] {
    background: linear-gradient(180deg, var(--acento-2), var(--acento)) !important;
    border: none !important;
    border-radius: 999px !important;
    padding: .55rem 1.4rem !important;
    color: #fff !important;
    font-weight: 600 !important;
    box-shadow: 0 8px 20px var(--acento-sombra), inset 0 1px 0 rgba(255, 255, 255, .28);
    transition: transform .2s var(--suave), box-shadow .2s var(--suave), filter .2s;
}
button[kind^="primary"] p { color: #fff !important; font-weight: 600 !important; }

button[kind^="primary"]:hover, button[kind="secondary"]:hover, button[kind="secondaryFormSubmit"]:hover,
[data-testid="stDownloadButton"] button:hover {
    transform: translateY(-2px);
    box-shadow: var(--sombra-2);
}
button[kind^="primary"]:hover { box-shadow: 0 14px 28px var(--acento-sombra); filter: brightness(1.04); }
button[kind^="primary"]:active, button[kind="secondary"]:active, button[kind="secondaryFormSubmit"]:active,
[data-testid="stDownloadButton"] button:active {
    transform: scale(.96);
    transition-duration: .08s;
}
button:disabled, button[disabled] {
    opacity: .45;
    transform: none !important;
    box-shadow: none !important;
}

/* ---------- Menú de secciones: control segmentado de iPhone ---------- */
[class*="st-key-menu_"] { align-items: center; }
[class*="st-key-menu_"] [data-testid="stButtonGroup"] { display: flex; justify-content: center; }
[class*="st-key-menu_"] [role="radiogroup"],
[data-testid="stTabs"] [role="tablist"] {
    display: inline-flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 2px;
    padding: 3px;
    width: fit-content;
    max-width: 100%;
    background: rgba(118, 118, 128, .12);
    border: none !important;
    border-radius: 14px;
    box-shadow: inset 0 1px 2px rgba(0, 0, 0, .04);
}
button[data-variant="segmented_control"], [data-testid="stTab"] {
    border: none !important;
    border-radius: 11px !important;
    background: transparent !important;
    padding: .42rem 1.1rem !important;
    min-height: 0 !important;
    box-shadow: none !important;
    transition: background .2s var(--suave), box-shadow .2s var(--suave);
}
button[data-variant="segmented_control"] p, [data-testid="stTab"] p {
    color: var(--tinta-2) !important;
    font-weight: 500 !important;
}
button[data-variant="segmented_control"]:hover, [data-testid="stTab"]:hover {
    background: rgba(255, 255, 255, .55) !important;
}
button[data-variant="segmented_control"][data-selected="true"], [data-testid="stTab"][data-selected="true"] {
    background: #fff !important;
    box-shadow: 0 3px 8px rgba(0, 0, 0, .12), 0 1px 1px rgba(0, 0, 0, .04) !important;
}
button[data-variant="segmented_control"][data-selected="true"] p { color: var(--acento) !important; font-weight: 650 !important; }
[data-testid="stTab"][data-selected="true"] p { color: var(--tinta) !important; font-weight: 650 !important; }
/* rayita de la pestaña elegida (se reemplaza por la tarjeta blanca) */
[data-testid="stTab"] > div:not([data-testid]) { display: none !important; }
[data-testid="stTabs"] [role="tablist"]::after, [data-testid="stTabs"] [role="tablist"]::before { display: none !important; }

/* ---------- Tarjetas: formularios, desplegables, métricas ---------- */
[data-testid="stForm"], [data-testid="stExpander"] details, [data-testid="stMetric"] {
    background: rgba(255, 255, 255, .82);
    -webkit-backdrop-filter: blur(18px) saturate(170%);
    backdrop-filter: blur(18px) saturate(170%);
    border: 1px solid rgba(255, 255, 255, .8) !important;
    border-radius: 22px !important;
    box-shadow: var(--sombra-1);
}
[data-testid="stForm"] { padding: 1.2rem 1.35rem !important; }
[data-testid="stExpander"] details { overflow: hidden; }
[data-testid="stExpander"] summary { padding: .85rem 1.1rem !important; }
[data-testid="stExpander"] summary p { font-weight: 600 !important; color: var(--tinta) !important; }
[data-testid="stExpander"] summary:hover p { color: var(--acento) !important; }

[data-testid="stMetric"] { padding: 1rem 1.2rem !important; }
[data-testid="stMetricLabel"] p {
    color: var(--gris) !important;
    font-size: .78rem !important;
    font-weight: 600 !important;
    text-transform: uppercase;
    letter-spacing: .04em;
}
[data-testid="stMetricValue"] { font-weight: 700 !important; letter-spacing: -.02em; color: var(--tinta) !important; }

/* ---------- Campos ---------- */
[data-baseweb="input"], [data-baseweb="textarea"], [data-baseweb="select"] > div {
    background: #fff !important;
    border-radius: 12px !important;
    border-color: var(--linea) !important;
    transition: box-shadow .2s, border-color .2s;
}
[data-baseweb="input"]:focus-within, [data-baseweb="textarea"]:focus-within,
[data-baseweb="select"] > div:focus-within {
    border-color: var(--acento) !important;
    box-shadow: 0 0 0 4px color-mix(in srgb, var(--acento) 18%, transparent) !important;
}
[data-testid="stWidgetLabel"] p { color: var(--tinta-2) !important; font-weight: 500; }

[data-baseweb="popover"] [data-baseweb="menu"], [data-baseweb="popover"] ul, [role="listbox"] {
    background: rgba(255, 255, 255, .96) !important;
    border-radius: 14px !important;
    box-shadow: var(--sombra-2) !important;
}

[data-testid="stFileUploader"] section {
    background: rgba(255, 255, 255, .7) !important;
    border: 1.5px dashed rgba(60, 60, 67, .22) !important;
    border-radius: 18px !important;
}

/* ---------- Tablas, avisos y barras ---------- */
[data-testid="stDataFrame"], [data-testid="stTable"] {
    border-radius: 18px;
    overflow: hidden;
    box-shadow: 0 1px 2px rgba(60, 70, 110, .06), 0 6px 18px rgba(60, 70, 110, .07);
    background: #FAFBFD;
    border: 1px solid #E3E8F2;
}

/* ---------- Manual de productos ---------- */
.manual-hoja {
    width: 100%; display: block; border-radius: 16px;
    box-shadow: 0 1px 2px rgba(0,0,0,.06), 0 8px 24px rgba(0,0,0,.08);
    background: #fff;
}
.manual-hoja-grande { border-radius: 12px; box-shadow: none; }
.manual-tarjeta {
    background: var(--marca-fondo); border-radius: 22px; overflow: hidden;
    box-shadow: 0 1px 2px rgba(0,0,0,.05), 0 8px 22px rgba(0,0,0,.07);
}
.manual-portada { width: 100%; display: block; aspect-ratio: 5 / 4; object-fit: cover; }
.manual-tarjeta-texto { padding: .9rem 1.1rem 1rem; }
.manual-marca { font-weight: 800; letter-spacing: .14em; font-size: 1.15rem; color: var(--marca); }
.manual-que { color: #3A3A44; font-size: .92rem; margin-top: .15rem; }
.manual-cuenta { color: #8E8E93; font-size: .8rem; margin-top: .35rem; }
.manual-titulo {
    background: var(--marca-fondo); border-left: 6px solid var(--marca);
    border-radius: 18px; padding: .9rem 1.2rem; margin: .4rem 0 .9rem;
}
.manual-titulo span { font-weight: 800; letter-spacing: .14em; font-size: 1.5rem; color: var(--marca); }
.manual-titulo small { display: block; color: #3A3A44; font-size: .95rem; margin-top: .1rem; }
.manual-paginas { text-align: center; color: #6E6E73; font-size: .9rem; }
[data-testid="stAlert"] > div { border-radius: 16px !important; border: none !important; }
hr { border-color: var(--linea) !important; }

/* ---------- Pantalla de inicio ---------- */
.inicio { text-align: center; padding: 7vh 0 2.2rem; }
.inicio-fecha {
    color: var(--gris);
    font-size: .82rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: .08em;
}
.inicio-saludo {
    font-size: 1.75rem;
    font-weight: 700;
    letter-spacing: -.025em;
    color: var(--tinta);
    line-height: 1.2;
    margin-top: .35rem;
}

/* ---------- Reloj digital ---------- */
[data-reloj] { font-variant-numeric: tabular-nums; white-space: nowrap; }
.reloj-grande {
    font-size: 5.4rem;
    font-weight: 700;
    letter-spacing: -.045em;
    line-height: 1;
    margin-top: .25rem;
    color: var(--tinta);
    background: linear-gradient(180deg, #1C1C1E 30%, #4A4A52);
    -webkit-background-clip: text;
    background-clip: text;
    -webkit-text-fill-color: transparent;
}
.reloj-barra {
    display: flex;
    justify-content: flex-end;
    align-items: baseline;
    gap: .65rem;
    padding-right: .2rem;
}
.reloj-saludo { color: var(--gris); font-size: .93rem; font-weight: 500; white-space: nowrap; }
.reloj-chico { font-size: 1.3rem; font-weight: 700; letter-spacing: -.02em; color: var(--tinta); }
.reloj-chico .reloj-s { color: var(--gris); font-size: .72em; font-weight: 600; margin-left: 1px; }
[data-testid="stHtml"] { width: 100%; }
.inicio-sub { color: var(--gris); font-size: 1.05rem; margin-top: .4rem; }

.st-key-inicio_apps { max-width: 620px; margin: 0 auto; }
[data-testid="stVerticalBlock"]:has(> [class*="st-key-app_"]) { align-items: center; }
[class*="st-key-app_"] button {
    position: relative;
    width: 150px;
    min-height: 0 !important;
    padding: 146px 0 0 !important;
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    -webkit-backdrop-filter: none;
    backdrop-filter: none;
    transition: transform .25s var(--suave) !important;
}
[class*="st-key-app_"] button::before {
    content: "";
    position: absolute;
    top: 6px;
    left: 50%;
    width: 124px;
    height: 124px;
    margin-left: -62px;
    border-radius: 28px;
    background-size: cover;
    transition: box-shadow .25s var(--suave);
}
[class*="st-key-app_"] button p {
    font-size: 1.08rem !important;
    font-weight: 650 !important;
    color: var(--tinta) !important;
    letter-spacing: -.01em;
}
[class*="st-key-app_"] button:hover { transform: translateY(-7px) scale(1.03); box-shadow: none !important; }
[class*="st-key-app_"] button:active { transform: scale(.94); }
.app-sub { text-align: center; color: var(--gris); font-size: .84rem; margin-top: -.35rem; }
/* Avisos del día (debajo de los íconos): una tarjeta por sistema; tocar un aviso lleva a esa pantalla */
.st-key-inicio_avisos { max-width: 900px; margin: 2.2rem auto 0; width: 100%; }
[class*="st-key-avisos_"] {
    background: rgba(255, 255, 255, .62); border: 1px solid rgba(0, 0, 0, .05); border-radius: 22px;
    padding: .85rem .8rem .9rem; gap: .45rem !important;
    box-shadow: 0 10px 28px rgba(30, 40, 70, .07); backdrop-filter: blur(14px);
}
.aviso-titulo { font-size: .74rem; font-weight: 700; letter-spacing: .08em; text-transform: uppercase;
                color: var(--c); padding: .1rem .3rem 0; line-height: 1.4; margin-bottom: .35rem; }
[class*="st-key-avisos_"] [data-testid="stElementContainer"]:has(.aviso-titulo) { margin-bottom: 0 !important; }
[class*="st-key-aviso_"] button { position: relative; }
[class*="st-key-aviso_"] button::after {
    content: "›"; position: absolute; right: .8rem; top: 50%; transform: translateY(-52%);
    font-size: 1.25rem; color: #B4B8C2; font-weight: 400;
}
[class*="st-key-aviso_"] button > div, [class*="st-key-aviso_"] button [data-testid="stMarkdownContainer"] {
    width: 100%; justify-content: flex-start !important; text-align: left !important;
}
.aviso-vacio { color: var(--gris); font-size: .9rem; padding: .35rem .3rem; }
[class*="st-key-aviso_"] button {
    justify-content: flex-start !important; text-align: left; min-height: 0 !important;
    padding: .55rem 1.9rem .55rem .75rem !important; border-radius: 14px !important; box-shadow: none !important;
    background: #F6F7FA !important; border: 1px solid transparent !important;
}
[class*="st-key-aviso_"] button:hover { background: #EEF1F6 !important; transform: none !important; }
[class*="st-key-aviso_"] button p { text-align: left; font-size: .87rem !important; line-height: 1.35;
                                     font-weight: 500 !important; color: #2C2C3A !important; }
[class*="st-key-aviso_"] button p + p { font-size: .78rem !important; color: var(--gris) !important;
                                         font-weight: 400 !important; margin-top: .1rem; }
[class*="st-key-aviso_alerta_"] button { background: #FFF5E8 !important; }
[class*="st-key-aviso_alerta_"] button:hover { background: #FFEDD6 !important; }
[class*="st-key-aviso_alerta_"] button p:first-child { color: #7A4300 !important; }
[class*="st-key-aviso_ok_"] button { background: #EEF8F0 !important; }
[class*="st-key-aviso_ok_"] button p:first-child { color: #1D6B35 !important; }
.st-key-inicio_salir { align-items: center; margin-top: 2.2rem; }
.st-key-inicio_salir button { padding: .35rem 1rem !important; }
.st-key-inicio_salir button p { color: var(--gris) !important; font-weight: 500 !important; font-size: .9rem; }

/* ---------- Barra superior flotante (dentro de cada sistema) ---------- */
.st-key-barra {
    position: sticky;
    top: .6rem;
    z-index: 100;
    background: rgba(255, 255, 255, .7);
    -webkit-backdrop-filter: blur(24px) saturate(180%);
    backdrop-filter: blur(24px) saturate(180%);
    border: 1px solid rgba(255, 255, 255, .8);
    border-radius: 24px;
    padding: .45rem .7rem;
    box-shadow: var(--sombra-1);
    margin-bottom: .9rem;
}
[data-testid="stVerticalBlock"]:has(> .st-key-nav_salir) { align-items: flex-end; }
.st-key-barra [data-testid="stMarkdownContainer"] { margin-bottom: 0 !important; }
.st-key-barra [data-testid="stElementContainer"]:has(.marca) { margin-bottom: 0 !important; }
.st-key-nav_inicio button, .st-key-nav_salir button { padding: .38rem 1rem !important; }
.marca { display: flex; align-items: center; justify-content: flex-start; gap: .6rem; height: 40px; }
.marca svg { border-radius: 9px; box-shadow: 0 4px 10px var(--acento-sombra); }
.marca span { font-size: 1.15rem; font-weight: 700; letter-spacing: -.02em; color: var(--tinta); }
[class*="st-key-menu_"] { margin-bottom: .4rem; }

/* ---------- Ingreso ---------- */
.login-icono { text-align: center; padding-top: 6vh; padding-bottom: .5rem; }
.login-cabecera { text-align: center; padding: 0 0 1.4rem; }
.login-icono svg { border-radius: 11px; box-shadow: 0 8px 18px rgba(0, 0, 0, .2); }
.login-titulo { font-size: 1.75rem; font-weight: 700; letter-spacing: -.025em; color: var(--tinta); margin-top: .5rem; }
.login-sub { color: var(--gris); margin-top: .2rem; }

/* =====================================================================
   ADAPTACIÓN A CADA PANTALLA
   ===================================================================== */

/* ---------- Monitores grandes: más ancho útil y todo un poco más grande ---------- */
@media (min-width: 1600px) {
    .block-container { max-width: 1440px !important; padding-left: 3rem !important; padding-right: 3rem !important; }
    .st-key-inicio_apps { max-width: 760px; }
    [class*="st-key-app_"] button { width: 176px; padding-top: 170px !important; }
    [class*="st-key-app_"] button::before { width: 144px; height: 144px; margin-left: -72px; border-radius: 32px; }
    [class*="st-key-app_"] button p { font-size: 1.2rem !important; }
    .reloj-grande { font-size: 6.6rem; }
    .inicio-saludo { font-size: 2rem; }
}
@media (min-width: 1900px) { html { font-size: 17px; } }
@media (min-width: 2400px) {
    html { font-size: 19px; }
    .block-container { max-width: 1760px !important; }
}

/* ---------- Notebooks (pantallas bajas): menos espacio vacío arriba ---------- */
@media (max-height: 820px) and (min-width: 641px) {
    .inicio { padding-top: 2.5vh; padding-bottom: 1.4rem; }
    .reloj-grande { font-size: 4.4rem; }
    .inicio-saludo { font-size: 1.5rem; }
    .login-icono { padding-top: 3vh; }
    .st-key-inicio_salir { margin-top: 2rem; }
}

/* ---------- Tablets y notebooks chicas: métricas de a dos por fila ---------- */
@media (max-width: 1024px) {
    .block-container { padding-left: 1.4rem !important; padding-right: 1.4rem !important; }
    .reloj-chico .reloj-s { display: none; }
    [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [data-testid="stMetric"]) {
        flex-wrap: wrap !important;
        gap: .75rem !important;
    }
    [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [data-testid="stMetric"]) > [data-testid="stColumn"] {
        flex: 1 1 calc(50% - .75rem) !important;
        min-width: calc(50% - .75rem) !important;
        width: auto !important;
    }
}

/* ---------- Celulares ---------- */
@media (max-width: 640px) {
    .block-container { padding: .8rem .85rem 4rem !important; }
    h1 { font-size: 1.6rem !important; }
    h2 { font-size: 1.3rem !important; }
    h3 { font-size: 1.12rem !important; }

    /* Inicio: los tres íconos en fila, como en el iPhone */
    .st-key-inicio_apps [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; gap: .4rem !important; }
    .st-key-inicio_apps [data-testid="stColumn"] { min-width: 0 !important; flex: 1 1 0 !important; width: auto !important; }
    [class*="st-key-app_"] button { width: 96px; padding-top: 96px !important; }
    [class*="st-key-app_"] button::before { width: 80px; height: 80px; margin-left: -40px; border-radius: 18px; }
    [class*="st-key-app_"] button p { font-size: .92rem !important; }
    .app-sub { display: none; }
    .inicio { padding-top: 4vh; }
    .reloj-grande { font-size: 4.6rem; }
    .inicio-saludo { font-size: 1.4rem; }
    .login-titulo { font-size: 1.45rem; }

    /* Barra superior en una sola línea: Inicio · logo · Salir */
    .st-key-barra { top: .4rem; border-radius: 20px; padding: .35rem .5rem; }
    .st-key-barra [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; gap: .4rem !important; }
    .st-key-barra [data-testid="stColumn"] { min-width: 0 !important; width: auto !important; flex: 1 1 auto !important; }
    .marca span { display: none; }
    .marca { justify-content: center; }
    .reloj-saludo, .reloj-chico .reloj-s { display: none; }
    .reloj-chico { font-size: 1.1rem; }

    /* Menú de secciones: se acomoda en dos renglones, así se ven siempre todas */
    [class*="st-key-menu_"] [role="radiogroup"] { flex-wrap: wrap !important; justify-content: center; }
    [class*="st-key-menu_"] button[data-variant="segmented_control"] { padding: .45rem .8rem !important; }

    /* Pestañas internas: se deslizan con el dedo en vez de amontonarse */
    [data-testid="stTabs"] [role="tablist"] {
        flex-wrap: nowrap !important;
        justify-content: flex-start;
        overflow-x: auto;
        scrollbar-width: none;
        -webkit-overflow-scrolling: touch;
    }
    [data-testid="stTabs"] [role="tablist"]::-webkit-scrollbar { display: none; }
    [data-testid="stTab"] {
        flex: 0 0 auto;
        white-space: nowrap;
        padding: .45rem .85rem !important;
    }

    /* Métricas de a dos por fila (en lugar de una debajo de otra) */
    [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [data-testid="stMetric"]) {
        flex-direction: row !important;
    }
    [data-testid="stMetric"] { padding: .8rem .9rem !important; }
    [data-testid="stMetricValue"] { font-size: 1.45rem !important; }

    /* Tarjetas y formularios más compactos */
    [data-testid="stForm"] { padding: .9rem !important; border-radius: 18px !important; }
    [data-testid="stExpander"] details { border-radius: 18px !important; }

    /* Botones cómodos para el dedo (mínimo 44 px, como pide Apple) */
    button[kind^="primary"], button[kind="secondary"], button[kind="secondaryFormSubmit"],
    [data-testid="stDownloadButton"] button { min-height: 44px; }

    /* Letra de 16 px en los campos: así el iPhone no hace zoom al tocarlos */
    input, textarea, [data-baseweb="select"] div { font-size: 16px !important; }
}

/* ---------- Pantallas táctiles: sin efecto "hover" que queda trabado al tocar ---------- */
@media (hover: none) {
    button[kind^="primary"]:hover, button[kind="secondary"]:hover, button[kind="secondaryFormSubmit"]:hover,
    [data-testid="stDownloadButton"] button:hover, [class*="st-key-app_"] button:hover {
        transform: none;
    }
}

@media (prefers-reduced-motion: reduce) {
    *, *::before, *::after { transition: none !important; animation: none !important; }
}
"""


def aplicar():
    """Aplica el estilo a la página actual (también a la pantalla de ingreso)."""
    st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)
