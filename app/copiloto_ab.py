"""Modo Copiloto A/B -- Docs/desarrollo_tecnico.md §4.5 ("Plan de rollout
del agente", "Semana 1-2 (modo copiloto y comparativa A/B)").

Tarjeta F2.8 de Docs/TABLERO.md. Cola A, dependencias F2.6 (Cola A) y F2.7
(Cola B), ambas ✅ Hecho.

Cita literal del diseño (§4.5): "el agente no responde al cliente. Ante
cada consulta, genera en paralelo las respuestas usando Claude Sonnet 5,
Claude Haiku 4.5 y DeepSeek-V3, registrando latencia, tokens y costo.
Envía las tres opciones sugeridas al WhatsApp del administrador inicial
para evaluar tono, precisión y latencia."

Este módulo implementa exactamente eso, apoyándose en piezas ya existentes:

- `app/llm_service.py` (F2.5/F2.6/F2.8): `crear_proveedor_llm()` para
  instanciar cada proveedor, `EjecutorTools` (con `simular_prereserva=True`,
  ver más abajo) y `AgenteLLM.procesar_mensaje_detallado()` (F2.8) para
  obtener texto + telemetría (modelo, tokens, costo, latencia) de cada
  respuesta.
- `app/google_service.py` (F2.4): `GoogleService`, fuente de datos real
  compartida por los 3 agentes (las tools de lectura -- disponibilidad,
  info de pieza, políticas/FAQ -- son idempotentes y se cachean con TTL
  ~5 min, así que invocarlas 3 veces por mensaje no es un problema).

Decisión de diseño (caso borde no cubierto explícitamente por el documento
técnico): las 3 respuestas comparativas se generan a partir de la MISMA
conversación, por lo que si el LLM decide invocar `crear_prereserva`,
ejecutarla de verdad tres veces crearía 3 eventos de Calendar y 3 filas
duplicadas en `Reservas` para una sola consulta del cliente -- inaceptable,
incluso en modo Copiloto (donde nada se confirma sin revisión humana, pero
`crear_prereserva` ya escribe una fila real con `estado = prereserva`). Por
eso los 3 `EjecutorTools` de este módulo se construyen con
`simular_prereserva=True` (ver `app/llm_service.py`, F2.8): la comparativa
evalúa tono/precisión/latencia de la RESPUESTA, no ejecuta escrituras
reales. Cuando F2.9 (modo autónomo supervisado) reemplace la comparativa
por un único modelo respondiendo de verdad, ese modelo deberá usar
`EjecutorTools` sin `simular_prereserva` (comportamiento por defecto).

TODO(F2.2): "el WhatsApp del administrador inicial" (§4.5) todavía no
existe -- el webhook/envío de mensajes de WhatsApp Cloud API es F2.2
(Cola B), bloqueada por pasos manuales del PO (cuenta Meta for
Developers). Mientras tanto, `notificar_callback` (mismo patrón que
`GoogleService.crear_prereserva` y `EjecutorTools.escalar_a_humano`) es el
punto de extensión inyectable: por defecto registra la comparación con
`logging` (visible en Cloud Run/consola); cuando F2.2 exista, se pasa un
callback que arme y envíe el mensaje real de WhatsApp al admin en vez de
(o además de) loguear.

Metricas_Modelos (F2.11, cierra el TODO que dejó esta tarjeta): `GoogleService.
registrar_metrica_modelo(...)` (`app/google_service.py`) ya existe. Este
módulo agrega `registrar_metricas_en_sheets()` (escribe una fila por cada
`RespuestaComparativa` de una `ComparacionCopilotoAB`) y
`notificar_con_metricas()` (compone esa escritura con cualquier
`notificar_callback`, por defecto `notificar_por_log`), para que quien
construya `ModoCopilotoAB` pueda optar por persistir la telemetría real sin
tocar la clase. NO se activa por defecto en `ModoCopilotoAB` (que sigue
usando `notificar_por_log` solo) para no introducir escrituras a Sheets en
el comportamiento ya probado de F2.8 -- queda como wiring explícito para
quien conecte el flujo real (F2.2).
"""

from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from app.google_service import GoogleService
from app.llm_service import (
    AgenteLLM,
    ConfiguracionAgente,
    ContadorGastoDiario,
    EjecutorTools,
    ProveedorLLM,
    crear_proveedor_llm,
)

logger = logging.getLogger("oasis_bot.copiloto_ab")

