#!/usr/bin/env bash
# Aprovisiona la infraestructura base en Google Cloud del backend del agente.
#
# Referencia: Docs/desarrollo_tecnico.md §3.4 (acceso programático /
# service account) y §3.5 (aprovisionamiento automatizado). Tarjeta F1.3
# de Docs/TABLERO.md.
#
# Qué hace (idempotente: verifica existencia antes de crear -- se puede
# volver a ejecutar sin duplicar ni romper nada):
#   1. Habilita las APIs necesarias en el proyecto: Sheets, Drive,
#      Calendar, Firestore y Secret Manager.
#   2. Crea la service account del backend (por defecto
#      `agente-piezas@<proyecto>.iam.gserviceaccount.com`) si no existe.
#   3. Genera una clave JSON de esa service account y la sube como
#      secreto a Secret Manager (nunca queda en el repo ni en disco al
#      terminar). Si el secreto ya existe, NO genera una clave nueva
#      (evita acumular claves sin necesidad); para rotarla, usa
#      --forzar-rotacion-clave.
#   4. Deja documentado (y verifica el estado de) los secretos que
#      montará el backend en Cloud Run (§4.2): ANTHROPIC_API_KEY,
#      DEEPSEEK_API_KEY, META_WA_TOKEN, VERIFY_TOKEN, LLM_PROVIDER. Estos
#      valores dependen de credenciales que el PO obtiene por fuera de
#      GCP (F1.0/F2.1), así que el script solo informa cómo cargarlos
#      cuando estén disponibles -- no crea secretos vacíos (un secreto
#      sin versión no se puede montar en Cloud Run).
#
# Requisito previo (responsabilidad del PO, tarjeta F1.0):
#   - Proyecto de Google Cloud creado, con facturación habilitada.
#   - `gcloud auth login` ya ejecutado en esta máquina, con permisos de
#     Editor (o superior) sobre el proyecto.
#
# Ejecución:
#   ./scripts/setup_gcp.sh
#   ./scripts/setup_gcp.sh --proyecto oasis-bot-arriendo
#   GOOGLE_CLOUD_PROJECT=oasis-bot-arriendo ./scripts/setup_gcp.sh
#
#   El script usa el proyecto activo de gcloud (`gcloud config get-value
#   project`) si no se entrega --proyecto ni GOOGLE_CLOUD_PROJECT.
#
# Resultado esperado (validación en vivo, responsabilidad del PO):
#   - Las 5 APIs quedan "ENABLED" (verificar con
#     `gcloud services list --enabled --project oasis-bot-arriendo`).
#   - Existe la service account
#     `agente-piezas@oasis-bot-arriendo.iam.gserviceaccount.com`
#     (verificar con `gcloud iam service-accounts list`).
#   - Existe el secreto `GOOGLE_SERVICE_ACCOUNT_KEY` en Secret Manager con
#     al menos 1 versión (verificar con
#     `gcloud secrets versions list GOOGLE_SERVICE_ACCOUNT_KEY`).
#   - Al re-ejecutar el script, ningún paso se repite (todo imprime
#     "ya existe" / "se omite") -- así se valida la idempotencia.
#   - Después de correr este script, ejecutar
#     `python scripts/setup_sheets.py --service-account <email impreso>`
#     para completar el compartido del Sheets con la service account
#     (pendiente dejado por F1.1).

set -euo pipefail

# ---------------------------------------------------------------------------
# Configuración
# ---------------------------------------------------------------------------
NOMBRE_SERVICE_ACCOUNT="agente-piezas"
DESCRIPCION_SERVICE_ACCOUNT="Service account del backend de Oasis Bot (lee/escribe Sheets y Calendar en runtime, ver Docs/desarrollo_tecnico.md §3.4)"
SECRETO_CLAVE_SA="GOOGLE_SERVICE_ACCOUNT_KEY"

# APIs requeridas (§3.5). Drive y Sheets ya se habilitaron manualmente en
# F1.1, pero se incluyen igual: el paso es idempotente y así el script
# sirve también para un proyecto nuevo desde cero.
APIS_REQUERIDAS=(
  "sheets.googleapis.com"
  "drive.googleapis.com"
  "calendar-json.googleapis.com"
  "firestore.googleapis.com"
  "secretmanager.googleapis.com"
)

# Secretos que montará el backend en Cloud Run (§4.2) y que NO crea este
# script porque su valor depende de credenciales externas a GCP (F1.0,
# F2.1). Se listan aquí para que el script informe su estado y el comando
# exacto para cargarlos cuando el PO los tenga.
SECRETOS_PENDIENTES_EXTERNOS=(
  "ANTHROPIC_API_KEY"
  "DEEPSEEK_API_KEY"
  "META_WA_TOKEN"
  "VERIFY_TOKEN"
  "LLM_PROVIDER"
)

FORZAR_ROTACION_CLAVE="false"
PROYECTO="${GOOGLE_CLOUD_PROJECT:-}"

