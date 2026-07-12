"""Modo autónomo supervisado + reversión automática a Sonnet 5 --
Docs/desarrollo_tecnico.md §4.5 ("Plan de rollout del agente",
"Semana 3 (autónomo supervisado)").

Tarjeta F2.9 de Docs/TABLERO.md. Cola A, depende de F2.8 (✅ Hecho).

Cita literal del diseño (§4.5):

    "Semana 3 (autónomo supervisado): responde de forma autónoma
    utilizando el modelo óptimo validado (p. ej., Haiku 4.5 o DeepSeek).
    Toda prereserva y cualquier consulta con baja confianza escala. Los
    dueños revisan la hoja Escalamientos y la tabla de telemetría a
    diario."

    "Régimen: autónomo para consulta y prereserva; confirmación siempre
    humana."

A diferencia del modo Copiloto A/B (F2.8, que compara 3 modelos en
paralelo y NUNCA responde al cliente), este módulo hace que UN modelo --
el "modelo óptimo" que el modo Copiloto ya permitió validar -- responda de
verdad y de forma autónoma. Dos redes de seguridad ya existentes se
conectan aquí (ninguna de las dos es nueva de esta tarjeta):

1. `security_guard.py` (F2.7): cada respuesta pasa por
   `GuardiaSeguridad.evaluar` antes de considerarse final -- a diferencia
   de `AgenteLLM.procesar_mensaje`, que todavía deja el `TODO(F2.7)` sin
   resolver para cuando exista el webhook real (F2.2), aquí SÍ se integra
   de punta a punta porque el modo autónomo es, por definición, la primera
   vez que una respuesta del LLM podría llegar sin revisión humana previa.
2. `EjecutorTools.escalar_callback` (F2.5) y el `notificar_callback` de
   `GoogleService.crear_prereserva` (F2.4): siguen siendo el mecanismo por
   el que "cualquier consulta con baja confianza escala" (el LLM invoca
   `escalar_a_humano`) y "toda prereserva escala" (cada prereserva real ya
   dispara ese callback al crearse). Esta tarjeta no reinventa esos hooks,
   solo los conecta al construir el agente autónomo con
   `crear_agentes_modo_autonomo` (más abajo), que -- a diferencia de F2.8 --
   usa `EjecutorTools` SIN `simular_prereserva` (queda en su valor por
   defecto, `False`): el modo autónomo SÍ escribe prereservas reales, es el
   punto central de "autónomo para consulta y prereserva" (§4.5 punto 3).

Decisión de diseño -- "reversión automática a Sonnet 5" (caso no cubierto
en detalle por técnico §4.5; el título de la tarjeta en Docs/TABLERO.md lo
exige pero el documento técnico no especifica el mecanismo, así que se
documenta aquí la decisión tomada y se deja también una nota espejo en
Docs/desarrollo_tecnico.md §4.5):

- **Qué cuenta como "fallo" del modelo primario:**
  1. Error de proveedor: `AgenteLLM.procesar_mensaje_detallado` ya captura
     cualquier excepción del SDK (red, API caída, loop de tools sin
     cierre) y devuelve el texto fijo `RESPUESTA_ERROR_LLM` (F2.5) --
     se detecta comparando el texto de salida contra esa constante, sin
     necesidad de tocar `llm_service.py`.
  2. Bloqueo de `security_guard.py`: el LLM intentó revelar la dirección
     exacta o confirmar una reserva en firme (`ResultadoFiltro.bloqueado`).
     Es la señal más grave -- indica que el modelo primario no está
     respetando las reglas 2/3 del system prompt (§4.4) -- y por eso pesa
     igual que un error técnico para efectos del disyuntor.
- **Qué NO cuenta como fallo:** alcanzar el tope de gasto diario
  (`RESPUESTA_TOPE_GASTO_ALCANZADO`, §4.2) es un corte de costo
  deliberado, no una falla de calidad -- revertir a Sonnet 5 (más caro)
  en ese caso sería contraproducente, así que se ignora a propósito para
  el disyuntor. Tampoco cuenta que el LLM invoque `escalar_a_humano`: es
  el comportamiento correcto ante baja confianza (§4.5 punto 2), no un
  fallo del modelo.
- **Disyuntor (circuit breaker) con umbral configurable, no reversión al
  primer fallo:** un único error transitorio (ej. un timeout de red) no
  debe tumbar el modelo primario -- más económico -- para el resto del
  día. `EstadoCircuitoAutonomo` cuenta fallos CONSECUTIVOS (un éxito los
  resetea) y solo activa la reversión al llegar a
  `umbral_fallos_consecutivos` (por defecto 2).
- **Reversión persistente, no autorreparable sola:** una vez activada, la
  reversión NO vuelve sola al modelo primario en el siguiente mensaje
  exitoso -- se mantiene en Sonnet 5 hasta `reiniciar_circuito()`, pensado
  para que lo dispare un humano (los dueños "revisan la hoja
  Escalamientos y la tabla de telemetría a diario", §4.5 punto 2, y
  deciden si ya se resolvió el problema del modelo primario). Evita que el
  sistema oscile solo entre modelos sin que nadie se entere.
- **La reversión NO reintenta el mismo mensaje con Sonnet 5:** cuando un
  mensaje concreto dispara el fallo (error de proveedor o bloqueo del
  guard), ese mensaje se responde con el texto de reemplazo YA seguro que
  generaron `RESPUESTA_ERROR_LLM`/`GuardiaSeguridad` (nunca se envía un
  texto roto o con la dirección filtrada) -- no se regenera esa misma
  respuesta con Sonnet 5. La reversión rige desde el PRÓXIMO mensaje en
  adelante. Motivo: si el fallo ocurrió después de que el modelo primario
  ya ejecutó `crear_prereserva` de verdad (prereserva real, no simulada
  como en F2.8), reintentar el ciclo completo con otro modelo podría
  volver a invocar esa tool y duplicar la fila en `Reservas`/el evento de
  Calendar -- el mismo riesgo que F2.8 evitó con `simular_prereserva`,
  pero aquí no hay forma segura de "simular" sin dejar de ser autónomo.
  Preferir un mensaje ya seguro (aunque menos elegante) sobre una
  reejecución con efectos secundarios reales es la decisión consciente de
  esta tarjeta.

TODO(F2.2): igual que F2.4/F2.5/F2.7/F2.8, el envío real a WhatsApp
(cliente y admin) no existe todavía -- `notificar_reversion_callback` por
defecto solo hace `logging`.

Metricas_Modelos (F2.11, cierra el TODO que dejó esta tarjeta):
`GoogleService.registrar_metrica_modelo(...)` (`app/google_service.py`) ya
existe. Este módulo agrega `registrar_metrica_resultado_autonomo()`, que
escribe una fila con los datos de `ResultadoAutonomo.resultado_llm`; queda
como función suelta para que quien orqueste el flujo real (F2.2, el
webhook) la invoque después de `ModoAutonomoSupervisado.procesar_mensaje`
-- no se conecta automáticamente dentro de `procesar_mensaje` porque esta
tarjeta no tiene el número de teléfono real del cliente disponible con
certeza en todos los contextos de prueba/uso (queda explícito en la firma
del helper, `telefono` obligatorio).
"""

