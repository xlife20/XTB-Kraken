import streamlit as st

THEMES = {
    "⚡ Quantum Cyan & Orange": {
        "bg": "radial-gradient(circle at 15% 10%, #0D1B38 0%, #060911 55%, #030508 100%)",
        "surf": "#0A1122", "surf2": "#101B36", "grid": "#1B2E52",
        "c1": "#00F3FF", "c2": "#FF5722", "c3": "#00FF66", "txt": "#E2E8F0"
    },
    "🟠 Kraken Pro Terminal": {
        "bg": "#0B0E14",
        "surf": "#111622", "surf2": "#182030", "grid": "#263147",
        "c1": "#FF5722", "c2": "#00C805", "c3": "#38BDF8", "txt": "#F1F5F9"
    },
    "🟢 Matrix Cyber Green": {
        "bg": "radial-gradient(circle at 20% 10%, #062114 0%, #030A06 60%, #010402 100%)",
        "surf": "#05140C", "surf2": "#0A2416", "grid": "#14472B",
        "c1": "#00FF66", "c2": "#FF3B30", "c3": "#34D399", "txt": "#D1FAE5"
    },
    "🟣 Cyberpunk Neon": {
        "bg": "radial-gradient(circle at 15% 10%, #240B36 0%, #0B0514 60%, #05020A 100%)",
        "surf": "#140824", "surf2": "#210E3B", "grid": "#3D1A6B",
        "c1": "#FF007F", "c2": "#00F3FF", "c3": "#C084FC", "txt": "#F3E8FF"
    },
}

def get_active_theme():
    if "theme_name" not in st.session_state:
        st.session_state.theme_name = "⚡ Quantum Cyan & Orange"
    if "hud_shape" not in st.session_state:
        st.session_state.hud_shape = "Colțuri Teșite (Sci-Fi)"
    return THEMES[st.session_state.theme_name]

