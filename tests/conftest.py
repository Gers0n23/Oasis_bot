"""Configuración compartida de pytest.

`scripts/` no es un paquete Python instalado (los scripts de
aprovisionamiento se ejecutan directo con `python scripts/archivo.py`,
ver docstrings de cada uno), así que para poder importarlos en las
pruebas agregamos esa carpeta a `sys.path`.
"""

from __future__ import annotations

import pathlib
import sys

RUTA_SCRIPTS = pathlib.Path(__file__).parent.parent / "scripts"
if str(RUTA_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(RUTA_SCRIPTS))
