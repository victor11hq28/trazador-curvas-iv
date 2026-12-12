"""Incluye el HTML local y reutiliza el modelo y los barridos ya verificados."""

import hashlib
import json
from pathlib import Path


FIRMWARE = Path(__file__).resolve().parent
ORIGEN = FIRMWARE / 'prueba_singfo_esp32'
DESTINO = FIRMWARE / 'trazador_singfo_wifi'


def preparar():
    informe = json.loads((ORIGEN / 'exportacion.json').read_text(encoding='utf-8'))
    for nombre in ('modelo_svm.h', 'curvas_demo.h', 'procesamiento_svm.h'):
        contenido = (ORIGEN / nombre).read_bytes()
        assert hashlib.sha256(contenido).hexdigest() == informe['fuentes_sha256'][nombre]
        (DESTINO / nombre).write_bytes(contenido)

    html = (DESTINO / 'web/index.html').read_text(encoding='utf-8')
    assert ')TRAZADOR_HTML"' not in html
    codigo = (
        '#pragma once\n#include <Arduino.h>\n'
        '// Generado desde web/index.html.\n'
        'static const char PAGINA_WEB[] PROGMEM = R"TRAZADOR_HTML('
        + html + ')TRAZADOR_HTML";\n'
    )
    (DESTINO / 'pagina_web.h').write_text(codigo, encoding='utf-8')


if __name__ == '__main__':
    preparar()
