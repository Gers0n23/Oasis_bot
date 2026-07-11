"""Pruebas de idempotencia de scripts/setup_gcp.sh.

No hay `gcloud` real disponible en este entorno de desarrollo (no se
ejecuta contra el proyecto GCP real -- ver Docs/TABLERO.md, F1.3). En su
lugar se instala un `gcloud` de prueba (stub) al inicio del PATH que
registra cada invocación en un archivo de log y devuelve respuestas
controladas por variables de entorno (FAKE_*), lo que permite ejercitar
la lógica de "verificar existencia antes de crear" del script SIN red ni
credenciales reales.

La validación end-to-end contra el proyecto GCP real
(`oasis-bot-arriendo`) queda pendiente de que el Product Owner ejecute el
script en vivo (ver docstring de setup_gcp.sh y scripts/README.md).
"""

from __future__ import annotations

import os
import pathlib
import stat
import subprocess

import pytest

RUTA_REPO = pathlib.Path(__file__).parent.parent
RUTA_SCRIPT = RUTA_REPO / "scripts" / "setup_gcp.sh"

STUB_GCLOUD = r"""#!/usr/bin/env bash
# gcloud de prueba: registra la invocación y responde según FAKE_*.
echo "$@" >> "$GCLOUD_CALL_LOG"

case "$1" in
  config)
    if [[ "$2" == "get-value" ]]; then
      echo "${FAKE_PROJECT:-}"
      exit 0
    fi
    ;;
  services)
    case "$2" in
      list)
        IFS=',' read -ra apis <<< "${FAKE_APIS_ENABLED:-}"
        for a in "${apis[@]}"; do
          [[ -n "$a" ]] && echo "$a"
        done
        exit 0
        ;;
      enable)
        exit 0
        ;;
    esac
    ;;
  iam)
    if [[ "$2" == "service-accounts" ]]; then
      case "$3" in
        describe)
          if [[ "${FAKE_SA_EXISTS:-false}" == "true" ]]; then
            exit 0
          else
            exit 1
          fi
          ;;
        create)
          exit 0
          ;;
        keys)
          if [[ "$4" == "create" ]]; then
            echo '{"type": "service_account", "fake": true}' > "$5"
            exit 0
          fi
          ;;
      esac
    fi
    ;;
  secrets)
    case "$2" in
      describe)
        nombre="$3"
        IFS=',' read -ra existentes <<< "${FAKE_SECRETS_EXISTING:-}"
        for e in "${existentes[@]}"; do
          if [[ "$e" == "$nombre" ]]; then
            exit 0
          fi
        done
        exit 1
        ;;
      create)
        exit 0
        ;;
      versions)
        exit 0
        ;;
    esac
    ;;
esac
exit 0
"""


@pytest.fixture()
def entorno_stub(tmp_path):
    """Instala el gcloud de prueba en un PATH aislado y arma el entorno
    base (proyecto definido, service account y secretos "no existen" por
    defecto) que cada test puede sobreescribir."""
    carpeta_bin = tmp_path / "bin"
    carpeta_bin.mkdir()
    ruta_stub = carpeta_bin / "gcloud"
    ruta_stub.write_text(STUB_GCLOUD, encoding="utf-8")
    ruta_stub.chmod(ruta_stub.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)

    archivo_log = tmp_path / "gcloud_calls.log"
    archivo_log.write_text("", encoding="utf-8")

    env = dict(os.environ)
    env["PATH"] = f"{carpeta_bin}{os.pathsep}{env.get('PATH', '')}"
    env["GCLOUD_CALL_LOG"] = str(archivo_log)
    env["FAKE_PROJECT"] = "oasis-bot-arriendo"
    env["FAKE_APIS_ENABLED"] = ""
    env["FAKE_SA_EXISTS"] = "false"
    env["FAKE_SECRETS_EXISTING"] = ""
    # Evitar que una variable real del entorno de desarrollo interfiera.
    env.pop("GOOGLE_CLOUD_PROJECT", None)

    return {"env": env, "log": archivo_log}


