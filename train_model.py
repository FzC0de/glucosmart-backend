"""
Entrena un clasificador Random Forest sobre el dataset sintético
y guarda el modelo en `model.joblib`.

Ejecutar UNA vez antes del primer despliegue:
    python train_model.py

Volver a ejecutar si se modifican `generate_data.py` o se quiere
re-entrenar con más muestras.
"""
from pathlib import Path

import joblib
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.model_selection import cross_val_score, train_test_split

from generate_data import generate_synthetic_dataset

FEATURES = [
    "edad",
    "glucosa",
    "sistolica",
    "diastolica",
    "imc",
    "antecedentes_familiares",
    "sedentarismo",
]
TARGET = "riesgo"
CLASS_NAMES = ["Bajo", "Moderado", "Alto"]
MODEL_PATH = Path(__file__).parent / "model.joblib"


def train() -> None:
    print("Generando dataset sintético...")
    df = generate_synthetic_dataset(n_samples=5000)

    X = df[FEATURES]
    y = df[TARGET]

    print(f"\nMuestras totales: {len(df)}")
    print(f"Features:         {FEATURES}")
    print(f"Clases:           {sorted(y.unique())}  -> {CLASS_NAMES}")

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    print("\nEntrenando Random Forest (200 árboles)...")
    model = RandomForestClassifier(
        n_estimators=200,
        max_depth=10,
        min_samples_split=5,
        random_state=42,
        n_jobs=-1,
    )
    model.fit(X_train, y_train)

    print("\nValidación cruzada (5 folds) en datos de entrenamiento:")
    scores = cross_val_score(model, X_train, y_train, cv=5, n_jobs=-1)
    print(f"  Accuracy promedio: {scores.mean():.3f} (+/- {scores.std() * 2:.3f})")

    print("\nReporte de clasificación (test set):")
    y_pred = model.predict(X_test)
    print(classification_report(y_test, y_pred, target_names=CLASS_NAMES))

    print("Matriz de confusión:")
    print(pd.DataFrame(
        confusion_matrix(y_test, y_pred),
        index=[f"real_{c}" for c in CLASS_NAMES],
        columns=[f"pred_{c}" for c in CLASS_NAMES],
    ).to_string())

    print("\nImportancia de cada feature:")
    importances = pd.Series(model.feature_importances_, index=FEATURES)
    importances = importances.sort_values(ascending=False)
    for name, val in importances.items():
        print(f"  {name:30s} {val:.4f}")

    bundle = {
        "model": model,
        "features": FEATURES,
        "classes": CLASS_NAMES,
        "metadata": {
            "n_train": len(X_train),
            "n_test": len(X_test),
            "cv_accuracy": float(scores.mean()),
        },
    }
    joblib.dump(bundle, MODEL_PATH)

    print(f"\nModelo guardado en: {MODEL_PATH}")
    print(f"Tamaño del archivo: {MODEL_PATH.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    train()
