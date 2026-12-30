"""Paso 3 (v2): prototipo en Streamlit: gráfica, semáforo y notificación de prueba.

Ejecutar:  streamlit run app.py
PROTOTIPO: no sustituye los avisos oficiales de Protección Civil.

Firebase (opcional): define la variable de entorno FIREBASE_CREDENCIALES con la
ruta del JSON de tu cuenta de servicio. Sin ella, la notificación se simula.
"""
import glob
import os
from datetime import timedelta

import altair as alt
import pandas as pd
import streamlit as st

import alerta  # umbrales y funciones del semáforo

TOPIC = "alerta_rio"
COLORES = {"VERDE": "#2e9e4f", "AMARILLO": "#e6b800",
           "NARANJA": "#ef7d00", "ROJO": "#d62828"}
SIGNIFICADO = {
    "VERDE": "Sin riesgo inmediato. El nivel es normal y no sube rápido.",
    "AMARILLO": "Vigilancia. El río está alto o sube rápido; mantente atento.",
    "NARANJA": "Preparación. El río podría desbordarse en pocas horas.",
    "ROJO": "Peligro. El río se desborda o lo hará muy pronto.",
}

st.set_page_config(page_title="Alerta de río (prototipo)", page_icon="🌊")
st.title("🌊 Alerta temprana de río (prototipo)")
st.caption("Prototipo académico. No sustituye los avisos oficiales de Protección Civil.")

# ---------------- Datos ----------------
archivos = sorted(glob.glob("*.csv"))
if not archivos:
    st.error("No encuentro archivos CSV. Ejecuta primero: python generar_datos.py")
    st.stop()
pref = "datos_rio_x.csv"
archivo = st.sidebar.selectbox("Archivo de datos (CSV)", archivos,
                               index=archivos.index(pref) if pref in archivos else 0)
df = alerta.cargar(archivo)
if "nivel_m" not in df or "fecha_hora" not in df or len(df) < 3:
    st.error("El CSV necesita las columnas fecha_hora y nivel_m, y al menos 3 filas.")
    st.stop()

paso_min = max(1, int(round(df.fecha_hora.diff().median().total_seconds() / 60)))
PASO = timedelta(minutes=paso_min)
t_min, t_max = df.fecha_hora.min().to_pydatetime(), df.fecha_hora.max().to_pydatetime()


def ajustar(ts):
    """Pega el instante a la rejilla de lecturas y lo mantiene dentro del rango."""
    ts = min(max(ts, t_min), t_max)
    k = round((ts - t_min) / PASO)
    return t_min + k * PASO


def detectar_eventos():
    """Crecidas: tramos donde el nivel supera el umbral amarillo (o, si no hay, el pico de la serie)."""
    sobre = df.nivel_m >= alerta.NIVEL_AMARILLO_M
    ev = []
    if sobre.any():
        grupo = (sobre != sobre.shift()).cumsum()
        for _, sub in df[sobre].groupby(grupo[sobre]):
            i = sub.nivel_m.idxmax()
            ev.append((df.fecha_hora[i].to_pydatetime(), float(df.nivel_m[i])))
    else:
        i = df.nivel_m.idxmax()
        ev.append((df.fecha_hora[i].to_pydatetime(), float(df.nivel_m[i])))
    return ev


eventos = detectar_eventos()


def etiqueta(k):
    pico_t, pico_n = eventos[k]
    extra = " (desborda)" if pico_n >= alerta.NIVEL_DESBORDE_M else ""
    return f"{pico_t:%d/%m %H:%M} · pico {pico_n:.2f} m{extra}"


def momento_sugerido(k):
    return ajustar(eventos[k][0] - timedelta(hours=4))


def al_cambiar_evento():
    st.session_state["ahora"] = momento_sugerido(st.session_state["evento"])


def mover(minutos):
    st.session_state["ahora"] = ajustar(st.session_state["ahora"] + timedelta(minutes=minutos))


# Al cambiar de archivo se reinicia el momento mostrado
if st.session_state.get("_archivo") != archivo:
    st.session_state["_archivo"] = archivo
    k0 = max(range(len(eventos)), key=lambda k: eventos[k][1])
    st.session_state["evento"] = k0
    st.session_state["ahora"] = momento_sugerido(k0)

# ---------------- Controles ----------------
st.sidebar.markdown("### ¿Qué momento quieres ver?")
modo = st.sidebar.radio("Modo", ["Repetir un momento pasado", "Último dato disponible"],
                        help="'Repetir' sirve para ver cómo habría reaccionado el semáforo en una crecida anterior.")