def apply_global_theme():
    th = get_active_theme()
    is_sci_fi = "Teșite" in st.session_state.hud_shape
    clip_css = "clip-path: polygon(0 0, calc(100% - 14px) 0, 100% 14px, 100% 100%, 14px 100%, 0 calc(100% - 14px));" if is_sci_fi else "border-radius: 12px;"
    btn_clip = "clip-path: polygon(10px 0, 100% 0, 100% calc(100% - 10px), calc(100% - 10px) 100%, 0 100%, 0 10px);" if is_sci_fi else "border-radius: 8px;"

    st.markdown(f"""
    <style>
    @import url('https://fonts.{".".join(["googleapis", "com"])}/css2?family=Inter:wght@400;600;700&family=JetBrains+Mono:wght@400;700&family=Orbitron:wght@600;800&display=swap');

    /* 1. FUNDAL GLOBAL & TEXTE */
    .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {{
        background: {th['bg']} !important;
        color: {th['txt']} !important;
        font-family: 'Inter', sans-serif !important;
    }}
    .block-container {{ padding: 0.8rem 1.2rem 3rem 1.2rem !important; max-width: 100% !important; }}
    header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"] {{ display: none !important; }}
    h1, h2, h3, h4, h5, h6, .stMarkdown p, label {{ color: {th['txt']} !important; }}
    h1, h2, h3, h4, h5 {{ font-family: 'Orbitron', sans-serif !important; letter-spacing: 0.8px; }}
    a {{ color: {th['c1']} !important; }}

    /* 2. CARDURI UNIFICATE PENTRU TOATE PAGINILE */
    .hud-box, .ac-card, .kc {{
        background: linear-gradient(135deg, {th['surf2']}E6 0%, {th['surf']}F5 100%) !important;
        border: 1px solid {th['c1']}66 !important;
        {clip_css}
        padding: 12px 16px;
        box-shadow: 0 0 22px {th['c1']}20;
    }}
    .hud-title, .ac-ttl {{ font-family: 'Orbitron', sans-serif !important; font-size: 0.72rem; color: {th['c1']} !important; letter-spacing: 1.1px; text-transform: uppercase; margin-bottom: 6px; }}
    .hud-val {{ font-family: 'JetBrains Mono', monospace !important; font-size: 1.5rem; font-weight: 700; color: #FFFFFF !important; text-shadow: 0 0 12px {th['c1']}80; }}
    .hud-sub, .ac-pas-sub, .ac-sub {{ font-size: 0.76rem; color: {th['txt']}AA !important; margin-top: 3px; }}
    .ac-pas-val {{ font-family: 'JetBrains Mono', monospace !important; font-size: 1.35rem; font-weight: 800; color: {th['c3']} !important; }}
    .kc-sym {{ font-family: 'Orbitron', sans-serif !important; font-size: 14px; font-weight: 800; color: {th['c1']} !important; }}
    .kc-bar-fill {{ background: linear-gradient(90deg, {th['c1']}, {th['c2']}) !important; }}

    /* 3. TABELE (CHENAR + INTERIOR GLIDE DATA GRID) */
    [data-testid="stDataFrame"] {{
        --gdg-bg-cell: {th['surf']} !important;
        --gdg-bg-cell-medium: {th['surf2']} !important;
        --gdg-bg-header: {th['surf2']} !important;
        --gdg-bg-header-has-focus: {th['grid']} !important;
        --gdg-bg-header-hovered: {th['grid']} !important;
        --gdg-text-dark: {th['txt']} !important;
        --gdg-text-medium: {th['txt']}CC !important;
        --gdg-text-light: {th['txt']}99 !important;
        --gdg-text-header: {th['c1']} !important;
        --gdg-border-color: {th['grid']} !important;
        --gdg-horizontal-border-color: {th['grid']} !important;
        --gdg-accent-color: {th['c1']} !important;
        --gdg-accent-light: {th['c1']}25 !important;
        --gdg-selection-color: {th['c1']}30 !important;
        border: 1px solid {th['c1']}77 !important;
        {clip_css}
        box-shadow: 0 0 24px {th['c1']}22 !important;
        background: {th['surf']} !important;
        padding: 4px !important;
        overflow: hidden !important;
    }}
    [data-testid="stDataFrame"] > div {{ background: {th['surf']} !important; }}

    /* 4. INPUT-URI, SELECTBOX & FILE UPLOADER */
    div[data-baseweb="input"] > div, div[data-baseweb="select"] > div, [data-testid="stFileUploaderDropzone"] {{
        background-color: {th['surf']} !important;
        border: 1px solid {th['c1']}66 !important;
        color: {th['txt']} !important;
        {btn_clip}
    }}
    input {{ color: {th['txt']} !important; }}
    ul[data-baseweb="menu"] {{ background-color: {th['surf2']} !important; border: 1px solid {th['c1']}66 !important; }}
    ul[data-baseweb="menu"] li {{ color: {th['txt']} !important; }}

    /* 5. BUTOANE & NAVIGARE */
    div.stButton > button, div[data-testid="stPopover"] > button {{
        background: linear-gradient(90deg, {th['c1']}25 0%, {th['surf2']} 100%) !important;
        color: {th['txt']} !important;
        font-family: 'Orbitron', sans-serif !important;
        font-size: 0.74rem !important;
        border: 1px solid {th['c1']}66 !important;
        {btn_clip}
        padding: 0.5rem 0.6rem !important;
    }}
    div.stButton > button:hover, div[data-testid="stPopover"] > button:hover {{
        border-color: {th['c2']} !important;
        box-shadow: 0 0 14px {th['c2']}40 !important;
        color: #FFFFFF !important;
    }}
    button[kind="primary"], button[kind="primary"] * {{ color: {th['c2']} !important; border-color: {th['c2']} !important; }}
    div.stButton > button[kind="tertiary"] {{ background: transparent !important; border: none !important; clip-path: none !important; padding: 0 !important; box-shadow: none !important; }}
    div.stButton > button[kind="tertiary"] p {{ font-family: 'Inter', sans-serif !important; font-size: 12px !important; color: {th['txt']} !important; }}
    div[data-testid="stPopover"] > button p {{ font-size: 1.1rem !important; margin: 0 !important; }}
    div[data-testid="stPopover"] > button svg {{ display: none !important; }}
    div[data-testid="stPopoverBody"] {{ background: {th['surf2']} !important; border: 1px solid {th['c1']}88 !important; }}

    /* 6. ALERTE & GRAFICE */
    [data-testid="stAlert"] {{ background: {th['surf2']} !important; border: 1px solid {th['c1']}66 !important; color: {th['txt']} !important; }}
    [data-testid="stVegaLiteChart"] {{ background: {th['surf']} !important; border: 1px solid {th['c1']}55 !important; {clip_css} padding: 8px !important; }}
    </style>
    """, unsafe_allow_html=True)
    return th

def render_settings_button():
    with st.popover("⚙️", use_container_width=True):
        st.markdown("**🎨 Personalizare Totală**")
        new_th = st.selectbox("Temă Culori", list(THEMES.keys()), index=list(THEMES.keys()).index(st.session_state.theme_name))
        new_sh = st.radio("Formă Carduri & Tabele", ["Colțuri Teșite (Sci-Fi)", "Colțuri Rotunjite (Modern)"], index=0 if "Teșite" in st.session_state.hud_shape else 1)
        if new_th != st.session_state.theme_name or new_sh != st.session_state.hud_shape:
            st.session_state.theme_name = new_th
            st.session_state.hud_shape = new_sh
            st.rerun()
        st.markdown("---")
        if st.button("🔄 Refresh Prețuri Live", use_container_width=True):
            st.cache_data.clear()
            st.rerun()