# Los 3 proveedores/modelos de la comparativa (§4.5, cita literal: "Claude
# Sonnet 5, Claude Haiku 4.5 y DeepSeek-V3"). `clave` es un identificador
# interno estable (para logs/telemetría); `nombre_proveedor` es el que
# entiende `crear_proveedor_llm` (§4.2, "o un nombre explícito, pensado
# para que F2.8 instancie los 3 proveedores en paralelo sin depender de la
# env var"); `modelo` sobreescribe el default de ese proveedor concreto
# (necesario para distinguir Sonnet de Haiku, que comparten el mismo
# proveedor "anthropic", mismo SDK, distinto `modelo` -- ver
# `ProveedorAnthropic` en `app/llm_service.py`).
MODELOS_COMPARATIVA_AB: tuple[tuple[str, str, str], ...] = (
    ("claude_sonnet_5", "anthropic", "claude-sonnet-5"),
    ("claude_haiku_4_5", "anthropic", "claude-haiku-4-5-20251001"),
    ("deepseek_v3", "deepseek", "deepseek-chat"),
)


# ---------------------------------------------------------------------------
# Resultado de la comparación
# ---------------------------------------------------------------------------
@dataclass
class RespuestaComparativa:
    """Una de las 3 respuestas generadas para la comparativa A/B (§4.5).
    Los campos de telemetría corresponden 1:1 a las columnas de la hoja
    `Metricas_Modelos` (§3.2) que todavía no tiene escritura implementada
    (ver TODO del módulo)."""

    clave_modelo: str
    proveedor: str
    modelo: str
    texto: str
    latencia_segundos: float
    tokens_entrada: int
    tokens_salida: int
    tokens_cache_creacion: int
    tokens_cache_lectura: int
    costo_usd: float
    # `None` si la invocación a ese proveedor terminó con normalidad; si
    # el proveedor específico falló (ej. API key inválida, red caída),
    # `AgenteLLM.procesar_mensaje_detallado` ya captura la excepción y
    # devuelve el mensaje fijo `RESPUESTA_ERROR_LLM` -- este campo permite
    # distinguir esa situación en logs/telemetría sin tener que parsear el
    # texto de respuesta.
    error: Optional[str] = None


@dataclass
class ComparacionCopilotoAB:
    """Las 3 respuestas generadas para un mismo mensaje de cliente, listas
    para enviar al WhatsApp del administrador (§4.5) -- hoy, mientras F2.2
    no existe, para loguear/registrar vía `notificar_callback`."""

    telefono: str
    mensaje_usuario: str
    fecha: dt.datetime
    respuestas: list[RespuestaComparativa] = field(default_factory=list)

    def resumen_texto(self) -> str:
        """Texto plano legible de las 3 respuestas, pensado como valor por
        defecto de lo que se enviaría al WhatsApp del admin (§4.5) cuando
        F2.2 exista, y como lo que hoy se registra en el log por defecto."""
        lineas = [
            f"Comparativa A/B -- {self.telefono} -- {self.fecha.isoformat()}",
            f"Mensaje del cliente: {self.mensaje_usuario!r}",
        ]
        for respuesta in self.respuestas:
            lineas.append(
                f"[{respuesta.clave_modelo}] ({respuesta.modelo}, "
                f"{respuesta.latencia_segundos:.2f}s, "
                f"{respuesta.tokens_entrada}+{respuesta.tokens_salida} tok, "
                f"${respuesta.costo_usd:.4f} USD"
                + (f", error={respuesta.error}" if respuesta.error else "")
                + f"): {respuesta.texto}"
            )
        return "\n".join(lineas)


# ---------------------------------------------------------------------------
# Notificación por defecto (logging) -- TODO(F2.2)
# ---------------------------------------------------------------------------
def notificar_por_log(comparacion: ComparacionCopilotoAB) -> None:
    """Callback por defecto de `ModoCopilotoAB`: registra la comparación
    completa con `logging` (visible en consola local y en los logs de
    Cloud Run). Reemplaza, temporalmente, el envío real al WhatsApp del
    administrador (§4.5) mientras F2.2 (webhook/envío de WhatsApp Cloud
    API) siga en Backlog -- ver `TODO(F2.2)` en el docstring del módulo."""
    logger.info(comparacion.resumen_texto())