from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass
from typing import Any, Callable, Optional

from app.copiloto_ab import MODELOS_COMPARATIVA_AB
from app.google_service import GoogleService
from app.llm_service import (
    RESPUESTA_ERROR_LLM,
    AgenteLLM,
    ConfiguracionAgente,
    ContadorGastoDiario,
    EjecutorTools,
    ProveedorLLM,
    ResultadoProcesamientoLLM,
    crear_proveedor_llm,
)
from app.security_guard import GuardiaSeguridad, ResultadoFiltro

logger = logging.getLogger("oasis_bot.modo_autonomo")

# Claves de `MODELOS_COMPARATIVA_AB` (F2.8) -- se reutilizan a propósito
# para no duplicar los identificadores de modelo/proveedor en dos módulos.
CLAVE_MODELO_RESPALDO = "claude_sonnet_5"
CLAVE_MODELO_PRIMARIO_DEFECTO = "claude_haiku_4_5"

MOTIVO_REVERSION_ERROR_PROVEEDOR = "reversion_automatica_error_proveedor"
MOTIVO_REVERSION_GUARD_BLOQUEO = "reversion_automatica_guard_bloqueo"

# Ver docstring del módulo ("Disyuntor con umbral configurable") para la
# justificación de por qué no es 1.
UMBRAL_FALLOS_CONSECUTIVOS_DEFECTO = 2


