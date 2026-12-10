"""Sirve la vista de cliente y calcula escenarios con el motor compartido."""
from __future__ import annotations

import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json

from src.models.escenarios import Proyecto, cargar_resultados, evaluar
from src.warehouse.export_resultados import SALIDA


class VistaCliente(SimpleHTTPRequestHandler):
    def end_headers(self):
        # Los JS y el JSON se revalidan en cada visita: si no, el navegador sigue usando
        # la versión anterior del código (por ejemplo, el orden del ranking) tras actualizarlo.
        if self.command == "GET":
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def responder(self, codigo, datos):
        contenido = json.dumps(datos, allow_nan=False, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(contenido)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(contenido)

    def do_POST(self):
        if self.path != "/api/escenario":
            self.responder(404, {"error": "Ruta desconocida."})
            return
        try:
            longitud = int(self.headers.get("Content-Length", "0"))
            if not 0 < longitud <= 4096 or self.headers.get_content_type() != "application/json":
                raise ValueError("Se necesita un proyecto en formato JSON.")
            proyecto = Proyecto(**json.loads(self.rfile.read(longitud)))
        except (ValueError, TypeError) as error:
            self.responder(400, {"error": str(error)})
            return
        try:
            datos, puntuaciones = cargar_resultados(SALIDA, SALIDA.stat().st_mtime_ns)
        except (OSError, ValueError):
            self.responder(503, {"error": "Publica el ranking con python -m src.warehouse.export_resultados."})
            return
        self.responder(200, evaluar(datos, proyecto, puntuaciones))


def crear_servidor(puerto):
    handler = partial(VistaCliente, directory=str(SALIDA.parents[1]))
    return ThreadingHTTPServer(("127.0.0.1", puerto), handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--puerto", type=int, default=8765)
    args = parser.parse_args()
    with crear_servidor(args.puerto) as servidor:
        print(f"Vista de cliente en http://127.0.0.1:{servidor.server_port}", flush=True)
        try:
            servidor.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
