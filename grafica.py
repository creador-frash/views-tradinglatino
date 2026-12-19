"""Dibuja el pico de espectadores por día a partir de picos.csv.

Uso: python3 grafica.py [picos.csv] [salida.png]
"""
import csv
import sys
from collections import defaultdict
from datetime import date

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt

entrada = sys.argv[1] if len(sys.argv) > 1 else "picos.csv"
salida = sys.argv[2] if len(sys.argv) > 2 else "grafica.png"

# Si un día tuvo dos directos, se toma el pico más alto.
por_dia = defaultdict(int)
with open(entrada, newline="", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        d = date.fromisoformat(r["fecha"])
        por_dia[d] = max(por_dia[d], int(r["pico"]))

if not por_dia:
    print("Aún no hay datos; no se genera gráfica.")
    sys.exit(0)

dias = sorted(por_dia)
picos = [por_dia[d] for d in dias]

FONDO, TEXTO, GRIS, ACENTO = "#0f1115", "#e6e8ec", "#2a2f3a", "#4cc2ff"
fig, ax = plt.subplots(figsize=(11, 5.5), facecolor=FONDO)
ax.set_facecolor(FONDO)
ax.plot(dias, picos, color=ACENTO, marker="o", linewidth=2, markersize=6)
ax.fill_between(dias, picos, color=ACENTO, alpha=0.12)

for d, p in zip(dias, picos):
    ax.annotate(f"{p:,}".replace(",", "."), (d, p), textcoords="offset points",
                xytext=(0, 9), ha="center", color=TEXTO, fontsize=8)

i = max(range(len(picos)), key=picos.__getitem__)
ax.scatter([dias[i]], [picos[i]], color="#ffb454", s=90, zorder=5)

ax.set_title("TradingLatino: pico de espectadores simultáneos por día",
             color=TEXTO, fontsize=13, loc="left", pad=14)
ax.set_ylabel("Espectadores (pico)", color=TEXTO)
ax.set_ylim(0, max(picos) * 1.15)
ax.grid(axis="y", color=GRIS, linewidth=0.8)
ax.tick_params(colors=TEXTO)
ax.xaxis.set_major_locator(mdates.DayLocator())
ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
for s in ax.spines.values():
    s.set_visible(False)

fig.tight_layout()
fig.savefig(salida, dpi=150, facecolor=FONDO)
print("guardado:", salida)