# ---------------------------------------------------------------------------
# Disyuntor (circuit breaker) de reversión
# ---------------------------------------------------------------------------
@dataclass
class EstadoCircuitoAutonomo:
    """Estado del disyuntor que decide si el modo autónomo sigue
    respondiendo con el modelo primario o si ya se activó la reversión a
    Sonnet 5. Objeto mutable con vida más larga que un solo mensaje -- el
    llamador decide si usa una instancia global (un negocio, un modelo
    primario) o una por número de teléfono; este módulo no lo impone."""

    umbral_fallos_consecutivos: int = UMBRAL_FALLOS_CONSECUTIVOS_DEFECTO
    fallos_consecutivos: int = 0
    activado: bool = False
    motivo_activacion: Optional[str] = None
    fecha_activacion: Optional[dt.datetime] = None

    def registrar_exito(self) -> None:
        """Una respuesta normal del modelo primario resetea el contador de
        fallos CONSECUTIVOS. No afecta `activado`: una vez que la reversión
        ya se activó, sigue activa hasta `reiniciar()` (ver docstring del
        módulo, "reversión persistente")."""
        self.fallos_consecutivos = 0

    def registrar_fallo(self, motivo: str, ahora: dt.datetime) -> bool:
        """Suma un fallo consecutivo; si se alcanza el umbral, activa la
        reversión. Devuelve `True` solo en la llamada que RECIÉN activa la
        reversión (para que quien orquesta notifique una vez, no en cada
        mensaje posterior mientras siga activada)."""
        self.fallos_consecutivos += 1
        if (
            not self.activado
            and self.fallos_consecutivos >= self.umbral_fallos_consecutivos
        ):
            self.activado = True
            self.motivo_activacion = motivo
            self.fecha_activacion = ahora
            return True
        return False

    def reiniciar(self) -> None:
        """Reinicio manual (dueños, tras revisar Escalamientos/telemetría a
        diario, §4.5 punto 2): vuelve a confiar en el modelo primario desde
        el próximo mensaje."""
        self.fallos_consecutivos = 0
        self.activado = False
        self.motivo_activacion = None
        self.fecha_activacion = None


# ---------------------------------------------------------------------------
# Resultado de procesar un mensaje en modo autónomo
# ---------------------------------------------------------------------------
@dataclass
class ResultadoAutonomo:
    """Resultado de `ModoAutonomoSupervisado.procesar_mensaje`: el texto ya
    filtrado por `security_guard.py`, listo para enviar a WhatsApp (cuando
    F2.2 exista), más metadatos de supervisión."""

    texto: str
    clave_modelo_usado: str
    resultado_llm: ResultadoProcesamientoLLM
    uso_respaldo: bool
    reversion_recien_activada: bool
    fallo_detectado: Optional[str] = None


def notificar_reversion_por_log(motivo: str, resumen: str) -> None:
    """Callback por defecto de reversión: registra con `logging` (mismo
    patrón que `notificar_por_log` de F2.8) -- TODO(F2.2): reemplazar por
    un envío real al WhatsApp del admin cuando exista el webhook."""
    logger.warning(
        "Modo autónomo: reversión a Sonnet 5 activada (%s): %s", motivo, resumen
    )


def registrar_metrica_resultado_autonomo(
    google_service: GoogleService,
    resultado: ResultadoAutonomo,
    telefono: str,
) -> None:
    """Escribe en `Metricas_Modelos` (F2.11) la telemetría de un
    `ResultadoAutonomo` (ver docstring del módulo). Se deja como función
    suelta -- no un callback conectado automáticamente dentro de
    `ModoAutonomoSupervisado.procesar_mensaje` -- para que el llamador
    (el futuro webhook, F2.2) decida cuándo invocarla con el `telefono`
    real del cliente."""
    resultado_llm = resultado.resultado_llm
    notas = f"modo=autonomo clave={resultado.clave_modelo_usado}"
    if resultado.uso_respaldo:
        notas += " uso_respaldo=true"
    if resultado.fallo_detectado:
        notas += f" fallo_detectado={resultado.fallo_detectado}"
    google_service.registrar_metrica_modelo(
        fecha=dt.datetime.now(),
        telefono=telefono,
        modelo_usado=resultado_llm.modelo,
        latencia_segundos=resultado_llm.latencia_segundos,
        tokens_entrada=resultado_llm.tokens_entrada,
        tokens_salida=resultado_llm.tokens_salida,
        costo_usd=resultado_llm.costo_usd,
        notas=notas,
    )


