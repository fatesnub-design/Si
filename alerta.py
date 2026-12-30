"""Paso 2 (v2): semáforo de alerta según nivel y velocidad de subida,
con tiempo estimado al desborde. Lee los datos de un CSV.

Cambios respecto a la v1 (probados con los escenarios del modelo HEC-RAS):
  1) La velocidad de subida NO crea naranja/rojo mientras el nivel esté por
     debajo de NIVEL_MIN_VELOCIDAD_M (evita falsas alarmas por extrapolar en
     línea recta una subida que luego se frena).
  2) Histéresis: un color solo baja si la condición más baja se mantiene
     MIN_RETARDO_BAJAR_MIN minutos, y el ROJO no baja mientras el nivel
     siga >= NIVEL_SALIDA_ROJO_M.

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
NIVEL_NARANJA_M = 6.35      # preparación (cerca del NAMO publicado, 6.32 m)
VENTANA_H = 1.0             # horas usadas para medir la velocidad de subida
VEL_MIN_SUBIDA = 0.05       # m/h; por debajo se considera "estable"
VEL_RAPIDA = 0.20           # m/h; subida rápida
HORAS_ROJO = 2.0            # rojo si el desborde se estima en <= 2 h
HORAS_NARANJA = 6.0         # naranja si el desborde se estima en <= 6 h
NIVEL_MIN_VELOCIDAD_M = 5.50    # NUEVO: nivel mínimo para que la velocidad cree naranja/rojo
NIVEL_SALIDA_ROJO_M = 6.50      # NUEVO: el rojo no baja mientras nivel >= este valor
MIN_RETARDO_BAJAR_MIN = 60      # NUEVO: minutos que debe sostenerse un color más bajo
# -----------------------------------------------------------------------------

ORDEN = {"VERDE": 0, "AMARILLO": 1, "NARANJA": 2, "ROJO": 3}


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
    """Color 'bruto' de la fila i (sin histéresis), usando solo datos hasta esa fila."""
    nivel = float(df.nivel_m[i])
    vel = velocidad_subida(df, i)
    horas = None
    if nivel < NIVEL_DESBORDE_M and vel > VEL_MIN_SUBIDA:
        horas = (NIVEL_DESBORDE_M - nivel) / vel   # extrapolación lineal
    por_velocidad = nivel >= NIVEL_MIN_VELOCIDAD_M   # solo cuenta si el nivel ya es alto

    if nivel >= NIVEL_DESBORDE_M or (por_velocidad and horas is not None and horas <= HORAS_ROJO):
        color = "ROJO"
    elif nivel >= NIVEL_NARANJA_M or (por_velocidad and horas is not None and horas <= HORAS_NARANJA):
        color = "NARANJA"
    elif nivel >= NIVEL_AMARILLO_M or vel >= VEL_RAPIDA:
        color = "AMARILLO"
    else:
        color = "VERDE"
    return {"fecha_hora": df.fecha_hora[i], "nivel_m": nivel,
            "velocidad_m_h": vel, "horas_al_desborde": horas, "color": color}


def evaluar_serie(df):
    """Evalúa toda la serie aplicando la histéresis (el color solo baja con retardo)."""
    actual = "VERDE"
    t_baja = None
    filas = []
    for i in range(len(df)):
        r = evaluar(df, i)
        bruto = r["color"]
        if ORDEN[bruto] >= ORDEN[actual]:
            actual, t_baja = bruto, None
        elif actual == "ROJO" and r["nivel_m"] >= NIVEL_SALIDA_ROJO_M:
            t_baja = None                      # el rojo se mantiene mientras el agua siga alta
        else:
            if t_baja is None:
                t_baja = r["fecha_hora"]
            if (r["fecha_hora"] - t_baja).total_seconds() / 60 >= MIN_RETARDO_BAJAR_MIN:
                actual, t_baja = bruto, None
        r["color_bruto"] = bruto
        r["color"] = actual
        filas.append(r)
    return pd.DataFrame(filas)


def estado_actual(df, i, horas_atras=72):
    """Estado en la fila i, con histéresis, usando las últimas `horas_atras` horas."""
    t = df.fecha_hora[i]
    sub = df[(df.fecha_hora >= t - pd.Timedelta(hours=horas_atras)) &
             (df.fecha_hora <= t)].reset_index(drop=True)
    return evaluar_serie(sub).iloc[-1].to_dict()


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
