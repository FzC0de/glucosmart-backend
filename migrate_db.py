"""
Script de MIGRACIÓN para v0.5.

⚠️ ATENCIÓN: BORRA TODOS LOS DATOS EXISTENTES.

Lo que hace:
1. Elimina las tablas: suggestions, predictions, readings, users.
2. Las crea nuevamente con el esquema actualizado (incluye campos de auth).

Cuándo correrlo:
- UNA SOLA VEZ, durante el upgrade de v0.4 a v0.5.
- En local: `python migrate_db.py`
- En Render: usar la pestaña "Shell" del Web Service y ejecutar
  `python migrate_db.py`.

Después de correrlo, los usuarios deben volver a registrarse.
"""
from sqlalchemy import text

from database import Base, engine, init_db

# Importar models para que las tablas se registren en Base.metadata
import models  # noqa: F401


def main():
    print("=" * 60)
    print("MIGRACIÓN GlucoSmart v0.4 -> v0.5")
    print("=" * 60)
    print("Se borrarán las tablas: users, readings, predictions, suggestions")
    print()

    confirm = input("¿Estás seguro? Escribe 'SI BORRAR TODO' para continuar: ")
    if confirm != "SI BORRAR TODO":
        print("Cancelado.")
        return

    print("\n1. Borrando tablas existentes...")
    with engine.begin() as conn:
        # Orden importante por las foreign keys
        for tabla in ("suggestions", "predictions", "readings", "users"):
            try:
                conn.execute(text(f"DROP TABLE IF EXISTS {tabla} CASCADE"))
                print(f"   - {tabla} borrada")
            except Exception as e:
                print(f"   - Error borrando {tabla}: {e}")

    print("\n2. Creando tablas nuevas con esquema v0.5...")
    Base.metadata.create_all(bind=engine)
    init_db()
    print("   ✓ Tablas creadas")

    print("\n¡Migración completada!")
    print("Los usuarios deben registrarse nuevamente desde la app.")


if __name__ == "__main__":
    main()
