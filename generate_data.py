"""
Generador de datos sintéticos para entrenar el modelo Random Forest de GlucoSmart.

Las features replican EXACTAMENTE las que la app móvil ya captura:
- edad (años)
- glucosa (mg/dL, promedio reciente)
- sistolica (mmHg, promedio reciente)
- diastolica (mmHg, promedio reciente)
- imc (Indice de Masa Corporal, calculado)
- antecedentes_familiares (0 o 1)
- sedentarismo (0 o 1)

La etiqueta `riesgo` toma 3 valores:
    0 = Bajo
    1 = Moderado / Prediabetes
    2 = Alto

Los criterios para asignar la etiqueta están inspirados en guías clínicas
referenciales (ADA, OMS) pero simplificados para fines de demostración.
NO reemplazan criterios médicos reales.
"""
from pathlib import Path

import numpy as np
import pandas as pd


def generate_synthetic_dataset(n_samples: int = 5000, random_seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(random_seed)

    # ---------- Edad ----------
    edad = rng.integers(18, 81, n_samples)

    # ---------- Glucosa ----------
    # Mezcla: 50% normales, 30% prediabéticos, 20% diabéticos
    n_normal = int(n_samples * 0.5)
    n_pre = int(n_samples * 0.3)
    n_dia = n_samples - n_normal - n_pre
    glucosa = np.concatenate([
        rng.normal(85, 10, n_normal),
        rng.normal(115, 8, n_pre),
        rng.normal(165, 30, n_dia),
    ])
    rng.shuffle(glucosa)
    glucosa = np.clip(glucosa, 60, 350).round(1)

    # ---------- IMC ----------
    n_norm_imc = int(n_samples * 0.4)
    n_sobre = int(n_samples * 0.35)
    n_obeso = n_samples - n_norm_imc - n_sobre
    imc = np.concatenate([
        rng.normal(22, 2, n_norm_imc),
        rng.normal(27.5, 1.5, n_sobre),
        rng.normal(33, 4, n_obeso),
    ])
    rng.shuffle(imc)
    imc = np.clip(imc, 15, 50).round(2)

    # ---------- Presión arterial ----------
    # Correlacionada parcialmente con IMC y edad
    sistolica = (
        110 + 0.3 * (imc - 22) + 0.4 * (edad - 30)
        + rng.normal(0, 12, n_samples)
    )
    sistolica = np.clip(sistolica, 80, 200).round().astype(int)

    diastolica = (
        70 + 0.2 * (imc - 22) + 0.15 * (edad - 30)
        + rng.normal(0, 8, n_samples)
    )
    diastolica = np.clip(diastolica, 50, 130).round().astype(int)

    # ---------- Factores binarios ----------
    antecedentes_familiares = rng.binomial(1, 0.25, n_samples)
    sedentarismo = rng.binomial(1, 0.45, n_samples)

    # ---------- Cálculo del puntaje de riesgo ----------
    # Reglas inspiradas en criterios ADA/OMS
    risk_score = (
        np.where(glucosa >= 126, 3.0, np.where(glucosa >= 100, 1.5, 0))
        + np.where(imc >= 30, 2.0, np.where(imc >= 25, 0.8, 0))
        + np.where(sistolica >= 140, 1.5, np.where(sistolica >= 130, 0.7, 0))
        + np.where(diastolica >= 90, 1.0, 0)
        + np.where(edad >= 60, 1.0, np.where(edad >= 45, 0.5, 0))
        + antecedentes_familiares * 1.2
        + sedentarismo * 0.8
        + rng.normal(0, 0.4, n_samples)  # ruido para realismo
    )

    # Clasificación en 3 niveles
    riesgo = np.where(risk_score >= 4.0, 2, np.where(risk_score >= 2.0, 1, 0))

    return pd.DataFrame({
        "edad": edad,
        "glucosa": glucosa,
        "sistolica": sistolica,
        "diastolica": diastolica,
        "imc": imc,
        "antecedentes_familiares": antecedentes_familiares,
        "sedentarismo": sedentarismo,
        "riesgo": riesgo,
    })


if __name__ == "__main__":
    df = generate_synthetic_dataset(5000)

    output_path = Path(__file__).parent / "dataset_sintetico.csv"
    df.to_csv(output_path, index=False)

    print(f"Dataset generado en: {output_path}")
    print(f"Total de muestras: {len(df)}")
    print("\nDistribución de clases de riesgo:")
    print(df["riesgo"].value_counts().sort_index().to_string())
    print("\nEstadísticas descriptivas:")
    print(df.describe().round(2).to_string())
