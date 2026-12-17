"""Tarea diaria (la corre GitHub todos los días, ver .github/workflows/tarea-diaria.yml):

1. Consulta la base para que Supabase la vea en uso (en el plan gratis, pausa el proyecto tras 7 días sin uso)
   y revisa que el respaldo automático de la noche se haya hecho.
2. Una vez por semana sube una copia del respaldo a Google Drive (si Drive está configurado).

Si algo falla, termina con error: GitHub te manda un correo avisando.
Se puede correr a mano:  py -3.14 herramientas/tarea_diaria.py [--drive]   (--drive: subir a Drive ya)
"""
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from comun import drive  # noqa: E402
from comun import respaldos as rs  # noqa: E402
from comun.db import conectar  # noqa: E402


def consultar_base():
    con = conectar()
    try:
        n = con.execute("SELECT (SELECT COUNT(*) FROM clientes) + (SELECT COUNT(*) FROM pres_meses) "
                        "+ (SELECT COUNT(*) FROM amway_productos) AS n").fetchone()["n"]
    finally:
        con.close()
    return n


def main(forzar_drive=False):
    problemas = []
    n = consultar_base()
    print(f"✅ Base activa ({n} registros de muestra).")

    lista = rs.listar()
    ultimo = next((r for r in lista if r["tipo"] == "automatico"), None)
    if not ultimo or datetime.now(rs.HORA_AR) - ultimo["creado"] > timedelta(hours=30):
        problemas.append("El respaldo automático de la base no se hizo en las últimas 30 horas.")
    else:
        print(f"✅ Último respaldo automático: {ultimo['creado']:%d/%m/%Y %H:%M}.")

    if not drive.credenciales():
        print("ℹ️ Google Drive no está configurado: no se sube copia.")
    elif forzar_drive or drive.toca_copia():
        try:
            r = drive.subir_respaldo("tarea diaria")
            print(f"✅ Copia subida a Drive: {r['archivo']} ({r['tamano'] // 1024} KB)"
                  + (f", se borraron {r['borradas']} copias viejas." if r["borradas"] else "."))
        except drive.ErrorDrive as e:
            problemas.append(f"No se pudo subir la copia a Drive: {e}")
    else:
        u = drive.ultima_subida()
        print(f"✅ Copia en Drive al día (última: {u['creado']:%d/%m/%Y %H:%M}).")

    for p in problemas:
        print(f"❌ {p}")
    return 1 if problemas else 0


if __name__ == "__main__":
    if os.environ.get("GITHUB_ACTIONS") and not os.environ.get("DATABASE_URL"):
        print("⚠️ Falta cargar DATABASE_URL en los secrets de GitHub (Settings → Secrets and variables → Actions).")
        sys.exit(0)
    sys.exit(main("--drive" in sys.argv))