def _ejecutar_script(entorno_stub, env_extra: dict[str, str] | None = None):
    env = dict(entorno_stub["env"])
    if env_extra:
        env.update(env_extra)
    resultado = subprocess.run(
        ["bash", str(RUTA_SCRIPT)],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return resultado


def _lineas_log(entorno_stub) -> list[str]:
    return entorno_stub["log"].read_text(encoding="utf-8").splitlines()


def test_habilita_solo_las_apis_que_faltan(entorno_stub):
    resultado = _ejecutar_script(
        entorno_stub,
        {"FAKE_APIS_ENABLED": "sheets.googleapis.com,drive.googleapis.com"},
    )
    assert resultado.returncode == 0, resultado.stderr

    llamadas_enable = [
        linea for linea in _lineas_log(entorno_stub) if linea.startswith("services enable")
    ]
    apis_habilitadas_por_el_script = {linea.split()[2] for linea in llamadas_enable}

    assert apis_habilitadas_por_el_script == {
        "calendar-json.googleapis.com",
        "firestore.googleapis.com",
        "secretmanager.googleapis.com",
    }
    assert "ya habilitada: sheets.googleapis.com" in resultado.stdout
    assert "ya habilitada: drive.googleapis.com" in resultado.stdout


def test_no_reintenta_habilitar_si_todas_ya_estan(entorno_stub):
    todas = (
        "sheets.googleapis.com,drive.googleapis.com,calendar-json.googleapis.com,"
        "firestore.googleapis.com,secretmanager.googleapis.com"
    )
    resultado = _ejecutar_script(entorno_stub, {"FAKE_APIS_ENABLED": todas})
    assert resultado.returncode == 0, resultado.stderr

    llamadas_enable = [linea for linea in _lineas_log(entorno_stub) if linea.startswith("services enable")]
    assert llamadas_enable == []
    assert "Todas las APIs requeridas ya estaban habilitadas." in resultado.stdout


def test_no_recrea_service_account_si_ya_existe(entorno_stub):
    resultado = _ejecutar_script(entorno_stub, {"FAKE_SA_EXISTS": "true"})
    assert resultado.returncode == 0, resultado.stderr

    llamadas_create = [
        linea for linea in _lineas_log(entorno_stub) if linea.startswith("iam service-accounts create")
    ]
    assert llamadas_create == []
    assert "ya existe: agente-piezas@oasis-bot-arriendo.iam.gserviceaccount.com" in resultado.stdout


def test_crea_service_account_si_no_existe(entorno_stub):
    resultado = _ejecutar_script(entorno_stub, {"FAKE_SA_EXISTS": "false"})
    assert resultado.returncode == 0, resultado.stderr

    llamadas_create = [
        linea for linea in _lineas_log(entorno_stub) if linea.startswith("iam service-accounts create")
    ]
    assert len(llamadas_create) == 1
    assert "agente-piezas" in llamadas_create[0]


def test_no_genera_clave_si_el_secreto_ya_existe(entorno_stub):
    resultado = _ejecutar_script(
        entorno_stub,
        {"FAKE_SA_EXISTS": "true", "FAKE_SECRETS_EXISTING": "GOOGLE_SERVICE_ACCOUNT_KEY"},
    )
    assert resultado.returncode == 0, resultado.stderr

    llamadas_keys = [
        linea for linea in _lineas_log(entorno_stub) if linea.startswith("iam service-accounts keys create")
    ]
    llamadas_secret_create = [
        linea
        for linea in _lineas_log(entorno_stub)
        if linea.startswith("secrets create GOOGLE_SERVICE_ACCOUNT_KEY")
    ]
    assert llamadas_keys == []
    assert llamadas_secret_create == []
    assert "se omite generar una clave nueva" in resultado.stdout


def test_genera_clave_y_crea_secreto_si_no_existe(entorno_stub):
    resultado = _ejecutar_script(
        entorno_stub,
        {"FAKE_SA_EXISTS": "true", "FAKE_SECRETS_EXISTING": ""},
    )
    assert resultado.returncode == 0, resultado.stderr

    llamadas_keys = [
        linea for linea in _lineas_log(entorno_stub) if linea.startswith("iam service-accounts keys create")
    ]
    llamadas_secret_create = [
        linea
        for linea in _lineas_log(entorno_stub)
        if linea.startswith("secrets create GOOGLE_SERVICE_ACCOUNT_KEY")
    ]
    assert len(llamadas_keys) == 1
    assert len(llamadas_secret_create) == 1


def test_rota_clave_solo_si_se_fuerza(entorno_stub, tmp_path):
    resultado = subprocess.run(
        ["bash", str(RUTA_SCRIPT), "--forzar-rotacion-clave"],
        env={
            **entorno_stub["env"],
            "FAKE_SA_EXISTS": "true",
            "FAKE_SECRETS_EXISTING": "GOOGLE_SERVICE_ACCOUNT_KEY",
        },
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert resultado.returncode == 0, resultado.stderr

    llamadas_keys = [
        linea for linea in _lineas_log(entorno_stub) if linea.startswith("iam service-accounts keys create")
    ]
    llamadas_versions_add = [
        linea for linea in _lineas_log(entorno_stub) if linea.startswith("secrets versions add")
    ]
    assert len(llamadas_keys) == 1
    assert len(llamadas_versions_add) == 1


def test_informa_pero_no_crea_secretos_pendientes_externos(entorno_stub):
    resultado = _ejecutar_script(
        entorno_stub,
        {
            "FAKE_SA_EXISTS": "true",
            "FAKE_SECRETS_EXISTING": "GOOGLE_SERVICE_ACCOUNT_KEY,LLM_PROVIDER",
        },
    )
    assert resultado.returncode == 0, resultado.stderr

    llamadas_secret_create = [
        linea for linea in _lineas_log(entorno_stub) if linea.startswith("secrets create")
    ]
    # Ninguno de los secretos externos pendientes debe crearse
    # automáticamente (su valor no lo produce este script).
    for nombre in ("ANTHROPIC_API_KEY", "DEEPSEEK_API_KEY", "META_WA_TOKEN", "VERIFY_TOKEN"):
        assert not any(nombre in linea for linea in llamadas_secret_create)
        assert f"pendiente: {nombre}" in resultado.stdout

    assert "ya existe: LLM_PROVIDER" in resultado.stdout


def test_falla_con_mensaje_claro_si_gcloud_no_esta_instalado(tmp_path):
    carpeta_bin_vacia = tmp_path / "bin_vacio"
    carpeta_bin_vacia.mkdir()

    # PATH mínimo, sin el stub de gcloud ni ningún gcloud real.
    entorno_minimo = {
        "PATH": str(carpeta_bin_vacia),
    }
    if os.name != "nt":
        entorno_minimo["HOME"] = os.environ.get("HOME", "/tmp")

    resultado = subprocess.run(
        ["bash", str(RUTA_SCRIPT)],
        env=entorno_minimo,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert resultado.returncode == 1
    assert "gcloud" in resultado.stderr.lower()


def test_falla_si_no_hay_proyecto_determinable(entorno_stub):
    resultado = _ejecutar_script(entorno_stub, {"FAKE_PROJECT": ""})
    assert resultado.returncode == 1
    assert "proyecto" in resultado.stderr.lower()
