"""Publica los resultados y arranca la web de cliente y el dashboard local."""
from __future__ import annotations

import argparse
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

from config.settings import ROOT_DIR, WAREHOUSE_DIR
from src.warehouse.export_resultados import SALIDA, construir, publicar

GOLD_REQUERIDOS = (
    "dash_municipios", "dash_cpd", "dash_nudos", "dash_poblacion_serie",
    "dash_precio_mensual", "dash_precio_perfil_horario", "dash_demanda_mensual", "dash_ccaa_energia",
)


def _previsiones(entrada):
    """Convierte una previsión nacional al formato por comunidad (src/previsiones)."""
    from src.previsiones import por_comunidad

    por_comunidad.main(["--entrada", str(entrada), "--gold", str(WAREHOUSE_DIR)])


def _preparar(ranking, prevision):
    faltan = [nombre for nombre in GOLD_REQUERIDOS if not (WAREHOUSE_DIR / f"{nombre}.parquet").is_file()]
    if faltan:
        raise FileNotFoundError("Faltan Parquet Gold: " + ", ".join(faltan) +
                                ". Consulta la preparación de datos y ejecuta src.warehouse.export_gold.")
    if ranking is None:
        # Primero la tabla de resultados común (índice + notas por criterio); si no
        # existe, el ranking del clasificador; si tampoco, la referencia por población.
        candidatos = [WAREHOUSE_DIR / "resultados_municipio.parquet", WAREHOUSE_DIR / "ranking_municipios.parquet"]
        ranking = next((ruta for ruta in candidatos if ruta.is_file()), None)
    datos = construir(WAREHOUSE_DIR, ranking, prevision)
    publicar(datos, SALIDA)
    print(f"{len(datos['municipios'])} municipios · Referencia: {datos['origen']}", flush=True)


def _puertos(web: int, dashboard: int) -> None:
    if web == dashboard or any(not 1 <= p <= 65535 for p in (web, dashboard)):
        raise ValueError("Indica dos puertos distintos entre 1 y 65535.")
    for puerto in (web, dashboard):
        with socket.socket() as conexion:
            conexion.bind(("127.0.0.1", puerto))


def _listar_servicios(procesos, servicios, comprobar):
    cliente = build_opener(ProxyHandler({}))
    pendientes = dict(servicios)
    limite = time.monotonic() + 45
    while True:
        for proceso in procesos:
            if (codigo := proceso.poll()) is not None:
                raise RuntimeError(f"Un servicio terminó durante el arranque o ejecución (código {codigo}).")
        for nombre, url in list(pendientes.items()):
            try:
                with cliente.open(url, timeout=1) as respuesta:
                    listo = respuesta.status == 200
                    respuesta.read()
            except (OSError, URLError):
                listo = False
            if listo:
                del pendientes[nombre]
        if not pendientes and comprobar:
            print("Web, resultados municipales y dashboard disponibles.", flush=True)
            return
        if pendientes and time.monotonic() > limite:
            raise RuntimeError("Sin respuesta de " + ", ".join(pendientes))
        time.sleep(0.3 if pendientes else 1)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ranking", type=Path, help="ranking Parquet alternativo")
    parser.add_argument("--prevision-demanda", type=Path, help="previsión de demanda nacional alternativa")
    parser.add_argument("--previsiones", type=Path,
                        help="previsiones de precio y CO2 (formato prevision_series) para repartir por comunidad")
    parser.add_argument("--puerto-web", type=int, default=8765)
    parser.add_argument("--puerto-dashboard", type=int, default=8501)
    parser.add_argument("--comprobar", action="store_true", help="comprueba los servicios y termina")
    args = parser.parse_args(argv)
    procesos = []
    try:
        _puertos(args.puerto_web, args.puerto_dashboard)
        if args.previsiones is not None:
            _previsiones(args.previsiones)
        _preparar(args.ranking, args.prevision_demanda)
        web = f"http://127.0.0.1:{args.puerto_web}"
        dashboard = f"http://127.0.0.1:{args.puerto_dashboard}"
        print(f"Web: {web}\nDashboard: {dashboard}\nPulsa Ctrl+C para cerrar ambos.", flush=True)
        procesos.append(subprocess.Popen(
            [sys.executable, "-m", "src.web_cliente.servidor", "--puerto", str(args.puerto_web)], cwd=ROOT_DIR))
        procesos.append(subprocess.Popen(
            [sys.executable, "-m", "streamlit", "run", "src/dashboard/app.py", "--server.address=127.0.0.1",
             f"--server.port={args.puerto_dashboard}", "--server.headless=true", "--browser.gatherUsageStats=false"],
            cwd=ROOT_DIR))
        _listar_servicios(procesos, {"web": web, "resultados": f"{web}/datos/resultados.json",
                                     "dashboard": f"{dashboard}/_stcore/health"}, args.comprobar)
    except KeyboardInterrupt:
        pass
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"No se pudo arrancar la plataforma. {error}\n")
    finally:
        for proceso in procesos:
            if proceso.poll() is None:
                proceso.terminate()
        for proceso in procesos:
            try:
                proceso.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proceso.kill()
                proceso.wait()


if __name__ == "__main__":
    main()
