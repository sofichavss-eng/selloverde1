# ===============================================================
# Sello Verde · Domino's Pizza — Estado (V2 PRO)
# - UI mejorada (A+B): ecológico premium + toques Domino's
# - Sidebar, KPIs, gráficos, edición, galería de evidencias
# - Score avanzado, alertas, export CSV, emitir sellos
# ===============================================================

import streamlit as st
import pandas as pd
import json, os, uuid
from datetime import datetime
import matplotlib.pyplot as plt
import io

# Optional: PDF certificate (reportlab). We'll handle missing dependency gracefully.
try:
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    REPORTLAB_AVAILABLE = True
except Exception:
    REPORTLAB_AVAILABLE = False

st.set_page_config(page_title="Sello Verde · Domino's (PRO)", page_icon="🌿", layout="wide")

DATA_FILE = "sello_data.json"
CERT_FILE = "sello_certificados.json"
EVID_DIR = "sello_evidencias"

# ----------------------------
# CSS / Estilos (A+B mix)
# ----------------------------
st.markdown("""
<style>
/* Page */
body { background: #f7f9fb; }

/* Sidebar */
[data-testid="stSidebar"] {
    background: linear-gradient(180deg,#ffffff,#f1fff1);
    border-right: 1px solid rgba(0,0,0,0.04);
}

/* Cards */
.card {
    background: linear-gradient(180deg,#ffffff,#fcfffb);
    border-radius: 14px;
    padding: 16px;
    margin-bottom: 12px;
    border-left: 6px solid #2d6a4f;
    box-shadow: 0 6px 20px rgba(25, 50, 40, 0.06);
}

/* Headings */
h1, h2, h3 { color: #2d6a4f !important; font-weight:900 !important; }

/* Buttons */
div.stButton > button:first-child {
    background-color: #2d6a4f !important;
    color: white !important;
    border-radius: 10px !important;
    padding: 8px 14px !important;
    font-weight:700;
}
.domino-btn {
    background-color: #e63946 !important;
    color: white !important;
    border-radius: 8px !important;
    padding: 8px 12px !important;
    font-weight:700;
}

/* Small text */
.small { font-size:12px; color:#666; }

/* KPI boxes */
.kpi {
    background:#fff;
    padding:12px;
    border-radius:10px;
    box-shadow:0 4px 12px rgba(0,0,0,0.04);
    text-align:center;
}
</style>
""", unsafe_allow_html=True)

# ----------------------------
# Helpers: Files and persistence
# ----------------------------
def ensure_files():
    if not os.path.exists(EVID_DIR):
        os.makedirs(EVID_DIR)
    if not os.path.exists(DATA_FILE):
        init = {
            "sedes": {
                "Domino_Miraflores": {
                    "nombre": "Domino's - Miraflores",
                    "municipio": "Miraflores",
                    "registros": []
                },
                "Domino_SanIsidro": {
                    "nombre": "Domino's - San Isidro",
                    "municipio": "San Isidro",
                    "registros": []
                },
                "Domino_LimaCentro": {
                    "nombre": "Domino's - Lima Centro",
                    "municipio": "Lima",
                    "registros": []
                }
            }
        }
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(init, f, indent=2, ensure_ascii=False)
    if not os.path.exists(CERT_FILE):
        with open(CERT_FILE, "w", encoding="utf-8") as f:
            json.dump([], f, indent=2, ensure_ascii=False)

def load_data():
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_data(obj):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)