# ---------------------------------------------------------------------------
# Construcción del par de agentes (primario + respaldo)
# ---------------------------------------------------------------------------
def crear_agentes_modo_autonomo(
    google_service: GoogleService,
    clave_modelo_primario: str = CLAVE_MODELO_PRIMARIO_DEFECTO,
    configuracion: Optional[ConfiguracionAgente] = None,
    contador_gasto_primario: Optional[ContadorGastoDiario] = None,
    contador_gasto_respaldo: Optional[ContadorGastoDiario] = None,
    escalar_callback: Optional[Callable[[str, str], None]] = None,
    fabrica_proveedor: Callable[..., ProveedorLLM] = crear_proveedor_llm,
) -> tuple[AgenteLLM, AgenteLLM]:
    """Instancia el par `(agente_primario, agente_respaldo)` que necesita
    `ModoAutonomoSupervisado`, reutilizando `MODELOS_COMPARATIVA_AB` (F2.8)
    para no duplicar identificadores de modelo. `agente_respaldo` siempre
    es `CLAVE_MODELO_RESPALDO` ("claude_sonnet_5") -- fijo por diseño de
    esta tarjeta ("reversión automática A SONNET 5").

    A diferencia de `crear_agentes_comparativa_ab` (F2.8), aquí
    `EjecutorTools` NO usa `simular_prereserva` (queda en `False`, su valor
    por defecto): el modo autónomo SÍ escribe prereservas reales.

    `fabrica_proveedor` es inyectable para pruebas (evita instanciar
    clientes reales de los SDKs `anthropic`/`openai`)."""
    modelos_por_clave = {
        clave: (proveedor, modelo) for clave, proveedor, modelo in MODELOS_COMPARATIVA_AB
    }
    if clave_modelo_primario not in modelos_por_clave:
        raise ValueError(
            f"clave_modelo_primario inválida: {clave_modelo_primario!r}; usa una "
            f"de {sorted(modelos_por_clave)}."
        )

    def _crear_agente(
        clave: str, contador: Optional[ContadorGastoDiario]
    ) -> AgenteLLM:
        nombre_proveedor, modelo = modelos_por_clave[clave]
        proveedor = fabrica_proveedor(nombre_proveedor, modelo=modelo)
        ejecutor_tools = EjecutorTools(google_service, escalar_callback=escalar_callback)
        return AgenteLLM(
            proveedor=proveedor,
            ejecutor_tools=ejecutor_tools,
            configuracion=configuracion,
            contador_gasto=contador,
        )

    agente_primario = _crear_agente(clave_modelo_primario, contador_gasto_primario)
    agente_respaldo = _crear_agente(CLAVE_MODELO_RESPALDO, contador_gasto_respaldo)
    return agente_primario, agente_respaldo


