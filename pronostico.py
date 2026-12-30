"""Paso 5 (parte 1): pronóstico del nivel por extrapolación.

Dado el historial de lecturas hasta el instante i, estima el nivel dentro de h horas.
Métodos:
  persistencia : el nivel no cambia
  lineal       : recta ajustada a la última ventana (es lo que usa el semáforo)
  amortiguada  : recta cuya pendiente se "apaga" con escala de tiempo tau (la subida se frena)
  cuadratica   : parábola ajustada a la última ventana
Uso:  python pronostico.py            (evalúa con los CSV de la carpeta)
PROTOTIPO: no sustituye los avisos oficiales.
"""
import glob
import numpy as np
import pandas as pd
import alerta

METODOS = ["persistencia", "lineal", "amortiguada", "cuadratica"]


def _serie(df):
    t = (df.fecha_hora - df.fecha_hora.iloc[0]).dt.total_seconds().values / 3600
    return t, df.nivel_m.values.astype(float)


def pronosticar(t, y, i, h, metodo, ventana=1.0, tau=2.0):
    """Nivel esperado en t[i]+h usando solo datos hasta i."""
    if metodo == "persistencia":
        return y[i]
    m = (t >= t[i] - ventana - 1e-9) & (t <= t[i] + 1e-9)
    x = t[m] - t[i]
    grado = 2 if metodo == "cuadratica" else 1
    if m.sum() < grado + 1:
        return y[i]
    c = np.polyfit(x, y[m], grado)
    if metodo == "lineal":
        return y[i] + c[0] * h
    if metodo == "amortiguada":
        return y[i] + c[0] * tau * (1 - np.exp(-h / tau))
    if metodo == "cuadratica":
        return np.polyval(c, h)
    raise ValueError(metodo)


def predicciones(df, h, metodo, **kw):
    t, y = _serie(df)
    paso = np.median(np.diff(t))
    k = int(round(h / paso))
    n = len(y)
    pred = np.full(n, np.nan)
    for i in range(n - k):
        pred[i] = pronosticar(t, y, i, h, metodo, **kw)
    real = np.full(n, np.nan)
    real[:n - k] = y[k:]
    return pred, real


def mae(df, h, metodo, solo_altos=False, **kw):
    pred, real = predicciones(df, h, metodo, **kw)
    t, y = _serie(df)
    ok = np.isfinite(pred) & np.isfinite(real) & (t >= 1.0)
    if solo_altos:
        ok &= y >= alerta.NIVEL_AMARILLO_M
    return np.abs(pred[ok] - real[ok]), ok.sum()


def alertas_por_pronostico(df, metodo, h=2.0, umbral=None, **kw):
    """Devuelve (anticipaciones_min por cruce, minutos de falsa alarma)."""
    umbral = umbral or alerta.NIVEL_DESBORDE_M
    pred, _ = predicciones(df, h, metodo, **kw)
    t, y = _serie(df)
    paso_min = np.median(np.diff(t)) * 60
    sobre = y >= umbral
    inicios = [i for i in range(len(y)) if sobre[i] and (i == 0 or not sobre[i - 1])]
    ant = []
    for s in inicios:
        ventana = [j for j in range(s) if t[j] >= t[s] - 12 and pred[j] >= umbral and y[j] < umbral]
        ant.append((t[s] - t[ventana[0]]) * 60 if ventana else None)
    k = int(round((h + 1) / (paso_min / 60)))
    falsa = 0
    for i in range(len(y)):
        if np.isfinite(pred[i]) and pred[i] >= umbral and y[i] < umbral:
            if not sobre[i:i + k + 1].any():
                falsa += 1
    return ant, falsa * paso_min


if __name__ == "__main__":
    modelos = {f: alerta.cargar(f) for f in sorted(glob.glob("modelo_Q*_escalado.csv"))}
    sint = alerta.cargar("datos_rio_x.csv")
    print("== Error absoluto medio del pronóstico (m), por horizonte ==")
    print("%-14s %-9s | %s" % ("método", "horizonte", "modelo HEC-RAS (4 esc.) | todos / niveles >= 5.5 m || datos simulados 60 d"))
    for h in (1, 2, 3):
        for m in METODOS:
            a = np.concatenate([mae(d, h, m)[0] for d in modelos.values()])
            b = np.concatenate([mae(d, h, m, solo_altos=True)[0] for d in modelos.values()])
            c = mae(sint, h, m)[0]
            print("%-14s %d h       | %.3f / %.3f || %.3f" % (m, h, a.mean(), b.mean(), c.mean()))
        print()