# ---------------------------------------------------------------------------
# Persistencia en Metricas_Modelos (F2.11)
# ---------------------------------------------------------------------------
def registrar_metricas_en_sheets(
    google_service: GoogleService, comparacion: ComparacionCopilotoAB
) -> None:
    """Escribe una fila en `Metricas_Modelos` por cada una de las 3
    `RespuestaComparativa` de `comparacion`, vía `GoogleService.
    registrar_metrica_modelo` (F2.11). Las respuestas con `error` (fallo de
    ese proveedor específico, ver `RespuestaComparativa.error`) también se
    registran -- con `modelo_usado` vacío y el error en `notas` -- para no
    perder evidencia de que ese modelo falló en esa comparación."""
    for respuesta in comparacion.respuestas:
        notas = f"modo=copiloto_ab clave={respuesta.clave_modelo}"
        if respuesta.error:
            notas += f" error={respuesta.error}"
        google_service.registrar_metrica_modelo(
            fecha=comparacion.fecha,
            telefono=comparacion.telefono,
            modelo_usado=respuesta.modelo,
            latencia_segundos=respuesta.latencia_segundos,
            tokens_entrada=respuesta.tokens_entrada,
            tokens_salida=respuesta.tokens_salida,
            costo_usd=respuesta.costo_usd,
            notas=notas,
        )


def notificar_con_metricas(
    google_service: GoogleService,
    notificar_callback: Callable[[ComparacionCopilotoAB], None] = notificar_por_log,
) -> Callable[[ComparacionCopilotoAB], None]:
    """Compone `registrar_metricas_en_sheets` con cualquier
    `notificar_callback` (por defecto, el de logging). Uso:
    `ModoCopilotoAB(agentes, notificar_callback=notificar_con_metricas(google_service))`
    -- así se persiste la telemetría real en `Metricas_Modelos` ADEMÁS de lo
    que ya hacía `notificar_callback`, sin tener que tocar `ModoCopilotoAB`
    ni cambiar su comportamiento por defecto (que sigue siendo
    `notificar_por_log` a secas, F2.8)."""

    def _notificar(comparacion: ComparacionCopilotoAB) -> None:
        registrar_metricas_en_sheets(google_service, comparacion)
        notificar_callback(comparacion)

    return _notificar


# ---------------------------------------------------------------------------
# Construcción de los 3 agentes (uno por proveedor/modelo)
# ---------------------------------------------------------------------------
def crear_agentes_comparativa_ab(
    google_service: GoogleService,
    configuracion: Optional[ConfiguracionAgente] = None,
    contador_gasto_por_modelo: Optional[dict[str, ContadorGastoDiario]] = None,
    escalar_callback: Optional[Callable[[str, str], None]] = None,
    fabrica_proveedor: Callable[..., ProveedorLLM] = crear_proveedor_llm,
) -> dict[str, AgenteLLM]:
    """Instancia un `AgenteLLM` por cada modelo de `MODELOS_COMPARATIVA_AB`,
    todos apuntando al mismo `GoogleService` (mismos datos de Piezas/
    Politicas/FAQ/disponibilidad) pero con `EjecutorTools` en modo
    `simular_prereserva=True` (ver docstring del módulo). Devuelve un dict
    `{clave_modelo: AgenteLLM}` para poder identificar cada respuesta en la
    comparación.

    `contador_gasto_por_modelo`, si se entrega, permite un tope de gasto
    diario independiente por modelo (§4.2 no especifica si el tope es
    global o por proveedor; en un entorno con `LLM_PROVIDER` único ese
    detalle nunca se probó, así que aquí se deja explícito y opcional --
    por defecto cada agente usa su propio `ContadorGastoDiarioMemoria`,
    es decir, topes independientes por modelo).

    `fabrica_proveedor` es inyectable para pruebas (evita instanciar
    clientes reales de los SDKs `anthropic`/`openai`)."""
    contador_gasto_por_modelo = contador_gasto_por_modelo or {}

    agentes: dict[str, AgenteLLM] = {}
    for clave_modelo, nombre_proveedor, modelo in MODELOS_COMPARATIVA_AB:
        proveedor = fabrica_proveedor(nombre_proveedor, modelo=modelo)
        ejecutor_tools = EjecutorTools(
            google_service,
            escalar_callback=escalar_callback,
            simular_prereserva=True,
        )
        agentes[clave_modelo] = AgenteLLM(
            proveedor=proveedor,
            ejecutor_tools=ejecutor_tools,
            configuracion=configuracion,
            contador_gasto=contador_gasto_por_modelo.get(clave_modelo),
        )
    return agentes


