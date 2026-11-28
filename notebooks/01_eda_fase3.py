"""Fase 3: análisis exploratorio y correlaciones de la viabilidad de un CPD.

Lee `vw_features_municipio` del warehouse en solo lectura y genera tablas (CSV) y figuras (PNG)
en `docs/img/eda/`. Las conclusiones están en `docs/03_analisis_exploratorio.md`.

Ejecutar desde la raíz del proyecto:
    python notebooks/01_eda_fase3.py

Formato de celdas `# %%` para poder ejecutarlo como notebook (VS Code / Spyder) o como script.
"""

# %%
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # sin ventanas: solo guarda figuras
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.models.split import ETIQUETA, FUGA, NO_PREDICTORAS, cargar_vista  # noqa: E402

FIG = ROOT / "docs" / "img" / "eda"
FIG.mkdir(parents=True, exist_ok=True)
sns.set_theme(style="whitegrid")

df = cargar_vista()
y = df[ETIQUETA].astype(int)
print(f"Municipios: {len(df)} · columnas: {df.shape[1]} · con CPD operativo: {y.sum()} ({y.mean():.2%})")

# %%  1. Calidad: faltantes, atípicos (IQR), asimetría y duplicados
num = df.select_dtypes(include="number").columns.tolist()
bools = [c for c in df.select_dtypes(include="bool").columns if c != ETIQUETA]

q1, q3 = df[num].quantile(0.25), df[num].quantile(0.75)
iqr = q3 - q1
calidad = pd.DataFrame({
    "pct_faltantes": df[num].isna().mean() * 100,
    "pct_atipicos_iqr": ((df[num] < q1 - 1.5 * iqr) | (df[num] > q3 + 1.5 * iqr)).mean() * 100,
    "asimetria": df[num].skew(),
    "minimo": df[num].min(),
    "maximo": df[num].max(),
}).sort_values("pct_faltantes", ascending=False)
calidad.round(2).to_csv(FIG / "calidad_variables.csv", encoding="utf-8")

print("Duplicados por código INE:", int(df["ine"].duplicated().sum()))
print("Duplicados de fila completa:", int(df.duplicated().sum()))
print("Variables con faltantes:", int((calidad["pct_faltantes"] > 0).sum()), "de", len(calidad))
print(calidad.head(12).round(2).to_string())

fig, ax = plt.subplots(figsize=(8, 6))
top_f = calidad[calidad["pct_faltantes"] > 0].head(20)
sns.barplot(x=top_f["pct_faltantes"], y=top_f.index, ax=ax, color="#4C72B0")
ax.set_xlabel("% de municipios sin dato")
ax.set_ylabel("")
ax.set_title("Faltantes por variable (20 mayores)")
fig.tight_layout()
fig.savefig(FIG / "01_faltantes.png", dpi=130)
plt.close(fig)

# %%  2. Etiqueta: reparto por comunidad autónoma
por_ccaa = df.groupby("ccaa")[ETIQUETA].agg(["sum", "size"]).rename(columns={"sum": "con_cpd", "size": "municipios"})
por_ccaa["pct_con_cpd"] = por_ccaa["con_cpd"] / por_ccaa["municipios"] * 100
por_ccaa.sort_values("con_cpd", ascending=False).round(2).to_csv(FIG / "cpd_por_ccaa.csv", encoding="utf-8")
print(por_ccaa.sort_values("con_cpd", ascending=False).to_string())

fig, ax = plt.subplots(figsize=(9, 6))
orden = por_ccaa.sort_values("con_cpd", ascending=True)
sns.barplot(x=orden["con_cpd"], y=orden.index, ax=ax, color="#55A868")
ax.set_xlabel("Municipios con CPD operativo")
ax.set_ylabel("")
ax.set_title("Municipios con CPD operativo por comunidad autónoma")
fig.tight_layout()
fig.savefig(FIG / "02_cpd_por_ccaa.png", dpi=130)
plt.close(fig)

# %%  3. Correlación de cada variable con la etiqueta (Pearson = point-biserial; Spearman = por rangos)
Xn = df[num + bools].astype(float)
Xn = Xn.drop(columns=[c for c in Xn.columns if c == ETIQUETA], errors="ignore")
yf = y.astype(float)

rel = pd.DataFrame({
    "pearson": Xn.corrwith(yf),
    "spearman": Xn.corrwith(yf, method="spearman"),
    "pct_faltantes": Xn.isna().mean() * 100,
})
rel["abs_spearman"] = rel["spearman"].abs()


