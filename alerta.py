"""Paso 2: semáforo de alerta según nivel y velocidad de subida,
con tiempo estimado al desborde. Lee los datos de un CSV.

Uso:
    python alerta.py                          # usa datos_rio_x.csv
    python alerta.py --csv otro.csv
    python alerta.py --hasta "2026-11-11 06:00"   # simula "ahora" en esa fecha

El CSV necesita las columnas: fecha_hora, nivel_m (lluvia_mm es opcional).
PROTOTIPO: no sustituye los avisos oficiales de Protección Civil.
"""
import argparse
import numpy as np
import pandas as pd

# ---------------- PARÁMETROS (cámbialos con tus datos reales) ----------------
NIVEL_DESBORDE_M = 7.20     # desborde actual (septiembre 2026, tras el dragado parcial); en 2025 era 6.20
NIVEL_AMARILLO_M = 5.50     # vigilancia
NIVEL_NARANJA_M = 6.35      # preparación
VENTANA_H = 1.0             # horas usadas para medir la velocidad de subida
VEL_MIN_SUBIDA = 0.05       # m/h; por debajo se considera "estable"
VEL_RAPIDA = 0.20           # m/h; subida rápida
HORAS_ROJO = 2.0            # rojo si el desborde se estima en <= 2 h
HORAS_NARANJA = 6.0         # naranja si el desborde se estima en <= 6 h
# -----------------------------------------------------------------------------


def cargar(ruta):
    df = pd.read_csv(ruta, parse_dates=["fecha_hora"])
    return df.sort_values("fecha_hora").reset_index(drop=True)


def velocidad_subida(df, i):
    """Pendiente (m/h) de una recta ajustada a las últimas VENTANA_H horas."""
    t_fin = df.fecha_hora[i]
    v = df[(df.fecha_hora <= t_fin) &
           (df.fecha_hora >= t_fin - pd.Timedelta(hours=VENTANA_H))]
    if len(v) < 2:
        return 0.0
    x = (v.fecha_hora - v.fecha_hora.iloc[0]).dt.total_seconds() / 3600
    return float(np.polyfit(x, v.nivel_m, 1)[0])


def evaluar(df, i):
    """Evalúa la fila i (el 'ahora') usando solo datos hasta esa fila."""
    nivel = float(df.nivel_m[i])
    vel = velocidad_subida(df, i)
    horas = None
    if nivel < NIVEL_DESBORDE_M and vel > VEL_MIN_SUBIDA:
        horas = (NIVEL_DESBORDE_M - nivel) / vel   # extrapolación lineal

    if nivel >= NIVEL_DESBORDE_M or (horas is not None and horas <= HORAS_ROJO):
        color = "ROJO"
    elif nivel >= NIVEL_NARANJA_M or (horas is not None and horas <= HORAS_NARANJA):
        color = "NARANJA"
    elif nivel >= NIVEL_AMARILLO_M or vel >= VEL_RAPIDA:
        color = "AMARILLO"
    else:
        color = "VERDE"
    return {"fecha_hora": df.fecha_hora[i], "nivel_m": nivel,
            "velocidad_m_h": vel, "horas_al_desborde": horas, "color": color}


def evaluar_serie(df):
    return pd.DataFrame([evaluar(df, i) for i in range(len(df))])


def texto(r):
    t = (f"[{r['color']}] {r['fecha_hora']:%Y-%m-%d %H:%M} | "
         f"nivel {r['nivel_m']:.2f} m | vel {r['velocidad_m_h']:+.2f} m/h")
    if r["color"] == "ROJO" and r["nivel_m"] >= NIVEL_DESBORDE_M:
        return t + " | DESBORDADO"
    if pd.notna(r["horas_al_desborde"]):
        t += f" | desborde estimado en {r['horas_al_desborde']:.1f} h"
    return t


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="datos_rio_x.csv")
    ap.add_argument("--hasta", help="fecha/hora a tratar como 'ahora'")
    a = ap.parse_args()

    df = cargar(a.csv)
    if a.hasta:
        df = df[df.fecha_hora <= pd.Timestamp(a.hasta)].reset_index(drop=True)

    serie = evaluar_serie(df)
    cambios = serie[serie.color != serie.color.shift()]
    print("--- Cambios de semáforo ---")
    for _, r in cambios.iterrows():
        print(texto(r))
    print("\n--- Estado actual ---")
    print(texto(serie.iloc[-1]))
    print("Prototipo: no sustituye los avisos oficiales de Protección Civil.")