# ---------------------------------------------------------------------------
# Orquestador del modo Copiloto A/B
# ---------------------------------------------------------------------------
class ModoCopilotoAB:
    """Orquesta la comparativa A/B completa (§4.5): recibe un mensaje de
    cliente + su historial, lo procesa con los 3 agentes (mismo historial
    para los 3, así la comparación es justa) y entrega las 3 respuestas
    para revisión humana -- nunca responde al cliente por sí solo (ver
    §4.5: "el agente no responde al cliente" durante esta fase).

    Nota de diseño: el diseño original (§4.5) dice "genera en paralelo",
    pensando en paralelismo real de red/latencia. Esta implementación
    invoca los 3 proveedores de forma SECUENCIAL (no usa hilos/asyncio):
    es una decisión deliberada para esta tarjeta -- Cloud Run con
    `min-instances=0` y solicitudes cortas de WhatsApp no tiene un
    requisito estricto de paralelismo real, y la ejecución secuencial es
    más simple de razonar/depurar (sin condiciones de carrera sobre
    `GoogleService`/caché) y no cambia el resultado de la comparación,
    solo el tiempo de pared total (suma de las 3 latencias en vez del
    máximo). Si la latencia total se vuelve un problema en producción,
    paralelizar con hilos es un cambio interno de este método, sin tocar
    la interfaz pública ni `ComparacionCopilotoAB`."""

    def __init__(
        self,
        agentes: dict[str, AgenteLLM],
        notificar_callback: Callable[[ComparacionCopilotoAB], None] = notificar_por_log,
        reloj: Callable[[], dt.datetime] = dt.datetime.now,
    ) -> None:
        if not agentes:
            raise ValueError(
                "ModoCopilotoAB requiere al menos un agente (dict "
                "clave_modelo -> AgenteLLM); usa crear_agentes_comparativa_ab()."
            )
        self._agentes = agentes
        self._notificar_callback = notificar_callback
        self._reloj = reloj

    def procesar(
        self,
        historial: list[dict[str, Any]],
        mensaje_usuario: str,
        telefono: str = "",
    ) -> ComparacionCopilotoAB:
        """Ejecuta `mensaje_usuario` contra los 3 agentes con el MISMO
        `historial` (§4.5: comparar sobre la misma conversación) y arma la
        `ComparacionCopilotoAB`. Nunca lanza: cada `AgenteLLM.procesar_
        mensaje_detallado` ya captura sus propios errores de proveedor
        (`RESPUESTA_ERROR_LLM`, F2.5); si por algún motivo la orquestación
        de un modelo específico lanza de todos modos, se captura aquí y se
        registra como `error` en su `RespuestaComparativa`, sin abortar la
        comparación completa (una falla de un proveedor no debe tumbar la
        evaluación de los otros dos)."""
        comparacion = ComparacionCopilotoAB(
            telefono=telefono,
            mensaje_usuario=mensaje_usuario,
            fecha=self._reloj(),
        )

        for clave_modelo, agente in self._agentes.items():
            try:
                resultado = agente.procesar_mensaje_detallado(historial, mensaje_usuario)
                comparacion.respuestas.append(
                    RespuestaComparativa(
                        clave_modelo=clave_modelo,
                        proveedor=agente.proveedor.nombre_proveedor,
                        modelo=resultado.modelo,
                        texto=resultado.texto,
                        latencia_segundos=resultado.latencia_segundos,
                        tokens_entrada=resultado.tokens_entrada,
                        tokens_salida=resultado.tokens_salida,
                        tokens_cache_creacion=resultado.tokens_cache_creacion,
                        tokens_cache_lectura=resultado.tokens_cache_lectura,
                        costo_usd=resultado.costo_usd,
                    )
                )
            except Exception as error:  # noqa: BLE001 -- una falla de un modelo no debe tumbar la comparación
                logger.exception(
                    "Modo Copiloto A/B: fallo inesperado orquestando %s", clave_modelo
                )
                comparacion.respuestas.append(
                    RespuestaComparativa(
                        clave_modelo=clave_modelo,
                        proveedor=getattr(
                            getattr(agente, "proveedor", None),
                            "nombre_proveedor",
                            "desconocido",
                        ),
                        modelo="",
                        texto="",
                        latencia_segundos=0.0,
                        tokens_entrada=0,
                        tokens_salida=0,
                        tokens_cache_creacion=0,
                        tokens_cache_lectura=0,
                        costo_usd=0.0,
                        error=str(error),
                    )
                )

        self._notificar_callback(comparacion)
        return comparacion