def marca(col: str) -> str:
    if col in FUGA:
        return "fuga (excluida en split.py)"
    if col.startswith(("n_cpd_cartera", "mw_cpd_cartera")):
        return "revisar: cartera de CPD"
    if col in NO_PREDICTORAS:
        return "identificador/metadato"
    return ""


rel["nota"] = [marca(c) for c in rel.index]
rel = rel.sort_values("abs_spearman", ascending=False)
rel.round(3).to_csv(FIG / "correlacion_con_etiqueta.csv", encoding="utf-8")
print(rel.head(30).round(3).to_string())

# %%  4. Figura: correlaciones con la etiqueta (sin fugas)
fig, ax = plt.subplots(figsize=(9, 9))
limpio = rel[rel["nota"] == ""].head(25)
colores = ["#C44E52" if v < 0 else "#4C72B0" for v in limpio["spearman"]]
ax.barh(limpio.index[::-1], limpio["spearman"][::-1], color=colores[::-1])
ax.axvline(0, color="black", lw=0.8)
ax.set_xlabel("Correlación de Spearman con tiene_cpd_operativo")
ax.set_title("Variables más relacionadas con la viabilidad (sin fugas)")
fig.tight_layout()
fig.savefig(FIG / "03_correlacion_etiqueta.png", dpi=130)
plt.close(fig)

# %%  5. Multicolinealidad: pares de variables casi redundantes (|Spearman| > 0.9), sin fugas
sin_fuga = [c for c in Xn.columns if c not in FUGA]
C = Xn[sin_fuga].corr(method="spearman")
pares = []
for i, a in enumerate(C.columns):
    for b in C.columns[i + 1:]:
        r = C.loc[a, b]
        if pd.notna(r) and abs(r) > 0.9:
            pares.append((a, b, round(float(r), 3)))
pares_df = pd.DataFrame(pares, columns=["variable_a", "variable_b", "spearman"]).sort_values(
    "spearman", key=abs, ascending=False)
pares_df.to_csv(FIG / "pares_multicolineales.csv", index=False, encoding="utf-8")
print(f"Pares con |Spearman| > 0,9: {len(pares_df)}")
print(pares_df.to_string(index=False))

# %%  6. Figura: matriz de correlación entre las 20 variables más relacionadas
top20 = [c for c in limpio.index[:20]]
fig, ax = plt.subplots(figsize=(11, 9))
sns.heatmap(Xn[top20].corr(method="spearman"), cmap="RdBu_r", vmin=-1, vmax=1, center=0,
            annot=False, ax=ax, cbar_kws={"label": "Spearman"})
ax.set_title("Correlación entre las 20 variables más relacionadas con la viabilidad")
fig.tight_layout()
fig.savefig(FIG / "04_matriz_correlacion_top20.png", dpi=130)
plt.close(fig)

# %%  7. Mediana en municipios con CPD frente a sin CPD (las variables con más señal)
mediana = pd.DataFrame({
    "mediana_sin_cpd": Xn[y == 0].median(),
    "mediana_con_cpd": Xn[y == 1].median(),
}).loc[limpio.index[:12]]
mediana.round(2).to_csv(FIG / "medianas_por_etiqueta.csv", encoding="utf-8")
print(mediana.round(2).to_string())

fig, axes = plt.subplots(3, 4, figsize=(14, 10))
for ax, col in zip(axes.flat, limpio.index[:12]):
    datos = df[[col, ETIQUETA]].dropna()
    sns.boxplot(x=datos[ETIQUETA].map({False: "sin CPD", True: "con CPD"}), y=datos[col],
                ax=ax, showfliers=False, color="#DDDDDD")
    ax.set_title(col, fontsize=9)
    ax.set_xlabel("")
    ax.set_ylabel("")
fig.suptitle("Distribución de las 12 variables más relacionadas, por etiqueta (sin atípicos extremos)")
fig.tight_layout()
fig.savefig(FIG / "05_boxplots_por_etiqueta.png", dpi=130)
plt.close(fig)

# %%  8. Comprobación de fuga: las columnas excluidas deben correlacionar casi perfectamente
print("\nColumnas con fuga (deben tener Spearman muy alto):")
print(rel.loc[[c for c in FUGA if c in rel.index], ["spearman", "pct_faltantes"]].round(3).to_string())