if modo == "Repetir un momento pasado":
    st.sidebar.selectbox("Saltar a una crecida", range(len(eventos)), format_func=etiqueta,
                         key="evento", on_change=al_cambiar_evento,
                         help="Lleva el 'ahora' a unas 4 horas antes del pico de esa crecida.")
    st.sidebar.slider("Momento evaluado ('ahora')", min_value=t_min, max_value=t_max,
                      step=PASO, format="DD/MM/YYYY HH:mm", key="ahora")
    c1, c2, c3 = st.sidebar.columns(3)
    c1.button("◀ 1 h", on_click=mover, args=(-60,), width="stretch")
    c2.button("+15 min", on_click=mover, args=(15,), width="stretch")
    c3.button("1 h ▶", on_click=mover, args=(60,), width="stretch")
    ahora = st.session_state["ahora"]
    mostrar_futuro = st.sidebar.checkbox("Mostrar lo que pasó después", value=True,
                                         help="Línea gris punteada: lo que el semáforo todavía no 'sabe'.")
else:
    ahora = t_max
    mostrar_futuro = False
horas_vista = st.sidebar.slider("Horas a mostrar en la gráfica", 6, 96, 24)

i = int((df.fecha_hora <= pd.Timestamp(ahora)).sum() - 1)
r = alerta.estado_actual(df, i)
ahora_ts = pd.Timestamp(r["fecha_hora"])

# ---------------- Semáforo ----------------
if r["color"] == "ROJO" and r["nivel_m"] >= alerta.NIVEL_DESBORDE_M:
    detalle = "El río está DESBORDADO."
elif pd.notna(r["horas_al_desborde"]) and r["nivel_m"] >= alerta.NIVEL_MIN_VELOCIDAD_M:
    detalle = f"Con la velocidad actual, el desborde llegaría en {r['horas_al_desborde']:.1f} h (estimación lineal)."
else:
    detalle = "Sin desborde estimado con la tendencia actual."
st.markdown(
    f"<div style='background:{COLORES[r['color']]};color:white;padding:18px;border-radius:12px'>"
    f"<h2 style='margin:0'>{r['color']}</h2>{SIGNIFICADO[r['color']]}<br>"
    f"<small>{detalle}</small></div>",
    unsafe_allow_html=True)
st.caption(f"Lectura evaluada: {ahora_ts:%d/%m/%Y %H:%M}"
           + ("" if modo == "Último dato disponible" else " (momento repetido del pasado)"))

margen = alerta.NIVEL_DESBORDE_M - r["nivel_m"]
c1, c2, c3 = st.columns(3)
c1.metric("Nivel", f"{r['nivel_m']:.2f} m")
c2.metric("Velocidad de cambio", f"{r['velocidad_m_h']:+.2f} m/h",
          help="Positivo = sube; negativo = baja. Se mide con la última hora de lecturas.")
c3.metric("Margen al desborde", f"{margen:.2f} m" if margen > 0 else "Desbordado")

