"""Sirve exclusivamente la interfaz estática para una prueba HTTPS temporal."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


WEB = Path(__file__).resolve().parent / 'trazador_singfo_ble' / 'web'
ARCHIVOS = {
    '/': ('index.html', 'text/html; charset=utf-8'),
    '/transporte-ble.js': ('transporte-ble.js', 'text/javascript; charset=utf-8'),
}


class Interfaz(BaseHTTPRequestHandler):
    def enviar(self, incluir_cuerpo):
        ruta = self.path.split('?', 1)[0]
        if ruta not in ARCHIVOS:
            self.send_error(404)
            return
        nombre, tipo = ARCHIVOS[ruta]
        contenido = (WEB / nombre).read_bytes()
        self.send_response(200)
        self.send_header('Content-Type', tipo)
        self.send_header('Content-Length', str(len(contenido)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Permissions-Policy', 'bluetooth=(self)')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy',
                         "default-src 'none'; script-src 'self' 'unsafe-inline'; "
                         "style-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        if incluir_cuerpo:
            self.wfile.write(contenido)

    def do_GET(self):
        self.enviar(True)

    def do_HEAD(self):
        self.enviar(False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--puerto', type=int, default=8770)
    args = parser.parse_args()
    with ThreadingHTTPServer(('127.0.0.1', args.puerto), Interfaz) as http:
        http.serve_forever()


if __name__ == '__main__':
    main()