# Ruta de la clave temporal (global, no "local" de función): se necesita
# en un único trap EXIT de limpieza a nivel de script -- un trap RETURN
# declarado dentro de una función bash NO se limita a esa función, sigue
# activo para los "return" de las funciones siguientes, lo que causaría
# un error de "variable sin asignar" bajo `set -u`.
ARCHIVO_CLAVE_TEMPORAL=""
limpiar_clave_temporal() {
  if [[ -n "$ARCHIVO_CLAVE_TEMPORAL" && -f "$ARCHIVO_CLAVE_TEMPORAL" ]]; then
    rm -f "$ARCHIVO_CLAVE_TEMPORAL"
  fi
}
trap limpiar_clave_temporal EXIT

# ---------------------------------------------------------------------------
# Utilidades de mensajes (mismo estilo que scripts/*.py: prefijo claro,
# errores a stderr)
# ---------------------------------------------------------------------------
log_info() { printf '%s\n' "$*"; }
log_error() { printf 'ERROR: %s\n' "$*" >&2; }

# ---------------------------------------------------------------------------
# Argumentos
# ---------------------------------------------------------------------------
mostrar_ayuda() {
  cat <<'EOF'
Uso: scripts/setup_gcp.sh [--proyecto ID_PROYECTO] [--forzar-rotacion-clave]

  --proyecto ID_PROYECTO       Proyecto de GCP a usar (si no se entrega, se
                                usa GOOGLE_CLOUD_PROJECT o el proyecto activo
                                de gcloud).
  --forzar-rotacion-clave       Genera y sube una clave nueva de la service
                                account aunque el secreto ya exista (crea una
                                nueva versión del secreto). Por defecto el
                                script NO rota una clave existente.
  -h, --help                    Muestra esta ayuda.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --proyecto)
      PROYECTO="$2"
      shift 2
      ;;
    --forzar-rotacion-clave)
      FORZAR_ROTACION_CLAVE="true"
      shift
      ;;
    -h|--help)
      mostrar_ayuda
      exit 0
      ;;
    *)
      log_error "Argumento desconocido: $1"
      mostrar_ayuda
      exit 1
      ;;
  esac
done

# ---------------------------------------------------------------------------
# Prerrequisitos
# ---------------------------------------------------------------------------
verificar_prerequisitos() {
  if ! command -v gcloud >/dev/null 2>&1; then
    log_error "No se encontró 'gcloud' en el PATH. Instala Google Cloud SDK y ejecuta 'gcloud auth login' (tarjeta F1.0, responsabilidad del PO)."
    exit 1
  fi

  if [[ -z "$PROYECTO" ]]; then
    PROYECTO="$(gcloud config get-value project 2>/dev/null || true)"
  fi

  if [[ -z "$PROYECTO" || "$PROYECTO" == "(unset)" ]]; then
    log_error "No se pudo determinar el proyecto de GCP. Usa --proyecto ID_PROYECTO, define GOOGLE_CLOUD_PROJECT, o corre 'gcloud config set project ID_PROYECTO'."
    exit 1
  fi

  log_info "Proyecto GCP: ${PROYECTO}"
}