# ---------------- Gráfica ----------------
ini = ahora_ts - pd.Timedelta(hours=horas_vista)
fin = ahora_ts + pd.Timedelta(hours=max(2, horas_vista // 2)) if mostrar_futuro else ahora_ts
pasado = df[(df.fecha_hora >= ini) & (df.fecha_hora <= ahora_ts)]
futuro = df[(df.fecha_hora >= ahora_ts) & (df.fecha_hora <= fin)] if mostrar_futuro else df.iloc[0:0]
visible = pd.concat([pasado, futuro])
y_min = min(visible.nivel_m.min(), alerta.NIVEL_AMARILLO_M) - 0.3
y_max = max(visible.nivel_m.max(), alerta.NIVEL_DESBORDE_M) + 0.4
escala_y = alt.Scale(domain=[y_min, y_max])
eje_x = alt.Axis(format="%d/%m %H:%M", labelAngle=-30, title="Fecha y hora")

umbrales = pd.DataFrame({
    "nivel": [alerta.NIVEL_AMARILLO_M, alerta.NIVEL_NARANJA_M, alerta.NIVEL_DESBORDE_M],
    "nombre": [f"Amarillo ({alerta.NIVEL_AMARILLO_M:.2f} m)", f"Naranja ({alerta.NIVEL_NARANJA_M:.2f} m)",
               f"Desborde ({alerta.NIVEL_DESBORDE_M:.2f} m)"],
    "c": [COLORES["AMARILLO"], COLORES["NARANJA"], COLORES["ROJO"]],
    "x": [ini] * 3})
y = alt.Y("nivel_m:Q", title="Nivel (m)", scale=escala_y)
capa_pasado = alt.Chart(pasado).mark_line(color="#1f77b4", strokeWidth=2.5).encode(
    x=alt.X("fecha_hora:T", axis=eje_x), y=y)
capa_futuro = alt.Chart(futuro).mark_line(color="#999999", strokeDash=[4, 4]).encode(x="fecha_hora:T", y=y)
reglas = alt.Chart(umbrales).mark_rule(strokeDash=[6, 4]).encode(
    y=alt.Y("nivel:Q", scale=escala_y), color=alt.Color("c:N", scale=None))
textos = alt.Chart(umbrales).mark_text(align="left", dx=4, dy=-6, fontSize=11).encode(
    x="x:T", y=alt.Y("nivel:Q", scale=escala_y), text="nombre:N", color=alt.Color("c:N", scale=None))
linea_ahora = alt.Chart(pd.DataFrame({"x": [ahora_ts]})).mark_rule(color="#555555", strokeWidth=1.5).encode(x="x:T")
punto_ahora = alt.Chart(pd.DataFrame({"x": [ahora_ts], "y": [r["nivel_m"]]})).mark_point(
    filled=True, size=90, color=COLORES[r["color"]]).encode(x="x:T", y=alt.Y("y:Q", scale=escala_y))
st.altair_chart((capa_futuro + capa_pasado + reglas + textos + linea_ahora + punto_ahora)
                .properties(height=380), width="stretch")

# ---------------- Ayuda ----------------
with st.expander("¿Cómo se lee esta pantalla?"):
    st.markdown(f"""
**Semáforo.** Combina el nivel del río con qué tan rápido sube.

| Color | Cuándo aparece |
|---|---|
| 🟢 Verde | Nivel normal y sin subida rápida |
| 🟡 Amarillo | Nivel ≥ {alerta.NIVEL_AMARILLO_M:.2f} m, o sube ≥ {alerta.VEL_RAPIDA:.2f} m/h |
| 🟠 Naranja | Nivel ≥ {alerta.NIVEL_NARANJA_M:.2f} m, o (con nivel ≥ {alerta.NIVEL_MIN_VELOCIDAD_M:.1f} m) el desborde se estima en ≤ {alerta.HORAS_NARANJA:.0f} h |
| 🔴 Rojo | Nivel ≥ {alerta.NIVEL_DESBORDE_M:.2f} m, o (con nivel ≥ {alerta.NIVEL_MIN_VELOCIDAD_M:.1f} m) el desborde se estima en ≤ {alerta.HORAS_ROJO:.0f} h |

**Para que no parpadee**, un color solo baja si la condición más baja se sostiene {alerta.MIN_RETARDO_BAJAR_MIN} min,
y el rojo no baja mientras el nivel siga en {alerta.NIVEL_SALIDA_ROJO_M:.2f} m o más.

**Gráfica.** Línea azul: lo que el sistema ya sabe. Línea gris punteada (si la activas): lo que ocurrió después,
solo en el modo de repetición. La línea vertical gris es el 'ahora'.

**Importante.** Los umbrales son provisionales y los datos de este prototipo son simulados.
Esta herramienta no sustituye los avisos oficiales de Protección Civil.
""")

# ---------------- Notificación de prueba (Firebase Cloud Messaging) ----------------
st.subheader("Notificación de prueba")
mensaje = f"Prueba: semáforo {r['color']}, nivel {r['nivel_m']:.2f} m. {detalle}"
st.write(mensaje)
if st.button("Enviar notificación de prueba"):
    ruta = os.environ.get("FIREBASE_CREDENCIALES")
    if not ruta or not os.path.exists(ruta):
        st.info("Modo simulación: no hay credenciales de Firebase. No se envió nada real.")
    else:
        try:
            import firebase_admin
            from firebase_admin import credentials, messaging
            if not firebase_admin._apps:
                firebase_admin.initialize_app(credentials.Certificate(ruta))
            id_msg = messaging.send(messaging.Message(
                notification=messaging.Notification(title="[PRUEBA] Alerta de río", body=mensaje),
                topic=TOPIC))
            st.success(f"Enviada al tema '{TOPIC}'. ID: {id_msg}")
        except Exception as e:
            st.error(f"Error al enviar con Firebase: {e}")