# ---------------------------------------------------------------------------
# Orquestador del modo autónomo supervisado
# ---------------------------------------------------------------------------
class ModoAutonomoSupervisado:
    """Orquesta la respuesta autónoma (§4.5, "Semana 3"): responde de
    verdad al cliente con el modelo primario ("modelo óptimo validado"),
    pasa la respuesta por `security_guard.py` antes de considerarla final,
    y activa una reversión automática y persistente a Claude Sonnet 5
    cuando el modelo primario acumula fallos consecutivos -- ver el
    docstring del módulo para el detalle completo de la decisión de
    diseño."""

    def __init__(
        self,
        agente_primario: AgenteLLM,
        agente_respaldo: AgenteLLM,
        guardia_seguridad: GuardiaSeguridad,
        clave_modelo_primario: str = CLAVE_MODELO_PRIMARIO_DEFECTO,
        umbral_fallos_consecutivos: int = UMBRAL_FALLOS_CONSECUTIVOS_DEFECTO,
        notificar_reversion_callback: Callable[
            [str, str], None
        ] = notificar_reversion_por_log,
        reloj: Callable[[], dt.datetime] = dt.datetime.now,
    ) -> None:
        self._agente_primario = agente_primario
        self._agente_respaldo = agente_respaldo
        self._guardia_seguridad = guardia_seguridad
        self._clave_modelo_primario = clave_modelo_primario
        self._circuito = EstadoCircuitoAutonomo(
            umbral_fallos_consecutivos=umbral_fallos_consecutivos
        )
        self._notificar_reversion_callback = notificar_reversion_callback
        self._reloj = reloj

    @property
    def circuito(self) -> EstadoCircuitoAutonomo:
        """Acceso de solo lectura al estado del disyuntor -- útil para
        pruebas/telemetría y para un futuro tool de administrador (Fase 4,
        §6.1) que muestre a los dueños qué modelo está activo."""
        return self._circuito

    def reiniciar_circuito(self) -> None:
        """Reinicio manual de la reversión (dueños, tras revisar
        Escalamientos/telemetría, §4.5 punto 2)."""
        self._circuito.reiniciar()

    def procesar_mensaje(
        self,
        historial: list[dict[str, Any]],
        mensaje_usuario: str,
        telefono: str = "",
    ) -> ResultadoAutonomo:
        """Responde `mensaje_usuario` de forma autónoma. Nunca lanza: los
        errores de proveedor ya vienen controlados por
        `AgenteLLM.procesar_mensaje_detallado` (F2.5, texto fijo
        `RESPUESTA_ERROR_LLM`) y el texto de salida siempre pasa por
        `security_guard.py` antes de devolverse (`ResultadoAutonomo.texto`
        es siempre seguro de enviar a WhatsApp)."""
        usando_respaldo = self._circuito.activado
        agente = self._agente_respaldo if usando_respaldo else self._agente_primario
        clave_modelo = (
            CLAVE_MODELO_RESPALDO if usando_respaldo else self._clave_modelo_primario
        )

        resultado_llm = agente.procesar_mensaje_detallado(historial, mensaje_usuario)

        # El tope de gasto diario (§4.2) y `escalar_a_humano` por baja
        # confianza NO cuentan como fallo del modelo primario -- ver
        # docstring del módulo ("Qué NO cuenta como fallo"). Solo se evalúa
        # el guard cuando el proveedor no devolvió ya el texto fijo de
        # error (evita pasar RESPUESTA_ERROR_LLM por el guard sin sentido).
        fallo_proveedor = resultado_llm.texto == RESPUESTA_ERROR_LLM
        if fallo_proveedor:
            resultado_filtro = ResultadoFiltro(
                texto_final=resultado_llm.texto, bloqueado=False
            )
        else:
            resultado_filtro = self._guardia_seguridad.evaluar(resultado_llm.texto)

        texto_final = resultado_filtro.texto_final
        fallo_guard = resultado_filtro.bloqueado

        fallo_detectado: Optional[str] = None
        reversion_recien_activada = False

        if not usando_respaldo:
            if fallo_proveedor or fallo_guard:
                motivo = (
                    MOTIVO_REVERSION_ERROR_PROVEEDOR
                    if fallo_proveedor
                    else MOTIVO_REVERSION_GUARD_BLOQUEO
                )
                fallo_detectado = motivo
                reversion_recien_activada = self._circuito.registrar_fallo(
                    motivo, self._reloj()
                )
                if reversion_recien_activada:
                    self._notificar_reversion_callback(
                        motivo,
                        f"telefono={telefono!r} mensaje={mensaje_usuario!r}",
                    )
            else:
                self._circuito.registrar_exito()

        return ResultadoAutonomo(
            texto=texto_final,
            clave_modelo_usado=clave_modelo,
            resultado_llm=resultado_llm,
            uso_respaldo=usando_respaldo,
            reversion_recien_activada=reversion_recien_activada,
            fallo_detectado=fallo_detectado,
        )