def load_certs():
    with open(CERT_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_certs(obj):
    with open(CERT_FILE, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)

# ----------------------------
# Scoring logic (mejorada, configurable)
# ----------------------------
DEFAULT_WEIGHTS = {
    "waste": 0.30,
    "energy": 0.30,
    "practices": 0.40
}
MAP_LVL = {"low":1.0, "medium":0.6, "high":0.2}

def compute_score(rec, weights=None):
    if weights is None:
        weights = DEFAULT_WEIGHTS
    w = MAP_LVL.get(rec.get("waste_level","medium"),0.6)
    e = MAP_LVL.get(rec.get("energy_level","medium"),0.6)
    practices = rec.get("practices",{})
    p_pct = sum(1 for v in practices.values() if v) / len(practices) if practices else 0.0
    score = (weights["waste"]*w + weights["energy"]*e + weights["practices"]*p_pct) * 100
    return round(score,1)

def level_from_score(s):
    if s >= 76: return "Oro"
    if s >= 41: return "Plata"
    return "Bronce"

# ----------------------------
# Visualization helpers
# ----------------------------
def plot_trend(sede):
    # produce a matplotlib figure showing score trend
    months = [r["month"] for r in sede["registros"]]
    scores = [compute_score(r) for r in sede["registros"]]
    if not months:
        return None
    fig, ax = plt.subplots(figsize=(6,2.2))
    ax.plot(months, scores, marker='o', linewidth=2, color="#2d6a4f")
    ax.set_ylim(0,100)
    ax.set_ylabel("Score")
    ax.set_xlabel("Mes")
    ax.grid(alpha=0.2)
    plt.xticks(rotation=30)
    plt.tight_layout()
    return fig

def df_from_sede(sede):
    rows=[]
    for r in reversed(sede["registros"][-12:]):
        rows.append({
            "Mes": r["month"],
            "Score": compute_score(r),
            "Residuos": r["waste_level"],
            "Energía": r["energy_level"],
            "Prácticas_OK": f"{sum(1 for v in r['practices'].values() if v)}/{len(r['practices'])}",
            "Evidencia": "Sí" if r.get("evidence") else "No",
            "ID": r["id"]
        })
    return pd.DataFrame(rows)

# ----------------------------
# PDF certificate helper (opcional)
# ----------------------------
def create_certificate_pdf(record, sede_name, nivel, out_path):
    if not REPORTLAB_AVAILABLE:
        return False, "Reportlab no está instalado"
    c = canvas.Canvas(out_path, pagesize=letter)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(72, 700, "Sello Verde · Certificado de Operación Responsable")
    c.setFont("Helvetica", 12)
    c.drawString(72, 660, f"Sede: {sede_name}")
    c.drawString(72, 640, f"Nivel: {nivel}")
    c.drawString(72, 620, f"Score: {compute_score(record)}")
    c.drawString(72, 600, f"Fecha emisión: {datetime.now().strftime('%d/%m/%Y %H:%M')}")
    c.drawString(72, 560, "Emitido por: Inspector (Demo)")
    c.save()
    return True, out_path

# ----------------------------
# App start
# ----------------------------
ensure_files()
data = load_data()
certs = load_certs()

# Header (wide)
col1, col2 = st.columns([1,4])
with col1:
    if os.path.exists("logo.png"):
        st.image("logo.png", width=80)
with col2:
    st.markdown("<h1>🌿 Sello Verde · Domino's Pizza (PRO)</h1>", unsafe_allow_html=True)
    st.markdown("<div class='small'>Plataforma Estado ↔ Empresa · Operación Responsable</div>", unsafe_allow_html=True)
st.markdown("---")

# Sidebar (navigation + quick KPIs)
st.sidebar.header("Menú")
role = st.sidebar.radio("Entrar como", ["Empresa (Domino's)","Estado (Inspector)"])
st.sidebar.markdown("—")
# Quick global KPIs
all_sedes = data["sedes"]
# compute global stats
scores_list=[]
for s in all_sedes.values():
    for r in s["registros"]:
        scores_list.append(compute_score(r))
avg_score = round(sum(scores_list)/len(scores_list),1) if scores_list else "-"
total_sedes = len(all_sedes)
total_records = sum(len(s["registros"]) for s in all_sedes.values())
st.sidebar.markdown(f"<div class='kpi'><strong>🏷️ Sedes:</strong><br>{total_sedes}</div>", unsafe_allow_html=True)
st.sidebar.markdown(f"<div class='kpi' style='margin-top:8px'><strong>📄 Registros:</strong><br>{total_records}</div>", unsafe_allow_html=True)
st.sidebar.markdown(f"<div class='kpi' style='margin-top:8px'><strong>📊 Score promedio:</strong><br>{avg_score}</div>", unsafe_allow_html=True)
st.sidebar.markdown("---")
if role == "Estado (Inspector)":
    pwd = st.sidebar.text_input("Contraseña inspector:", type="password")
    if pwd != "inspect2025":
        st.sidebar.error("Contraseña incorrecta")
        st.stop()

# ----------------------------
# Empresa view
# ----------------------------
def empresa_view():
    st.subheader("🏢 Panel Empresa — Registrar y monitorear")
    sedes_keys = list(data["sedes"].keys())
    sel_key = st.selectbox("Seleccionar sede:", sedes_keys, format_func=lambda k: data["sedes"][k]["nombre"])
    sede = data["sedes"][sel_key]

    # Registro rápido (card)
    st.markdown("<div class='card'>", unsafe_allow_html=True)
    st.markdown("### 📅 Registrar datos del mes")
    col1, col2 = st.columns([2,1])
    with col1:
        month = st.date_input("Mes (día cualquiera dentro del mes a reportar):", value=pd.to_datetime("today")).strftime("%Y-%m")
        waste_level = st.selectbox("Nivel de residuos (auto-evaluación):", ["low","medium","high"],
                                   index=1, format_func=lambda x: {"low":"Bajo","medium":"Medio","high":"Alto"}[x])
        energy_level = st.selectbox("Consumo energético relativo:", ["low","medium","high"],
                                    index=1, format_func=lambda x: {"low":"Bajo","medium":"Medio","high":"Alto"}[x])
    with col2:
        st.markdown("**Buenas prácticas (activar las que se aplican)**")
        p1 = st.checkbox("Cajas biodegradables", value=True)
        p2 = st.checkbox("Separación de residuos", value=True)
        p3 = st.checkbox("Iluminación LED", value=True)
        p4 = st.checkbox("Donación alimentos (si aplica)", value=False)
    st.markdown("</div>", unsafe_allow_html=True)

    # Evidencia
    st.markdown("<div class='card'>", unsafe_allow_html=True)
    st.markdown("### 📸 Evidencias (opcional)")
    up = st.file_uploader("Subir imagen (foto contenedores, factura gestor aceite, comprobante):", type=["png","jpg","jpeg"])
    evidence_path = None
    if up:
        fn = f"{sel_key}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{up.name}"
        path = os.path.join(EVID_DIR, fn)
        with open(path, "wb") as f:
            f.write(up.getbuffer())
        evidence_path = path
        st.success("Evidencia guardada ✅")
    st.markdown("</div>", unsafe_allow_html=True)

    # Save record button
    if st.button("Guardar registro mensual"):
        record = {
            "id": str(uuid.uuid4())[:8],
            "month": month,
            "waste_level": waste_level,
            "energy_level": energy_level,
            "practices": {"cajas_biodegradables":p1,"separacion_residuos":p2,"iluminacion_led":p3,"donacion_alimentos":p4},
            "evidence": evidence_path,
            "created_at": datetime.now().isoformat()
        }
        sede["registros"].append(record)
        save_data(data)
        st.success("Registro guardado. Puntaje calculado automáticamente.")
        st.experimental_rerun()

    st.markdown("---")

    # History & edit
    st.subheader("🧾 Historial (últimos 12 registros)")
    df = df_from_sede(sede)
    if not df.empty:
        st.dataframe(df, use_container_width=True)
        # Allow selection to edit/delete
        sel_id = st.selectbox("Selecciona ID para ver/editar:", options=list(df["ID"]))
        selected_record = None
        for r in sede["registros"]:
            if r["id"] == sel_id:
                selected_record = r
                break
        if selected_record:
            st.markdown("<div class='card'>", unsafe_allow_html=True)
            st.markdown("### ✏️ Ver / Editar registro")
            st.write(f"Mes: **{selected_record['month']}**")
            new_waste = st.selectbox("Nivel residuos:", ["low","medium","high"], index=["low","medium","high"].index(selected_record["waste_level"]),
                                     format_func=lambda x: {"low":"Bajo","medium":"Medio","high":"Alto"}[x])
            new_energy = st.selectbox("Consumo energía:", ["low","medium","high"],
                                     index=["low","medium","high"].index(selected_record["energy_level"]),
                                     format_func=lambda x: {"low":"Bajo","medium":"Medio","high":"Alto"}[x])
            new_p1 = st.checkbox("Cajas biodegradables", value=selected_record["practices"].get("cajas_biodegradables",False))
            new_p2 = st.checkbox("Separación residuos", value=selected_record["practices"].get("separacion_residuos",False))
            new_p3 = st.checkbox("Iluminación LED", value=selected_record["practices"].get("iluminacion_led",False))
            new_p4 = st.checkbox("Donación alimentos", value=selected_record["practices"].get("donacion_alimentos",False))
            if st.button("Guardar cambios (registro)"):
                selected_record["waste_level"] = new_waste
                selected_record["energy_level"] = new_energy
                selected_record["practices"] = {"cajas_biodegradables":new_p1,"separacion_residuos":new_p2,"iluminacion_led":new_p3,"donacion_alimentos":new_p4}
                save_data(data)
                st.success("Registro actualizado.")
                st.experimental_rerun()
            if st.button("Eliminar registro"):
                sede["registros"] = [r for r in sede["registros"] if r["id"] != selected_record["id"]]
                save_data(data)
                st.success("Registro eliminado.")
                st.experimental_rerun()
            st.markdown("</div>", unsafe_allow_html=True)
    else:
        st.info("No hay registros para esta sede.")

    # Trend chart
    fig = plot_trend(sede)
    if fig:
        st.markdown("<div class='card'>", unsafe_allow_html=True)
        st.subheader("📈 Tendencia de Score (últimos registros)")
        st.pyplot(fig)
        st.markdown("</div>", unsafe_allow_html=True)

    # Quick export of history
    if not df.empty:
        csv = df.to_csv(index=False).encode("utf-8")
        st.download_button("📥 Descargar historial CSV", csv, file_name=f"historial_{sel_key}.csv", mime="text/csv")

    # Alerts (simple rules)
    st.markdown("---")
    st.subheader("⚠️ Alertas automáticas")
    last = sede["registros"][-1] if sede["registros"] else None
    if last:
        score = compute_score(last)
        if score < 50:
            st.error(f"Puntaje bajo ({score}). Recomendado: revisar prácticas y consumo.")
        elif last["waste_level"] == "high":
            st.warning("Nivel de residuos ALTO. Revisar gestión de residuos.")
        else:
            st.success("Indicadores normales. ✅")
    else:
        st.info("Sin registros — registra un mes para activar alertas.")

# ----------------------------
# Estado view (Inspector)
# ----------------------------
def estado_view():
    st.subheader("🏛️ Panel Estado — Supervisión y emisión")
    # Overview table
    rows=[]
    for key,s in data["sedes"].items():
        last = s["registros"][-1] if s["registros"] else None
        score = compute_score(last) if last else None
        level = level_from_score(score) if last else "Sin datos"
        rows.append({
            "id": key,
            "Sede": s["nombre"],
            "Municipio": s["municipio"],
            "Último mes": last["month"] if last else "-",
            "Score": score if score is not None else "-",
            "Nivel": level
        })
    df = pd.DataFrame(rows).sort_values(by="Score", ascending=False, na_position="last")
    st.dataframe(df, use_container_width=True)

    st.markdown("---")
    st.markdown("### 🔎 Revisar sede y emitir Sello")
    sel = st.selectbox("Selecciona sede:", list(data["sedes"].keys()), format_func=lambda k: data["sedes"][k]["nombre"])
    sede = data["sedes"][sel]
    if sede["registros"]:
        last = sede["registros"][-1]
        score = compute_score(last)
        nivel = level_from_score(score)
        # Fancy card with progress
        color = {"Oro":"#ffd700","Plata":"#adb5bd","Bronce":"#c08457"}[nivel]
        st.markdown(f"""
            <div class='card'>
            <h3>🏅 {sede['nombre']}</h3>
            <p><strong>Mes:</strong> {last['month']} &nbsp;&nbsp; <strong>Score:</strong> {score} / 100 &nbsp;&nbsp; <strong>Nivel:</strong> <span style='color:{color}'>{nivel}</span></p>
            <div style='background:#e6e6e6; border-radius:10px; height:16px;'>
                <div style='width:{score}%; background:{color}; height:16px; border-radius:10px;'></div>
            </div>
            </div>
        """, unsafe_allow_html=True)
        # Show evidence if any
        if last.get("evidence") and os.path.exists(last["evidence"]):
            st.markdown("**Evidencia proporcionada por la empresa:**")
            st.image(last["evidence"], width=350)
        # Button to emit
        if st.button("Emitir Sello Verde (registrar certificado)"):
            reg = {
                "id": str(uuid.uuid4())[:8],
                "sede_id": sel,
                "sede_nombre": sede["nombre"],
                "score": score,
                "nivel": nivel,
                "fecha": datetime.now().strftime("%d/%m/%Y %H:%M"),
                "emitido_por": "Inspector (PRO)"
            }
            certs.append(reg)
            save_certs(certs)
            st.success("Sello emitido y registrado.")
            # Optional PDF creation
            if REPORTLAB_AVAILABLE:
                pdf_path = f"cert_{reg['id']}.pdf"
                ok, res = create_certificate_pdf(last, sede["nombre"], nivel, pdf_path)
                if ok:
                    with open(pdf_path, "rb") as f:
                        st.download_button("📥 Descargar PDF del Sello", f, file_name=pdf_path)
                else:
                    st.info("No se pudo generar PDF: " + str(res))
            else:
                st.info("Para generar PDF instala 'reportlab' (opcional).")
    else:
        st.info("La sede no tiene registros para revisar.")

    st.markdown("---")
    st.subheader("📜 Historial de sellos emitidos")
    if certs:
        st.dataframe(pd.DataFrame(certs))
        csv = pd.DataFrame(certs).to_csv(index=False).encode("utf-8")
        st.download_button("📥 Descargar historial sellos", csv, "sellos.csv", "text/csv")
    else:
        st.info("Aún no hay sellos emitidos.")

# ----------------------------
# Main routing
# ----------------------------
if role == "Empresa (Domino's)":
    empresa_view()
else:
    estado_view()

st.markdown("---")
st.caption("🌿 Sello Verde · Domino's Pizza · Proyecto académico 2025 — Versión PRO")