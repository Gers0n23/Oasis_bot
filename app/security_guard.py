"""Filtro de seguridad de salida del agente -- Docs/desarrollo_tecnico.md §4.3
("Regla de oro") y §4.4 (system prompt, reglas 2 y 3).

Tarjeta F2.7 de Docs/TABLERO.md. Cola B, única dependencia real: F2.5
(Cola A, ya ✅ Hecho) -- este módulo NO depende de F2.1/F2.2/F2.3 (Meta/
webhook), que siguen en Backlog. Se diseñó standalone (una función/clase que
recibe texto y devuelve texto filtrado) precisamente para poder construirse y
probarse antes de que exista el webhook: la integración real ocurre cuando
F2.2 reciba la respuesta de `AgenteLLM.procesar_mensaje` (`app/llm_service.py`,
comentario `TODO(F2.7)`) y la pase por aquí antes de enviarla a WhatsApp.

Regla de oro (cita textual, §4.3): "el agente nunca confirma una reserva ni
entrega la dirección exacta; eso lo hace un humano. El agente solo afirma lo
que devuelven sus herramientas; ante cualquier duda o pregunta fuera de
libreto, escala en vez de inventar."

Esta capa es la red de seguridad *después* del LLM: el system prompt (§4.4,
reglas 2 y 3) ya le pide al modelo no confirmar reservas ni revelar la
dirección exacta, pero un LLM puede fallar esa instrucción (alucinación,
jailbreak, error de prompt). `GuardiaSeguridad` es la última barrera
determinística antes de que cualquier texto llegue al cliente por WhatsApp.

Dos filtros, ambos con la misma consecuencia si detectan un problema:
bloquear el texto completo del LLM (nunca dejar pasar una versión "editada"
a medias, que podría seguir revelando información o verse rara), reemplazarlo
por un mensaje fijo de escalamiento, y señalar el escalamiento vía un
callback inyectable (mismo patrón que `notificar_callback` de
`GoogleService.crear_prereserva`, F2.4, y `escalar_callback` de
`EjecutorTools`, F2.5):

1. **Dirección exacta**: la fuente de verdad NO es un regex genérico de
   detección de direcciones (NLP), sino el dato real configurado por el
   negocio en la hoja `Politicas`, campo `direccion_exacta` (véase
   `scripts/esquema_sheets.py` y Docs/desarrollo_tecnico.md §3.2, donde se
   distingue explícitamente `ubicacion_referencial` -- sí se puede
   mencionar -- de `direccion_exacta` -- nunca la revela el agente). Se
   compara el texto de respuesta contra ese valor de forma literal,
   case-insensitive y tolerante a espacios repetidos.

   Caso borde documentado (ver también Docs/desarrollo_tecnico.md §3.5,
   nota de implementación de esta tarjeta): `setup_sheets.py` siembra
   `direccion_exacta` con el valor placeholder instructivo "solo se entrega
   con reserva confirmada" (no es una dirección real todavía, porque el PO
   no ha cargado la dirección real de cada pieza). Si se filtrara ese
   placeholder literalmente, se bloquearía cualquier mensaje legítimo del
   agente que explique la política (frase que el propio system prompt
   anima a usar, regla 3 de §4.4) -- un falso positivo grave. Por eso
   `GuardiaSeguridad` ignora explícitamente ese valor placeholder conocido:
   mientras el PO no cargue la dirección real, el filtro de dirección no
   tiene nada que filtrar (no hay secreto que proteger todavía). Cuando el
   PO reemplace `direccion_exacta` por la dirección real de cada pieza, el
   filtro empieza a protegerla sin cambios de código.

2. **Confirmación automática de reserva**: se detecta con una lista de
   patrones de lenguaje de confirmación definitiva en español chileno
   (ej. "tu reserva está confirmada", "reserva confirmada", "confirmo tu
   reserva"). Es deliberadamente una lista acotada y literal, no NLP: el
   objetivo es atrapar el error más probable del LLM (repetir la palabra
   "confirmad[oa]" asociada a la reserva del cliente), no interpretar
   intención.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Optional

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

# Valor semilla de `direccion_exacta` en scripts/esquema_sheets.py -- ver nota
# de implementación arriba y en Docs/desarrollo_tecnico.md §3.5. Mientras
# `Politicas` tenga este valor (el PO no ha cargado la dirección real), el
# filtro de dirección exacta queda deliberadamente inactivo.
VALOR_PLACEHOLDER_DIRECCION_EXACTA = "solo se entrega con reserva confirmada"

# Mensaje de reemplazo fijo: nunca se envía una versión "parcheada" del texto
# original, siempre este mensaje fijo (regla de oro §4.3).
MENSAJE_REEMPLAZO_BLOQUEO = (
    "Para coordinar los últimos detalles (incluida la confirmación final y "
    "la dirección exacta), una persona del equipo te va a contactar a la "
    "brevedad."
)

# Motivos de escalamiento, consistentes con los usados en
# `app/llm_service.py` (AgenteLLM.procesar_mensaje) para el mismo propósito
# de trazabilidad en la futura hoja `Escalamientos`.
MOTIVO_DIRECCION_EXACTA = "security_guard_direccion_exacta_detectada"
MOTIVO_CONFIRMACION_INDEBIDA = "security_guard_confirmacion_reserva_detectada"

# Patrones de confirmación indebida de reserva (§4.4 regla 2, §4.3 regla de
# oro). Español chileno, acotados a la fórmula "reserva ... confirmad[oa]"
# en sus variantes más probables -- no es un clasificador general de
# intención, es una red de seguridad literal.
_PATRONES_CONFIRMACION: list[str] = [
    r"reserva\s+(ya\s+)?(esta|está)\s+confirmad[oa]",
    r"confirmad[oa]\s+tu\s+reserva",
    r"confirmo\s+tu\s+reserva",
    r"he\s+confirmado\s+tu\s+reserva",
    r"queda\s+confirmad[oa]\s+(tu\s+)?reserva",
    r"reserva\s+confirmada",
    r"\btu\s+estad[ií]a\s+(ya\s+)?(esta|está)\s+confirmada\b",
]
_REGEX_CONFIRMACION = re.compile("|".join(_PATRONES_CONFIRMACION), re.IGNORECASE)


def _normalizar(texto: str) -> str:
    """Minimiza diferencias irrelevantes para la comparación literal:
    minúsculas y espacios repetidos colapsados (tolerante a espacios, según
    lo pedido). Deliberadamente NO se quitan tildes/acentos: la dirección
    exacta configurada por el negocio es la fuente de verdad literal, no
    conviene introducir coincidencias adicionales que un regex "inteligente"
    podría generar de forma impredecible."""
    return re.sub(r"\s+", " ", (texto or "").strip().lower())


# ---------------------------------------------------------------------------
# Resultado del filtro
# ---------------------------------------------------------------------------
@dataclass
class ResultadoFiltro:
    """Resultado de pasar un texto por `GuardiaSeguridad.evaluar`."""

    texto_final: str
    bloqueado: bool
    motivo: Optional[str] = None


# ---------------------------------------------------------------------------
# Guardia de seguridad
# ---------------------------------------------------------------------------
class GuardiaSeguridad:
    """Filtra el texto de respuesta del agente antes de que llegue a
    WhatsApp. Interfaz simple: se construye con la dirección exacta vigente
    (desde `Politicas`) y un callback de escalamiento opcional; expone
    `filtrar_respuesta(texto) -> str` para integrarse de forma trivial en
    `AgenteLLM.procesar_mensaje` (ver `app/llm_service.py`, `TODO(F2.7)`)."""

    def __init__(
        self,
        direccion_exacta: str = "",
        escalar_callback: Optional[Callable[[str, str], None]] = None,
    ) -> None:
        self._direccion_exacta_normalizada = self._normalizar_direccion(
            direccion_exacta
        )
        self._escalar_callback = escalar_callback

    @staticmethod
    def _normalizar_direccion(direccion_exacta: str) -> str:
        direccion_normalizada = _normalizar(direccion_exacta)
        if not direccion_normalizada:
            return ""
        if direccion_normalizada == _normalizar(VALOR_PLACEHOLDER_DIRECCION_EXACTA):
            # Todavía no hay dirección real configurada (ver docstring del
            # módulo) -- nada que filtrar por ahora.
            return ""
        return direccion_normalizada

    def evaluar(self, texto_respuesta: str) -> ResultadoFiltro:
        """Aplica ambos filtros (dirección exacta, confirmación indebida) y
        devuelve el resultado completo (texto final + si se bloqueó + por
        qué). No lanza excepciones: un texto vacío o `None` se trata como
        texto limpio (no hay nada que filtrar)."""
        texto_respuesta = texto_respuesta or ""
        texto_normalizado = _normalizar(texto_respuesta)

        if self._direccion_exacta_normalizada and (
            self._direccion_exacta_normalizada in texto_normalizado
        ):
            return self._bloquear(texto_respuesta, MOTIVO_DIRECCION_EXACTA)

        if _REGEX_CONFIRMACION.search(texto_respuesta):
            return self._bloquear(texto_respuesta, MOTIVO_CONFIRMACION_INDEBIDA)

        return ResultadoFiltro(texto_final=texto_respuesta, bloqueado=False)

    def filtrar_respuesta(self, texto_respuesta: str) -> str:
        """Interfaz mínima pedida por la tarjeta: recibe el texto de
        respuesta del agente y devuelve el texto final a enviar (el
        original si pasó los filtros, o el mensaje fijo de reemplazo si
        no). Es la función pensada para conectarse en el `TODO(F2.7)` de
        `AgenteLLM.procesar_mensaje`."""
        return self.evaluar(texto_respuesta).texto_final

    def _bloquear(self, texto_original: str, motivo: str) -> ResultadoFiltro:
        if self._escalar_callback is not None:
            self._escalar_callback(motivo, texto_original)
        return ResultadoFiltro(
            texto_final=MENSAJE_REEMPLAZO_BLOQUEO,
            bloqueado=True,
            motivo=motivo,
        )


def crear_guardia_desde_politicas(
    politicas: dict[str, str],
    escalar_callback: Optional[Callable[[str, str], None]] = None,
) -> GuardiaSeguridad:
    """Atajo de construcción a partir del dict `politicas` que ya devuelve
    `GoogleService.obtener_politicas_y_faq()["politicas"]` (F2.4) -- evita
    que el llamador (futuro webhook F2.2) tenga que conocer el nombre exacto
    de la columna `direccion_exacta`."""
    return GuardiaSeguridad(
        direccion_exacta=politicas.get("direccion_exacta", ""),
        escalar_callback=escalar_callback,
    )
