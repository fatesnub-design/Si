"""Paso 1: genera un CSV simulado (río X) con hora, nivel y lluvia.

Modelo simple: la lluvia llena un "tanque" que se vacía lentamente
(respuesta exponencial con retraso). El nivel = nivel base + respuesta.
Todos los parámetros están arriba para poder cambiarlos.
"""
import numpy as np
import pandas as pd

# ---------------- PARÁMETROS ----------------
SEMILLA = 42
DIAS = 60
PASO_MIN = 15                 # una lectura cada 15 minutos
NIVEL_BASE_M = 2.0            # nivel del río sin lluvia
RETRASO_H = 4.0               # horas entre lluvia y respuesta del río
TIEMPO_RECESION_H = 10.0      # qué tan rápido baja el río después del pico
GANANCIA_M_POR_MM = 0.045     # metros de subida por mm de lluvia efectiva
SALIDA = "datos_rio_x.csv"
# Tormentas: (día de inicio, duración h, lluvia total mm)
TORMENTAS = [(6, 5, 60), (17, 8, 140), (29, 4, 45), (41, 10, 215), (52, 6, 80)]
# --------------------------------------------

rng = np.random.default_rng(SEMILLA)
n = DIAS * 24 * 60 // PASO_MIN
dt_h = PASO_MIN / 60
t = pd.date_range("2026-10-01 00:00", periods=n, freq=f"{PASO_MIN}min")

# Lluvia (mm por intervalo): llovizna aleatoria + tormentas con forma de campana
lluvia = rng.exponential(0.02, n) * (rng.random(n) < 0.05)
horas = np.arange(n) * dt_h
for dia, dur, total in TORMENTAS:
    centro = dia * 24 + dur / 2
    pulso = np.exp(-0.5 * ((horas - centro) / (dur / 3)) ** 2)
    lluvia += total * pulso / pulso.sum() * rng.uniform(0.9, 1.1, n)

# Respuesta del río: retraso + tanque lineal que se vacía
desp = int(RETRASO_H / dt_h)
lluvia_ret = np.concatenate([np.zeros(desp), lluvia[:-desp]])
k = np.exp(-dt_h / TIEMPO_RECESION_H)
resp = np.zeros(n)
for i in range(1, n):
    resp[i] = resp[i - 1] * k + lluvia_ret[i] * GANANCIA_M_POR_MM
nivel = NIVEL_BASE_M + resp + rng.normal(0, 0.01, n)   # ruido de lectura

df = pd.DataFrame({"fecha_hora": t, "nivel_m": nivel.round(2),
                   "lluvia_mm": lluvia.round(2)})
df.to_csv(SALIDA, index=False)
print(f"Guardado {SALIDA}: {len(df)} filas, nivel máx = {df.nivel_m.max():.2f} m")
