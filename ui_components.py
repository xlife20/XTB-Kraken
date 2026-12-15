import streamlit as st

THEMES = {
    "⚡ Quantum Cyan & Orange": {"bg": "radial-gradient(circle at 15% 10%, #0D1B38 0%, #060911 55%, #030508 100%)", "c1": "#00F3FF", "c2": "#FF5722", "c3": "#00FF66"},
    "🟠 Kraken Pro Terminal": {"bg": "#0B0E14", "c1": "#FF5722", "c2": "#00C805", "c3": "#38BDF8"},
    "🟢 Matrix Cyber Green": {"bg": "radial-gradient(circle at 20% 10%, #062114 0%, #030A06 60%, #010402 100%)", "c1": "#00FF66", "c2": "#10B981", "c3": "#34D399"},
    "🟣 Cyberpunk Neon": {"bg": "radial-gradient(circle at 15% 10%, #240B36 0%, #0B0514 60%, #05020A 100%)", "c1": "#FF007F", "c2": "#00F3FF", "c3": "#A855F7"},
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
    @import url('https://googleapis.com');
    .stApp {{ background: {th['bg']}; color: #E2E8F0 !important; font-family: 'Inter', sans-serif; }}
    .block-container {{ padding: 0.8rem 1.2rem 3rem 1.2rem !important; max-width: 100% !important; }}
    header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"] {{ display: none !important; }}
    
    /* CARDURI UNIFICATE PENTRU TOATE PAGINILE */
    .hud-box, .ac-card, .kc {{
        background: linear-gradient(135deg, rgba(15, 23, 42, 0.88) 0%, rgba(8, 12, 24, 0.95) 100%) !important;
        border: 1px solid {th['c1']}55 !important;
        {clip_css}
        padding: 12px 16px;
        box-shadow: 0 0 20px {th['c1']}18;
    }}
    .hud-title, .ac-ttl {{ font-family: 'Orbitron', sans-serif; font-size: 0.72rem; color: {th['c1']} !important; letter-spacing: 1.1px; text-transform: uppercase; margin-bottom: 6px; }}
    .hud-val {{ font-family: 'JetBrains Mono', monospace; font-size: 1.5rem; font-weight: 700; color: #FFFFFF; text-shadow: 0 0 12px {th['c1']}70; }}
    .hud-sub, .ac-pas-sub, .ac-sub {{ font-size: 0.76rem; color: #94A3B8; margin-top: 3px; }}
    .ac-pas-val {{ font-family: 'JetBrains Mono', monospace; font-size: 1.35rem; font-weight: 800; color: {th['c3']} !important; }}
    .kc-sym {{ font-family: 'Orbitron', sans-serif; font-size: 14px; font-weight: 800; color: {th['c1']} !important; }}
    .kc-bar-fill {{ background: linear-gradient(90deg, {th['c1']}, {th['c2']}) !important; }}

    /* BUTOANE & NAVIGARE */
    div.stButton > button, div[data-testid="stPopover"] > button {{
        background: linear-gradient(90deg, {th['c1']}20 0%, rgba(15, 23, 42, 0.9) 100%) !important;
        color: #E2E8F0 !important;
        font-family: 'Orbitron', sans-serif !important;
        font-size: 0.74rem !important;
        border: 1px solid {th['c1']}55 !important;
        {btn_clip}
        padding: 0.5rem 0.6rem !important;
    }}
    div.stButton > button:hover, div[data-testid="stPopover"] > button:hover {{ border-color: {th['c2']} !important; color: #FFFFFF !important; }}
    button[kind="primary"], button[kind="primary"] * {{ color: {th['c2']} !important; border-color: {th['c2']} !important; }}
    div.stButton > button[kind="tertiary"] {{ background: transparent !important; border: none !important; clip-path: none !important; padding: 0 !important; }}
    div.stButton > button[kind="tertiary"] p {{ font-family: 'Inter', sans-serif !important; font-size: 12px !important; color: #E2E8F0 !important; }}
    div[data-testid="stPopover"] > button p {{ font-size: 1.1rem !important; margin: 0 !important; }}
    div[data-testid="stPopover"] > button svg {{ display: none !important; }}
    </style>
    """, unsafe_allow_html=True)
    return th

def render_settings_button():
    with st.popover("⚙️", use_container_width=True):
        st.markdown("**🎨 Personalizare Design**")
        new_th = st.selectbox("Temă Culori", list(THEMES.keys()), index=list(THEMES.keys()).index(st.session_state.theme_name))
        new_sh = st.radio("Stil Carduri", ["Colțuri Teșite (Sci-Fi)", "Colțuri Rotunjite (Modern)"], index=0 if "Teșite" in st.session_state.hud_shape else 1)
        if new_th != st.session_state.theme_name or new_sh != st.session_state.hud_shape:
            st.session_state.theme_name = new_th
            st.session_state.hud_shape = new_sh
            st.rerun()
        st.markdown("---")
        if st.button("🔄 Refresh Prețuri Live", use_container_width=True):
            st.cache_data.clear()
            st.rerun()
