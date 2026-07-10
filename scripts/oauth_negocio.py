"""Credenciales OAuth de la cuenta del negocio, compartidas por los
scripts de aprovisionamiento (`setup_sheets.py`, `setup_calendars.py`).

Modelo de dos credenciales (Docs/desarrollo_tecnico.md §3.5):

  - **OAuth de la cuenta del negocio** (este módulo): autorizado UNA VEZ
    por el PO ejecutando `authorize.py`. Los scripts de aprovisionamiento
    lo usan para crear el Sheets y los calendarios A NOMBRE de la cuenta
    del negocio (los dueños conservan la propiedad).
  - **Service account** (§3.4): la usa el backend en producción para
    leer/escribir Sheets y Calendar sin intervención humana. No es este
    módulo — la crea `setup_gcp.sh` (F1.3).

Este módulo NO ejecuta el flujo interactivo (eso es `authorize.py`); solo
carga y refresca el token ya generado. Si no existe, falla con un mensaje
claro indicando que hay que correr `authorize.py` primero.
"""

from __future__ import annotations

import pathlib

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

# Scopes que necesitan, en conjunto, todos los scripts de aprovisionamiento
# que reutilizan este token (setup_sheets.py y, más adelante, F1.2
# setup_calendars.py). Pedirlos todos de una vez evita reautorizar.
SCOPES: list[str] = [
    "https://www.googleapis.com/auth/spreadsheets",
    # drive.file: alcance mínimo -- solo archivos creados/abiertos por esta
    # app (crear el spreadsheet y compartirlo con la service account).
    "https://www.googleapis.com/auth/drive.file",
    # Calendar completo: lo usará setup_calendars.py (F1.2) para crear un
    # calendario por pieza y compartirlo (ACL) con la service account.
    "https://www.googleapis.com/auth/calendar",
]

# Carpeta local para credenciales (NUNCA se commitea, ver .gitignore).
CARPETA_CREDENCIALES = pathlib.Path(__file__).parent / ".credenciales"
RUTA_CLIENT_SECRET = CARPETA_CREDENCIALES / "client_secret.json"
RUTA_TOKEN = CARPETA_CREDENCIALES / "token_negocio.json"


class CredencialesNoDisponiblesError(RuntimeError):
    """Se lanza cuando no existe (o no es válido) el token de la cuenta
    del negocio y hace falta correr `authorize.py`."""


def obtener_credenciales() -> Credentials:
    """Carga las credenciales OAuth de la cuenta del negocio, refrescando
    el access token si venció (usando el refresh token guardado).

    Lanza CredencialesNoDisponiblesError con instrucciones si el token no
    existe todavía (el PO no ha corrido `authorize.py`, dependencia F1.0).
    """
    if not RUTA_TOKEN.exists():
        raise CredencialesNoDisponiblesError(
            f"No se encontró el token de la cuenta del negocio en "
            f"{RUTA_TOKEN}.\n"
            "Ejecuta primero: python scripts/authorize.py\n"
            "(requiere scripts/.credenciales/client_secret.json descargado "
            "desde Google Cloud Console — ver scripts/README.md, F1.0)."
        )

    credenciales = Credentials.from_authorized_user_file(str(RUTA_TOKEN), SCOPES)

    if credenciales and credenciales.expired and credenciales.refresh_token:
        try:
            credenciales.refresh(Request())
        except RefreshError as error:
            raise CredencialesNoDisponiblesError(
                "El refresh token guardado ya no es válido (revocado o "
                "expirado). Vuelve a ejecutar: python scripts/authorize.py"
            ) from error
        # Persistir el access token renovado para no repetir el refresh
        # innecesariamente en la próxima ejecución.
        RUTA_TOKEN.write_text(credenciales.to_json(), encoding="utf-8")

    if not credenciales or not credenciales.valid:
        raise CredencialesNoDisponiblesError(
            "Las credenciales cargadas no son válidas. Vuelve a ejecutar: "
            "python scripts/authorize.py"
        )

    return credenciales
