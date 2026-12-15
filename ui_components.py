import streamlit as st

THEMES = {
    "⚡ Quantum Cyan & Orange": {"bg": "radial-gradient(circle at 15% 10%, #0D1B38 0%, #060911 55%, #030508 100%)", "c1": "#00F3FF", "c2": "#FF5722", "c3": "#00FF66"},
    "🟠 Kraken Pro Terminal": {"bg": "#0B0E14", "c1": "#FF5722", "c2": "#00C805", "c3": "#38BDF8"},
    "🟢 Matrix Cyber Green": {"bg": "radial-gradient(circle at 20% 10%, #062114 0%, #030A06 60%, #010402 100%)", "c1": "#00FF66", "c2": "#10B981", "c3": "#34D399"},
    "🟣 Cyberpunk Neon": {"bg": "radial-gradient(circle at 15% 10%, #240B36 0%, #0B0514 60%, #05020A 100%)", "c1": "#FF007F", "c2": "#00F3FF", "c3": "#A855F7"},
}

def apply_global_theme():
    """Aplică tema selectată pe orice pagină din aplicație."""
    if "theme_name" not in st.session_state:
        st.session_state.theme_name = "⚡ Quantum Cyan & Orange"
    if "hud_shape" not in st.session_state:
        st.session_state.hud_shape = "Colțuri Teșite (Sci-Fi)"

    th = THEMES[st.session_state.theme_name]
    is_sci_fi = "Teșite" in st.session_state.hud_shape
    clip_css = "clip-path: polygon(0 0, calc(100% - 14px) 0, 100% 14px, 100% 100%, 14px 100%, 0 calc(100% - 14px));" if is_sci_fi else "border-radius: 12px;"
    btn_clip = "clip-path: polygon(10px 0, 100% 0, 100% calc(100% - 10px), calc(100% - 10px) 100%, 0 100%, 0 10px);" if is_sci_fi else "border-radius: 8px;"

    st.markdown(f"""
    <style>
    @import url('https://googleapis.com');
    .stApp {{ background: {th['bg']}; color: #E2E8F0 !important; font-family: 'Inter', sans-serif; }}
    header[data-testid="stHeader"] {{ background: rgba(6, 9, 17, 0.85); }}
    .hud-box {{ background: linear-gradient(135deg, rgba(15, 23, 42, 0.88) 0%, rgba(8, 12, 24, 0.95) 100%); border: 1px solid {th['c1']}55; {clip_css} padding: 14px 18px; box-shadow: 0 0 20px {th['c1']}18; }}
    .hud-title {{ font-family: 'Orbitron', sans-serif; font-size: 0.72rem; color: #94A3B8; letter-spacing: 1.2px; text-transform: uppercase; margin-bottom: 6px; }}
    .hud-val {{ font-family: 'JetBrains Mono', monospace; font-size: 1.55rem; font-weight: 700; color: #FFFFFF; text-shadow: 0 0 12px {th['c1']}70; }}
    .hud-sub {{ font-size: 0.78rem; color: #64748B; margin-top: 4px; }}
    .seg-bar {{ display: flex; width: 100%; height: 12px; background: #0B1120; border-radius: 4px; overflow: hidden; margin: 10px 0; border: 1px solid {th['c1']}40; }}
    div.stButton > button, div[data-testid="stPopover"] > button {{ background: linear-gradient(90deg, {th['c1']}20 0%, rgba(15, 23, 42, 0.9) 100%) !important; color: #E2E8F0 !important; font-family: 'Orbitron', sans-serif !important; font-size: 0.74rem !important; border: 1px solid {th['c1']}55 !important; {btn_clip} padding: 0.55rem 0.8rem !important; }}
    div.stButton > button:hover, div[data-testid="stPopover"] > button:hover {{ border-color: {th['c2']} !important; color: #FFFFFF !important; }}
    div[data-testid="stPopover"] svg {{ display: none !important; }}
    </style>
    """, unsafe_allow_html=True)
    return th

def render_kpi_card(title, value, subtitle="", accent="c1"):
    """Desenează un card KPI futurist în orice pagină."""
    th = THEMES[st.session_state.get("theme_name", "⚡ Quantum Cyan & Orange")]
    color = th.get(accent, "#00F3FF")
    st.markdown(f"""
    <div class="hud-box" style="border-left: 3px solid {color};">
        <div class="hud-title">{title}</div>
        <div class="hud-val" style="color:{color}">{value}</div>
        <div class="hud-sub">{subtitle}</div>
    </div>
    """, unsafe_allow_html=True)

def render_settings_button():
    """Afișează iconița ⚙️ de setări oriunde o apelezi."""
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
