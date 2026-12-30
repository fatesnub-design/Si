"""Paso 3: prototipo en Streamlit: gráfica, semáforo y notificación de prueba.

Ejecutar:  streamlit run app.py
PROTOTIPO: no sustituye los avisos oficiales de Protección Civil.

Firebase (opcional): define la variable de entorno FIREBASE_CREDENCIALES con la
ruta del JSON de tu cuenta de servicio. Sin ella, la notificación se simula.
"""
import os
import altair as alt
import pandas as pd
import streamlit as st

import alerta  # reutiliza umbrales y funciones del paso 2

TOPIC = "alerta_rio"
COLORES = {"VERDE": "#2e9e4f", "AMARILLO": "#e6b800",
           "NARANJA": "#ef7d00", "ROJO": "#d62828"}

st.set_page_config(page_title="Alerta de río (prototipo)", page_icon="🌊")
st.title("🌊 Alerta temprana de río (prototipo)")
st.caption("No sustituye los avisos oficiales de Protección Civil.")

# ---------- Datos ----------
archivo = st.sidebar.text_input("Archivo CSV", "datos_rio_x.csv")
if not os.path.exists(archivo):
    st.error(f"No encuentro '{archivo}'. Ejecuta primero: python generar_datos.py")
    st.stop()
df = alerta.cargar(archivo)

# ---------- "Ahora" (repetición de datos pasados) ----------
st.sidebar.markdown("**Momento a evaluar**")
t_min, t_max = df.fecha_hora.min().to_pydatetime(), df.fecha_hora.max().to_pydatetime()
ahora = st.sidebar.slider("Simular 'ahora'", t_min, t_max,
                          value=pd.Timestamp("2026-11-11 08:45").to_pydatetime()
                          if t_min <= pd.Timestamp("2026-11-11 08:45") <= t_max else t_max,
                          format="YYYY-MM-DD HH:mm")
horas_vista = st.sidebar.slider("Horas a mostrar en la gráfica", 12, 96, 36)

i = int((df.fecha_hora <= pd.Timestamp(ahora)).sum() - 1)
r = alerta.estado_actual(df, i)

# ---------- Semáforo ----------
color = COLORES[r["color"]]
if r["color"] == "ROJO" and r["nivel_m"] >= alerta.NIVEL_DESBORDE_M:
    detalle = "El río está DESBORDADO."
elif pd.notna(r["horas_al_desborde"]):
    detalle = f"Desborde estimado en {r['horas_al_desborde']:.1f} h (extrapolación lineal)."
else:
    detalle = "Sin desborde estimado con la tendencia actual."
st.markdown(
    f"<div style='background:{color};color:white;padding:18px;border-radius:12px'>"
    f"<h2 style='margin:0'>{r['color']}</h2>{detalle}</div>",
    unsafe_allow_html=True)

c1, c2, c3 = st.columns(3)
c1.metric("Nivel", f"{r['nivel_m']:.2f} m")
c2.metric("Velocidad", f"{r['velocidad_m_h']:+.2f} m/h")
c3.metric("Margen al desborde", f"{alerta.NIVEL_DESBORDE_M - r['nivel_m']:.2f} m")

# ---------- Gráfica ----------
ini = pd.Timestamp(ahora) - pd.Timedelta(hours=horas_vista)
v = df[(df.fecha_hora >= ini) & (df.fecha_hora <= pd.Timestamp(ahora))]
umbrales = pd.DataFrame({
    "nivel": [alerta.NIVEL_AMARILLO_M, alerta.NIVEL_NARANJA_M, alerta.NIVEL_DESBORDE_M],
    "nombre": ["Amarillo", "Naranja", "Desborde"],
    "c": [COLORES["AMARILLO"], COLORES["NARANJA"], COLORES["ROJO"]]})
linea = alt.Chart(v).mark_line(color="#1f77b4").encode(
    x=alt.X("fecha_hora:T", title="Hora"),
    y=alt.Y("nivel_m:Q", title="Nivel (m)", scale=alt.Scale(zero=False)))
reglas = alt.Chart(umbrales).mark_rule(strokeDash=[6, 4]).encode(
    y="nivel:Q", color=alt.Color("c:N", scale=None))
st.altair_chart((linea + reglas).properties(height=350), width="stretch")

# ---------- Notificación de prueba (Firebase Cloud Messaging) ----------
st.subheader("Notificación de prueba")
mensaje = f"Prueba: semáforo {r['color']}, nivel {r['nivel_m']:.2f} m. {detalle}"
st.write(mensaje)
if st.button("Enviar notificación de prueba"):
    ruta = os.environ.get("FIREBASE_CREDENCIALES")
    if not ruta or not os.path.exists(ruta):
        st.info("Modo simulación: no hay credenciales de Firebase. "
                "No se envió nada real.")
    else:
        try:
            import firebase_admin
            from firebase_admin import credentials, messaging
            if not firebase_admin._apps:
                firebase_admin.initialize_app(credentials.Certificate(ruta))
            id_msg = messaging.send(messaging.Message(
                notification=messaging.Notification(
                    title="[PRUEBA] Alerta de río", body=mensaje),
                topic=TOPIC))
            st.success(f"Enviada al tema '{TOPIC}'. ID: {id_msg}")
        except Exception as e:
            st.error(f"Error al enviar con Firebase: {e}")
