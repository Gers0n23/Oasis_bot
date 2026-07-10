#!/usr/bin/env python3
"""Autorización OAuth de la cuenta del negocio (flujo de app instalada).

Referencia: Docs/desarrollo_tecnico.md §3.5 ("Modelo de dos credenciales")
y tarjeta F1.0/F1.1 de Docs/TABLERO.md.

Qué hace:
    Abre el navegador para que el PO inicie sesión con la cuenta Google
    EXCLUSIVA del negocio (§3.1, ej. piezas.familia@gmail.com) y apruebe
    los permisos solicitados (Sheets, Drive.file, Calendar). Al terminar,
    guarda el token (incluye refresh token) en
    `scripts/.credenciales/token_negocio.json`, que después reutilizan
    `setup_sheets.py` y `setup_calendars.py` sin volver a pedir login.

Requisito previo (responsabilidad del PO, tarjeta F1.0):
    1. Crear un proyecto en Google Cloud Console (o reutilizar el que
       crea setup_gcp.sh) y habilitar la pantalla de consentimiento OAuth
       (tipo "Externo", modo prueba/testing basta para este uso interno).
    2. Crear una credencial OAuth de tipo "Aplicación de escritorio"
       (APIs y servicios → Credenciales → Crear credenciales → ID de
       cliente de OAuth → Aplicación de escritorio).
    3. Descargar el JSON de esa credencial y guardarlo exactamente como:
           scripts/.credenciales/client_secret.json
       (la carpeta `.credenciales/` está en .gitignore: nunca se commitea).

Ejecución:
    python scripts/authorize.py

    Se abrirá el navegador; iniciar sesión con la cuenta del NEGOCIO (no
    la personal) y aceptar los permisos. Si no hay navegador disponible
    en el entorno (ej. servidor remoto), usar --sin-navegador para el
    flujo de copiar/pegar código.

Este script es idempotente en el sentido de que se puede volver a
ejecutar en cualquier momento (por ejemplo, si se necesita ampliar
`SCOPES` en el futuro) y simplemente sobreescribe el token guardado.
"""

from __future__ import annotations

import argparse
import sys

from google_auth_oauthlib.flow import InstalledAppFlow

from oauth_negocio import (
    CARPETA_CREDENCIALES,
    RUTA_CLIENT_SECRET,
    RUTA_TOKEN,
    SCOPES,
)


def parsear_argumentos() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Autoriza la cuenta Google del negocio (OAuth, app instalada) "
            "para los scripts de aprovisionamiento de Oasis Bot."
        )
    )
    parser.add_argument(
        "--sin-navegador",
        action="store_true",
        help=(
            "Usa el flujo de consola (copiar URL, pegar código de "
            "verificación) en vez de abrir un navegador local. Útil en "
            "entornos sin interfaz gráfica."
        ),
    )
    parser.add_argument(
        "--puerto",
        type=int,
        default=0,
        help="Puerto local para el callback OAuth (0 = puerto libre automático).",
    )
    return parser.parse_args()


def main() -> int:
    argumentos = parsear_argumentos()

    if not RUTA_CLIENT_SECRET.exists():
        print(
            "ERROR: no se encontró el archivo de credenciales OAuth en:\n"
            f"  {RUTA_CLIENT_SECRET}\n\n"
            "Pasos previos (responsabilidad del PO, tarjeta F1.0):\n"
            "  1. Google Cloud Console → APIs y servicios → Credenciales\n"
            "  2. Crear credenciales → ID de cliente de OAuth → "
            "Aplicación de escritorio\n"
            "  3. Descargar el JSON y guardarlo exactamente en la ruta "
            "de arriba.\n",
            file=sys.stderr,
        )
        return 1

    CARPETA_CREDENCIALES.mkdir(parents=True, exist_ok=True)

    flujo = InstalledAppFlow.from_client_secrets_file(
        str(RUTA_CLIENT_SECRET), SCOPES
    )

    if argumentos.sin_navegador:
        credenciales = flujo.run_console()
    else:
        credenciales = flujo.run_local_server(port=argumentos.puerto)

    RUTA_TOKEN.write_text(credenciales.to_json(), encoding="utf-8")

    print("Autorización completada.")
    print(f"Token guardado en: {RUTA_TOKEN}")
    print(
        "Ya puedes ejecutar: python scripts/setup_sheets.py "
        "(y, más adelante, setup_calendars.py)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
