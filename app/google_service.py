"""Capa de acceso a Google Sheets/Calendar para el agente de WhatsApp.

Referencia: Docs/desarrollo_tecnico.md, Componente 3 ("Backend del
agente" en la tabla de §2) y §4.2 (caché de datos estáticos, robustez).
Implementa el acceso a datos de las tools descritas en §4.3, puntos 1-4:

    1. `consultar_disponibilidad(fecha_inicio, fecha_fin, modalidad)`
    2. `info_pieza(id_pieza)`
    3. `obtener_politicas_y_faq()`
    4. `crear_prereserva(id_pieza, fecha_inicio, fecha_fin, nombre,
        telefono, modalidad)`

Tarjeta F2.4 de Docs/TABLERO.md.

Esta es la capa de SERVICIO (acceso a las APIs de Google): no conoce nada
del LLM, del tool-calling ni del formato de mensajes de WhatsApp -- eso es
F2.5 (`llm_service.py`), que importará y llamará a `GoogleService`. Este
módulo tampoco valida ni filtra lo que sale hacia el cliente final (esa es
la responsabilidad de `security_guard.py`, F2.7); solo lee/escribe Google
Sheets y Google Calendar con fidelidad a lo que hay en ellos.

Credenciales: a diferencia de los scripts de aprovisionamiento en
`scripts/` (que usan el OAuth de la cuenta del negocio, §3.5), este módulo
corre en el backend en producción y usa la **service account** del
proyecto (§3.4), sin intervención humana. Ver `obtener_credenciales_service_account()`.

Caché: `Piezas`, `Politicas` y `FAQ` se leen con muy poca frecuencia de
cambio (las editan los dueños a mano) pero se consultan en cada mensaje de
WhatsApp -- se cachean en memoria con TTL ~5 min (§4.2) vía `CacheTTL`
(`app/cache.py`). `Reservas` NUNCA se cachea: se escribe y se debe
re-verificar en cada prereserva (condición de carrera, ver
`crear_prereserva`).
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Callable, Optional

from google.oauth2 import service_account
from googleapiclient.discovery import build

from app.cache import CacheTTL

# `scripts/` no es un paquete instalado (mismo criterio que
# tests/conftest.py): se agrega al sys.path para reutilizar el esquema de
# datos declarado en F1.1 (`esquema_sheets.py`), única fuente de verdad
# de las columnas de cada hoja -- evita duplicar el modelo de datos aquí.
_RUTA_SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(_RUTA_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_RUTA_SCRIPTS))

from esquema_sheets import ESQUEMA_HOJAS  # noqa: E402  (import tras ajustar sys.path)

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

# Scopes mínimos que necesita la service account en runtime: leer/escribir
# el spreadsheet y leer/escribir eventos de los calendarios de las piezas
# (§3.4). No incluye `drive` -- a diferencia de los scripts de
# aprovisionamiento, este módulo nunca crea ni comparte archivos.
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/calendar",
]

# TTL de caché para datos "estáticos" (§4.2): 5 minutos.
TTL_SEGUNDOS_CACHE_DEFECTO = 300

NOMBRE_HOJA_PIEZAS = "Piezas"
NOMBRE_HOJA_POLITICAS = "Politicas"
NOMBRE_HOJA_FAQ = "FAQ"
NOMBRE_HOJA_RESERVAS = "Reservas"
NOMBRE_HOJA_METRICAS_MODELOS = "Metricas_Modelos"

MODALIDADES_VALIDAS = ("diaria", "mensual")

# Canal fijo para las prereservas que crea el agente de WhatsApp (§3.2,
# columna `canal` de `Reservas`). Los canales de plataformas (airbnb,
# booking) los registra la sincronización iCal / los dueños, no esta tool.
CANAL_WHATSAPP = "whatsapp"

# Comisión por canal (§3.2: "Airbnb ~3%, Booking ~15%, directo 0%"), usada
# para calcular `monto_neto` en `Reservas`. Solo `whatsapp` es relevante
# para `crear_prereserva`, pero se deja el mapa completo por si otra
# tarjeta (ej. reportes financieros, F4.3) lo reutiliza.
COMISION_PCT_POR_CANAL = {
    "airbnb": 3,
    "booking": 15,
    "whatsapp": 0,
    "marketplace": 0,
    "yapo": 0,
}


# ---------------------------------------------------------------------------
# Errores
# ---------------------------------------------------------------------------
class ErrorGoogleService(RuntimeError):
    """Error genérico de esta capa (credenciales, validación, datos)."""


class CredencialesServiceAccountNoDisponiblesError(ErrorGoogleService):
    """No se encontró una forma válida de cargar la service account."""


class PiezaNoEncontradaError(ErrorGoogleService):
    """`id_pieza` no existe en la hoja `Piezas`."""


class RangoDeFechasInvalidoError(ErrorGoogleService):
    """`fecha_fin` no es posterior a `fecha_inicio`."""


class PiezaNoDisponibleError(ErrorGoogleService):
    """La pieza ya no está libre en el rango pedido (se detectó al
    re-verificar disponibilidad justo antes de crear la prereserva)."""


# ---------------------------------------------------------------------------
# Credenciales (service account, §3.4)
# ---------------------------------------------------------------------------
def obtener_credenciales_service_account() -> service_account.Credentials:
    """Carga las credenciales de la service account del backend (§3.4).

    En este entorno de desarrollo no hay Secret Manager real disponible,
    así que se soportan dos fuentes, en este orden:

      1. `GOOGLE_SERVICE_ACCOUNT_KEY_JSON`: el contenido JSON completo de
         la clave como variable de entorno. Es la forma en que Cloud Run
         monta un secreto de Secret Manager como env var (§4.2) -- en
         producción, el secreto `GOOGLE_SERVICE_ACCOUNT_KEY` creado por
         F1.3 (`setup_gcp.sh`) se monta así.
      2. `GOOGLE_APPLICATION_CREDENTIALS`: ruta a un archivo JSON local
         con la clave (convención estándar de las librerías de Google).
         Pensada para desarrollo local, sin tocar Secret Manager.

    No hardcodea ninguna credencial ni ruta por defecto (regla del
    proyecto): si ninguna de las dos variables está definida, falla con
    un mensaje explícito.
    """
    contenido_json = os.environ.get("GOOGLE_SERVICE_ACCOUNT_KEY_JSON")
    if contenido_json:
        try:
            info = json.loads(contenido_json)
        except json.JSONDecodeError as error:
            raise CredencialesServiceAccountNoDisponiblesError(
                "GOOGLE_SERVICE_ACCOUNT_KEY_JSON no contiene un JSON "
                "válido de clave de service account."
            ) from error
        return service_account.Credentials.from_service_account_info(
            info, scopes=SCOPES
        )

    ruta_archivo = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if ruta_archivo:
        return service_account.Credentials.from_service_account_file(
            ruta_archivo, scopes=SCOPES
        )

    raise CredencialesServiceAccountNoDisponiblesError(
        "No se encontraron credenciales de la service account. Define "
        "GOOGLE_SERVICE_ACCOUNT_KEY_JSON (contenido JSON de la clave, "
        "como la monta Cloud Run desde Secret Manager) o "
        "GOOGLE_APPLICATION_CREDENTIALS (ruta a un archivo JSON local, "
        "para desarrollo)."
    )


# ---------------------------------------------------------------------------
# Utilidades de fechas y tarifas
# ---------------------------------------------------------------------------
def _parsear_fecha(valor: "str | dt.date") -> dt.date:
    if isinstance(valor, dt.date):
        return valor
    return dt.date.fromisoformat(valor)


def _validar_rango_fechas(fecha_inicio: dt.date, fecha_fin: dt.date) -> None:
    # fecha_fin es EXCLUSIVA (§3.3 punto 3: eventos de día completo desde
    # la entrada hasta la salida, para no bloquear un día de más).
    if fecha_fin <= fecha_inicio:
        raise RangoDeFechasInvalidoError(
            "fecha_fin debe ser posterior a fecha_inicio (fecha_fin es "
            "exclusiva -- ver Docs/desarrollo_tecnico.md §3.3 punto 3)."
        )


def _validar_modalidad(modalidad: str) -> None:
    if modalidad not in MODALIDADES_VALIDAS:
        raise ErrorGoogleService(
            f"modalidad inválida: {modalidad!r}; usa uno de "
            f"{MODALIDADES_VALIDAS}."
        )


def _rfc3339_medianoche_utc(fecha: dt.date) -> str:
    return f"{fecha.isoformat()}T00:00:00Z"


def _a_entero(valor: "str | int | float | None") -> int:
    if valor in (None, ""):
        return 0
    return int(float(valor))


def rango_mensual_por_defecto(hoy: Optional[dt.date] = None) -> tuple[dt.date, dt.date]:
    """Rango (hoy, hoy+30) usado por la tool cuando se pregunta por
    disponibilidad "este mes" en modalidad mensual (§4.3 punto 1). Se deja
    como utilidad de conveniencia para quien orqueste la tool (F2.5); esta
    capa no decide sola cuándo usarlo."""
    hoy = hoy or dt.date.today()
    return hoy, hoy + dt.timedelta(days=30)


def _seleccionar_tarifa(
    pieza: dict[str, str], fecha_inicio: dt.date, fecha_fin: dt.date, modalidad: str
) -> int:
    """Tarifa a mostrar según `modalidad`, siguiendo §3.2/§4.3.

    - `mensual`: `tarifa_mes`.
    - `diaria`: `tarifa_finde` si el rango incluye una noche de viernes o
      sábado y la pieza tiene esa tarifa definida; si no, `tarifa_noche`.

    Nota de implementación (F2.4, caso borde no cubierto por el diseño
    original): `tarifa_temporada_alta` no se aplica todavía. El documento
    técnico (§3.2) dice "los meses de temporada alta se definen en
    Politicas", pero el esquema de `Politicas` (§3.2, `esquema_sheets.py`)
    no tiene un campo para esos meses -- es una decisión de negocio
    pendiente (qué meses son, cómo se listan), no una decisión de
    código. Se documenta este vacío en
    Docs/desarrollo_tecnico.md en vez de inventar un campo nuevo sin
    aprobación del PO. Mientras tanto, `consultar_disponibilidad` nunca
    devuelve `tarifa_temporada_alta`, solo `tarifa_noche`/`tarifa_finde`.
    """
    if modalidad == "mensual":
        return _a_entero(pieza.get("tarifa_mes"))

    noches = (fecha_fin - fecha_inicio).days
    incluye_finde = any(
        (fecha_inicio + dt.timedelta(days=offset)).weekday() in (4, 5)  # viernes, sábado
        for offset in range(noches)
    )
    if incluye_finde and pieza.get("tarifa_finde"):
        return _a_entero(pieza["tarifa_finde"])
    return _a_entero(pieza.get("tarifa_noche"))


# ---------------------------------------------------------------------------
# Servicio principal
# ---------------------------------------------------------------------------
class GoogleService:
    """Acceso a Sheets/Calendar para las tools del agente (§4.3, puntos 1-4).

    `sheets_service`/`calendar_service` son inyectables para pruebas (se
    les pasan dobles de prueba que replican la interfaz encadenada de
    `googleapiclient`, sin red ni credenciales reales). En producción se
    construyen solos a partir de la service account.
    """

    def __init__(
        self,
        spreadsheet_id: Optional[str] = None,
        credenciales: Optional[service_account.Credentials] = None,
        sheets_service=None,
        calendar_service=None,
        ttl_segundos_cache: float = TTL_SEGUNDOS_CACHE_DEFECTO,
        reloj: Callable[[], float] = time.monotonic,
    ) -> None:
        if sheets_service is None or calendar_service is None:
            credenciales = credenciales or obtener_credenciales_service_account()
        self._sheets = sheets_service or build("sheets", "v4", credentials=credenciales)
        self._calendar = calendar_service or build(
            "calendar", "v3", credentials=credenciales
        )
        self._spreadsheet_id = spreadsheet_id or self._resolver_spreadsheet_id()

        self._cache_piezas: CacheTTL[list[dict[str, str]]] = CacheTTL(
            ttl_segundos_cache, reloj
        )
        self._cache_politicas: CacheTTL[dict[str, str]] = CacheTTL(
            ttl_segundos_cache, reloj
        )
        self._cache_faq: CacheTTL[list[dict[str, str]]] = CacheTTL(
            ttl_segundos_cache, reloj
        )

    @staticmethod
    def _resolver_spreadsheet_id() -> str:
        spreadsheet_id = os.environ.get("GOOGLE_SPREADSHEET_ID")
        if not spreadsheet_id:
            raise ErrorGoogleService(
                "Falta el ID del spreadsheet 'BD - Arriendo de Piezas'. "
                "Pásalo explícitamente (GoogleService(spreadsheet_id=...)) "
                "o define la variable de entorno GOOGLE_SPREADSHEET_ID."
            )
        return spreadsheet_id

    # -- Lectura genérica de hojas -----------------------------------------
    def _leer_filas_hoja(self, nombre_hoja: str) -> list[list[str]]:
        respuesta = (
            self._sheets.spreadsheets()
            .values()
            .get(spreadsheetId=self._spreadsheet_id, range=f"'{nombre_hoja}'!A2:Z")
            .execute()
        )
        return respuesta.get("values", [])

    @staticmethod
    def _fila_a_diccionario(columnas: list[str], fila: list[str]) -> dict[str, str]:
        return {
            columna: (fila[indice] if indice < len(fila) else "")
            for indice, columna in enumerate(columnas)
        }

    # -- Piezas (cacheada) ---------------------------------------------------
    def _obtener_piezas(self) -> list[dict[str, str]]:
        piezas = self._cache_piezas.obtener()
        if piezas is not None:
            return piezas

        columnas = ESQUEMA_HOJAS[NOMBRE_HOJA_PIEZAS].columnas
        filas = self._leer_filas_hoja(NOMBRE_HOJA_PIEZAS)
        piezas = [
            self._fila_a_diccionario(columnas, fila)
            for fila in filas
            if fila and fila[0].strip()  # descarta filas vacías (huecos)
        ]
        self._cache_piezas.guardar(piezas)
        return piezas

    # -- Politicas (cacheada) -------------------------------------------------
    def _obtener_politicas(self) -> dict[str, str]:
        politicas = self._cache_politicas.obtener()
        if politicas is not None:
            return politicas

        filas = self._leer_filas_hoja(NOMBRE_HOJA_POLITICAS)
        politicas = {
            fila[0].strip(): (fila[1] if len(fila) > 1 else "")
            for fila in filas
            if fila and fila[0].strip()
        }
        self._cache_politicas.guardar(politicas)
        return politicas

    # -- FAQ (cacheada) ---------------------------------------------------------
    def _obtener_faq(self) -> list[dict[str, str]]:
        faq = self._cache_faq.obtener()
        if faq is not None:
            return faq

        columnas = ESQUEMA_HOJAS[NOMBRE_HOJA_FAQ].columnas
        filas = self._leer_filas_hoja(NOMBRE_HOJA_FAQ)
        faq = [
            self._fila_a_diccionario(columnas, fila)
            for fila in filas
            if fila and fila[0].strip()
        ]
        self._cache_faq.guardar(faq)
        return faq

    # -- Calendar: disponibilidad --------------------------------------------
    def _calendario_esta_libre(
        self, id_calendario: str, fecha_inicio: dt.date, fecha_fin: dt.date
    ) -> bool:
        """True si no hay ningún evento que se solape con [fecha_inicio,
        fecha_fin) en ese calendario. Usa `freebusy.query`, que ya
        devuelve los bloqueos recortados/intersectados con el rango
        pedido -- cualquier bloque en la respuesta implica solape,
        incluyendo el caso "rango que cruza una reserva existente"
        (§4.6, prueba obligatoria)."""
        cuerpo = {
            "timeMin": _rfc3339_medianoche_utc(fecha_inicio),
            "timeMax": _rfc3339_medianoche_utc(fecha_fin),
            "items": [{"id": id_calendario}],
        }
        respuesta = self._calendar.freebusy().query(body=cuerpo).execute()
        ocupados = respuesta.get("calendars", {}).get(id_calendario, {}).get(
            "busy", []
        )
        return not ocupados

    # -- Tool 1: consultar_disponibilidad ------------------------------------
    def consultar_disponibilidad(
        self,
        fecha_inicio: "str | dt.date",
        fecha_fin: "str | dt.date",
        modalidad: str,
    ) -> list[dict[str, object]]:
        """§4.3 punto 1. Piezas `activa` y libres en Calendar en el rango
        pedido, con la tarifa según `modalidad`."""
        fecha_inicio = _parsear_fecha(fecha_inicio)
        fecha_fin = _parsear_fecha(fecha_fin)
        _validar_rango_fechas(fecha_inicio, fecha_fin)
        _validar_modalidad(modalidad)

        disponibles: list[dict[str, object]] = []
        for pieza in self._obtener_piezas():
            if pieza.get("estado") != "activa":
                continue
            id_calendario = pieza.get("id_calendario")
            if not id_calendario:
                # Pieza activa pero sin calendario aprovisionado (F1.2
                # pendiente para esa fila) -- no se puede verificar
                # disponibilidad; se omite en vez de romper la consulta
                # completa por una fila mal cargada.
                continue
            if not self._calendario_esta_libre(id_calendario, fecha_inicio, fecha_fin):
                continue
            disponibles.append(
                {
                    "id_pieza": pieza.get("id_pieza"),
                    "nombre": pieza.get("nombre"),
                    "capacidad": pieza.get("capacidad"),
                    "tipo_cama": pieza.get("tipo_cama"),
                    "modalidad": modalidad,
                    "tarifa": _seleccionar_tarifa(
                        pieza, fecha_inicio, fecha_fin, modalidad
                    ),
                }
            )
        return disponibles

    # -- Tool 2: info_pieza ---------------------------------------------------
    def info_pieza(self, id_pieza: str) -> dict[str, str]:
        """§4.3 punto 2. Ficha completa de una pieza (incluye
        `link_fotos`). No filtra por `estado`: una pieza en mantención
        también tiene ficha (útil, ej. para el agente administrador)."""
        for pieza in self._obtener_piezas():
            if pieza.get("id_pieza") == id_pieza:
                return pieza
        raise PiezaNoEncontradaError(
            f"No existe la pieza '{id_pieza}' en la hoja 'Piezas'."
        )

    # -- Tool 3: obtener_politicas_y_faq --------------------------------------
    def obtener_politicas_y_faq(self) -> dict[str, object]:
        """§4.3 punto 3. Se cargan íntegras (son pocos datos, sin
        búsqueda vectorial)."""
        return {
            "politicas": self._obtener_politicas(),
            "faq": self._obtener_faq(),
        }

    # -- Calendar: escritura de evento ----------------------------------------
    def _crear_evento_prereserva(
        self, id_calendario: str, nombre: str, fecha_inicio: dt.date, fecha_fin: dt.date
    ) -> dict[str, object]:
        cuerpo = {
            "summary": f"PRERESERVA - {nombre}",
            # Evento de día completo; fecha_fin exclusiva, igual que la
            # convención de §3.3 punto 3.
            "start": {"date": fecha_inicio.isoformat()},
            "end": {"date": fecha_fin.isoformat()},
        }
        return (
            self._calendar.events()
            .insert(calendarId=id_calendario, body=cuerpo)
            .execute()
        )

    # -- Sheets: escritura genérica de fila -----------------------------------
    def _agregar_fila(self, nombre_hoja: str, fila: list[str]) -> None:
        """Agrega `fila` al final de `nombre_hoja` (`values().append`, mismo
        patrón para cualquier hoja de escritura -- `Reservas`,
        `Metricas_Modelos`, etc.). Antes de F2.11 esto solo existía
        hardcodeado para `Reservas` (`_agregar_fila_reservas`); se
        generalizó para reutilizarlo en `registrar_metrica_modelo`."""
        self._sheets.spreadsheets().values().append(
            spreadsheetId=self._spreadsheet_id,
            range=f"'{nombre_hoja}'!A1",
            valueInputOption="RAW",
            insertDataOption="INSERT_ROWS",
            body={"values": [fila]},
        ).execute()

    # -- Tool 4: crear_prereserva ----------------------------------------------
    def crear_prereserva(
        self,
        id_pieza: str,
        fecha_inicio: "str | dt.date",
        fecha_fin: "str | dt.date",
        nombre: str,
        telefono: str,
        modalidad: str,
        notificar_callback: Optional[Callable[[dict[str, object]], None]] = None,
    ) -> dict[str, object]:
        """§4.3 punto 4.

        Re-verifica disponibilidad justo antes de escribir (evita la
        condición de carrera con otra prereserva concurrente para la
        misma pieza/fechas), crea el evento `PRERESERVA - {nombre}` en el
        calendario de la pieza y agrega la fila en `Reservas` con
        `estado = prereserva`.

        Fuera de alcance de esta tarjeta (F2.4) -- ver §4.3 punto 4 del
        documento técnico:

          - Notificar a los dueños por WhatsApp con los datos y el monto:
            depende de F2.2 (webhook/envío de mensajes), que no existe
            todavía.
          - Actualizar `Leads` (`estado = prereservo`) y crear/actualizar
            `Clientes`: es Fase 4 (F4.1/F4.2).

        Punto de extensión: `notificar_callback`, si se entrega, se
        invoca al final con el dict de la prereserva creada. Así, cuando
        F2.2/F4.1/F4.2 existan, el llamador (F2.5, `llm_service.py`)
        puede pasar una función que notifique/registre sin que esta capa
        de servicio tenga que conocer WhatsApp ni el CRM.
        """
        fecha_inicio = _parsear_fecha(fecha_inicio)
        fecha_fin = _parsear_fecha(fecha_fin)
        _validar_rango_fechas(fecha_inicio, fecha_fin)
        _validar_modalidad(modalidad)

        pieza = self.info_pieza(id_pieza)
        if pieza.get("estado") != "activa":
            raise ErrorGoogleService(
                f"La pieza '{id_pieza}' no está activa (estado="
                f"{pieza.get('estado')!r}); no se puede crear una prereserva."
            )
        id_calendario = pieza.get("id_calendario")
        if not id_calendario:
            raise ErrorGoogleService(
                f"La pieza '{id_pieza}' no tiene id_calendario asignado "
                "(pendiente de F1.2 para esa fila)."
            )

        # Re-verificación de disponibilidad (condición de carrera): la
        # consulta que mostró la pieza libre pudo haber ocurrido varios
        # mensajes antes; se vuelve a comprobar contra Calendar en tiempo
        # real justo antes de escribir nada.
        if not self._calendario_esta_libre(id_calendario, fecha_inicio, fecha_fin):
            raise PiezaNoDisponibleError(
                f"La pieza '{id_pieza}' ya no está disponible para "
                f"{fecha_inicio.isoformat()}–{fecha_fin.isoformat()} "
                "(reservada por otra prereserva/evento concurrente)."
            )

        evento = self._crear_evento_prereserva(id_calendario, nombre, fecha_inicio, fecha_fin)

        tarifa = _seleccionar_tarifa(pieza, fecha_inicio, fecha_fin, modalidad)
        if modalidad == "mensual":
            monto = tarifa
        else:
            noches = (fecha_fin - fecha_inicio).days
            monto = tarifa * noches

        comision_pct = COMISION_PCT_POR_CANAL.get(CANAL_WHATSAPP, 0)
        monto_neto = round(monto * (1 - comision_pct / 100))

        id_reserva = str(uuid.uuid4())
        fila = [
            id_reserva,
            id_pieza,
            nombre,
            telefono,
            CANAL_WHATSAPP,
            fecha_inicio.isoformat(),
            fecha_fin.isoformat(),
            str(monto),
            str(comision_pct),
            str(monto_neto),
            "",  # pagado_hasta: no aplica todavía a una prereserva recién creada
            "prereserva",
            "",
        ]
        self._agregar_fila(NOMBRE_HOJA_RESERVAS, fila)

        prereserva = {
            "id_reserva": id_reserva,
            "id_pieza": id_pieza,
            "nombre": nombre,
            "telefono": telefono,
            "fecha_inicio": fecha_inicio.isoformat(),
            "fecha_fin": fecha_fin.isoformat(),
            "modalidad": modalidad,
            "monto": monto,
            "monto_neto": monto_neto,
            "comision_pct": comision_pct,
            "evento_calendario_id": evento.get("id"),
        }

        if notificar_callback is not None:
            notificar_callback(prereserva)

        return prereserva

    # -- Metricas_Modelos (F2.11) ---------------------------------------------
    def registrar_metrica_modelo(
        self,
        fecha: "str | dt.datetime",
        telefono: str,
        modelo_usado: str,
        latencia_segundos: float,
        tokens_entrada: int,
        tokens_salida: int,
        costo_usd: float,
        notas: str = "",
    ) -> None:
        """Agrega una fila a `Metricas_Modelos` (§3.2: `fecha | telefono |
        modelo_usado | latencia_segundos | tokens_entrada | tokens_salida |
        costo_usd | notas`), telemetría del LLM para el plan de pruebas A/B
        (§4.5).

        Tarjeta F2.11 -- cierra el pendiente `TODO(Metricas_Modelos)`
        dejado explícitamente en `app/copiloto_ab.py` (F2.8) y
        `app/modo_autonomo.py` (F2.9): `RespuestaComparativa` y
        `ResultadoAutonomo.resultado_llm` ya traían todos estos campos,
        solo faltaba este método de escritura. No cachea (igual que
        `Reservas`): es una hoja de solo-escritura desde el punto de vista
        del agente, cada fila es un evento de telemetría independiente.

        `fecha` acepta un `datetime` (se serializa con `.isoformat()`) o un
        `str` ya formateado, para no forzar al llamador a convertir."""
        fecha_str = fecha.isoformat() if isinstance(fecha, dt.datetime) else str(fecha)
        fila = [
            fecha_str,
            telefono,
            modelo_usado,
            str(latencia_segundos),
            str(tokens_entrada),
            str(tokens_salida),
            str(costo_usd),
            notas,
        ]
        self._agregar_fila(NOMBRE_HOJA_METRICAS_MODELOS, fila)

    def obtener_metricas_modelos(self) -> list[dict[str, str]]:
        """Lee todas las filas de `Metricas_Modelos` como lista de dicts
        (mismo patrón que `_obtener_piezas`/`_obtener_faq`, pero SIN caché
        TTL: a diferencia de Piezas/Politicas/FAQ, esta hoja crece con cada
        conversación y su consumo previsto (F5.12, panel "Gasto LLM por
        modelo" del dashboard) necesita datos frescos, no una lectura
        potencialmente desactualizada hasta 5 min)."""
        columnas = ESQUEMA_HOJAS[NOMBRE_HOJA_METRICAS_MODELOS].columnas
        filas = self._leer_filas_hoja(NOMBRE_HOJA_METRICAS_MODELOS)
        return [
            self._fila_a_diccionario(columnas, fila)
            for fila in filas
            if fila and fila[0].strip()
        ]