# ---------------------------------------------------------------------------
# Paso 1: habilitar APIs (idempotente -- se consulta una sola vez la lista
# de APIs ya habilitadas para no repetir llamadas innecesarias)
# ---------------------------------------------------------------------------
habilitar_apis() {
  log_info ""
  log_info "== Paso 1/4: habilitando APIs requeridas =="

  local apis_habilitadas
  apis_habilitadas="$(gcloud services list --enabled --project "$PROYECTO" --format='value(config.name)' 2>/dev/null || true)"

  local faltantes=()
  local api
  for api in "${APIS_REQUERIDAS[@]}"; do
    if grep -qx "$api" <<<"$apis_habilitadas"; then
      log_info "  ya habilitada: ${api}"
    else
      faltantes+=("$api")
    fi
  done

  if [[ ${#faltantes[@]} -eq 0 ]]; then
    log_info "Todas las APIs requeridas ya estaban habilitadas."
    return 0
  fi

  for api in "${faltantes[@]}"; do
    log_info "  habilitando: ${api}"
    gcloud services enable "$api" --project "$PROYECTO"
  done
  log_info "APIs habilitadas correctamente."
}

# ---------------------------------------------------------------------------
# Paso 2: crear la service account (idempotente)
# ---------------------------------------------------------------------------
CORREO_SERVICE_ACCOUNT=""

crear_service_account() {
  log_info ""
  log_info "== Paso 2/4: service account del backend =="

  CORREO_SERVICE_ACCOUNT="${NOMBRE_SERVICE_ACCOUNT}@${PROYECTO}.iam.gserviceaccount.com"

  if gcloud iam service-accounts describe "$CORREO_SERVICE_ACCOUNT" --project "$PROYECTO" >/dev/null 2>&1; then
    log_info "La service account ya existe: ${CORREO_SERVICE_ACCOUNT}"
    return 0
  fi

  log_info "Creando service account: ${CORREO_SERVICE_ACCOUNT}"
  gcloud iam service-accounts create "$NOMBRE_SERVICE_ACCOUNT" \
    --project "$PROYECTO" \
    --display-name "Agente Piezas (Oasis Bot)" \
    --description "$DESCRIPCION_SERVICE_ACCOUNT"
  log_info "Service account creada: ${CORREO_SERVICE_ACCOUNT}"
}

# ---------------------------------------------------------------------------
# Paso 3: generar clave JSON y subirla a Secret Manager (idempotente: si el
# secreto ya existe no se genera una clave nueva, salvo
# --forzar-rotacion-clave)
# ---------------------------------------------------------------------------
gestionar_clave_service_account() {
  log_info ""
  log_info "== Paso 3/4: clave de la service account en Secret Manager =="

  local secreto_existe="false"
  if gcloud secrets describe "$SECRETO_CLAVE_SA" --project "$PROYECTO" >/dev/null 2>&1; then
    secreto_existe="true"
  fi

  if [[ "$secreto_existe" == "true" && "$FORZAR_ROTACION_CLAVE" != "true" ]]; then
    log_info "El secreto '${SECRETO_CLAVE_SA}' ya existe; se omite generar una clave nueva (usa --forzar-rotacion-clave para rotarla)."
    return 0
  fi

  ARCHIVO_CLAVE_TEMPORAL="$(mktemp "${TMPDIR:-/tmp}/agente-piezas-key-XXXXXX.json")"
  # Nunca debe quedar en disco al terminar (ni en el repo): la limpieza la
  # hace el trap EXIT global (ver arriba), cubre también salidas por error.

  log_info "Generando clave JSON nueva para ${CORREO_SERVICE_ACCOUNT}..."
  gcloud iam service-accounts keys create "$ARCHIVO_CLAVE_TEMPORAL" \
    --iam-account "$CORREO_SERVICE_ACCOUNT" \
    --project "$PROYECTO"

  if [[ "$secreto_existe" == "true" ]]; then
    log_info "Subiendo nueva versión al secreto existente '${SECRETO_CLAVE_SA}'..."
    gcloud secrets versions add "$SECRETO_CLAVE_SA" \
      --project "$PROYECTO" \
      --data-file "$ARCHIVO_CLAVE_TEMPORAL"
  else
    log_info "Creando secreto '${SECRETO_CLAVE_SA}' en Secret Manager..."
    gcloud secrets create "$SECRETO_CLAVE_SA" \
      --project "$PROYECTO" \
      --replication-policy automatic \
      --data-file "$ARCHIVO_CLAVE_TEMPORAL"
  fi

  rm -f "$ARCHIVO_CLAVE_TEMPORAL"
  ARCHIVO_CLAVE_TEMPORAL=""
  log_info "Clave de la service account guardada en Secret Manager como '${SECRETO_CLAVE_SA}' (no queda copia en disco ni en el repo)."
}

# ---------------------------------------------------------------------------
# Paso 4: informar el estado de los secretos que dependen de credenciales
# externas (Anthropic, DeepSeek, Meta, VERIFY_TOKEN, LLM_PROVIDER) -- no se
# crean automáticamente porque su valor no lo produce este script.
# ---------------------------------------------------------------------------
informar_secretos_pendientes() {
  log_info ""
  log_info "== Paso 4/4: secretos de API keys / tokens (§4.2) =="

  local nombre
  for nombre in "${SECRETOS_PENDIENTES_EXTERNOS[@]}"; do
    if gcloud secrets describe "$nombre" --project "$PROYECTO" >/dev/null 2>&1; then
      log_info "  ya existe: ${nombre}"
    else
      log_info "  pendiente: ${nombre} -- para cargarlo cuando tengas el valor:"
      log_info "      printf '%s' \"<VALOR>\" | gcloud secrets create ${nombre} --project ${PROYECTO} --replication-policy automatic --data-file -"
    fi
  done
}

# ---------------------------------------------------------------------------
# Orquestación
# ---------------------------------------------------------------------------
main() {
  verificar_prerequisitos
  habilitar_apis
  crear_service_account
  gestionar_clave_service_account
  informar_secretos_pendientes

  log_info ""
  log_info "Listo. Infraestructura base de GCP aprovisionada (proyecto: ${PROYECTO})."
  log_info "Service account del backend: ${CORREO_SERVICE_ACCOUNT}"
  log_info ""
  log_info "Pendiente manual:"
  log_info "  1. Compartir el Sheets con la service account (si F1.1 aún no lo hizo):"
  log_info "       python scripts/setup_sheets.py --service-account ${CORREO_SERVICE_ACCOUNT}"
  log_info "  2. Cuando F1.2 (setup_calendars.py) cree los calendarios, compartirlos con"
  log_info "     la misma service account (permiso 'Realizar cambios en eventos')."
  log_info "  3. Cargar los secretos pendientes listados arriba en cuanto existan sus"
  log_info "     valores (API keys de LLM, token de Meta -- F2.1/F2.3)."
}

main "$@"
