"""Configuración compartida de pytest.

`scripts/` no es un paquete Python instalado (los scripts de
aprovisionamiento se ejecutan directo con `python scripts/archivo.py`,
ver docstrings de cada uno), así que para poder importarlos en las
pruebas agregamos esa carpeta a `sys.path`.

También agregamos la raíz del repo a `sys.path` para poder hacer
`import app...` (paquete del backend real, F2.4 en adelante) sin
depender de que el repo esté instalado como paquete.
"""

from __future__ import annotations

import pathlib
import sys

RUTA_RAIZ = pathlib.Path(__file__).parent.parent
if str(RUTA_RAIZ) not in sys.path:
    sys.path.insert(0, str(RUTA_RAIZ))

RUTA_SCRIPTS = RUTA_RAIZ / "scripts"
if str(RUTA_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(RUTA_SCRIPTS))
