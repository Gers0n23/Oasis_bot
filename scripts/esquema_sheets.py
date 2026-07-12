"""Esquema de datos de la BD operativa en Google Sheets.

Fuente de verdad del modelo de datos: Docs/desarrollo_tecnico.md §3.2.

Este módulo NO ejecuta llamadas a la API: solo declara, en estructuras de
datos de Python, el diseño de cada hoja del archivo `BD - Arriendo de
Piezas`. `setup_sheets.py` lee este diccionario y crea/actualiza el
spreadsheet real. Mantener el esquema separado del script de ejecución
permite:

  - Revisar/versionar el modelo de datos sin tocar la lógica de la API.
  - Extender el esquema en Fase 4 (hojas `Leads`, `Clientes`, `Gastos`,
    ver Docs/desarrollo_tecnico.md §3.2 y §6) agregando una entrada nueva
    al diccionario ESQUEMA_HOJAS, sin modificar `setup_sheets.py`.

Cada hoja se declara como una instancia de `DefinicionHoja` con:

  - `columnas`: encabezados en el orden exacto de las columnas (fila 1).
  - `validaciones`: dict {nombre_columna: [valores_permitidos]} — se
    traduce en una lista desplegable (data validation) en esa columna.
  - `filas_semilla`: filas de datos por defecto a sembrar la primera vez
    que se crea la hoja (usado en `Politicas` y `FAQ`, ver §3.2). Vacío
    para las hojas que llenan los dueños o el agente en operación.
  - `notas`: comentario libre, solo documental (no se escribe en Sheets).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class DefinicionHoja:
    """Definición declarativa de una hoja del spreadsheet."""

    columnas: list[str]
    validaciones: dict[str, list[str]] = field(default_factory=dict)
    filas_semilla: list[list[str]] = field(default_factory=list)
    notas: str = ""


# Nombre del archivo Google Sheets que actúa de base de datos operativa
# (Docs/desarrollo_tecnico.md §3.2).
NOMBRE_SPREADSHEET = "BD - Arriendo de Piezas"


# ---------------------------------------------------------------------------
# Esquema de hojas — Fase 1 (F1.1). Las hojas de Fase 4 (Leads, Clientes,
# Gastos — ver §3.2 y §6) se agregan aquí mismo con una entrada adicional
# cuando se tome esa historia; el resto del script no cambia.
# ---------------------------------------------------------------------------
ESQUEMA_HOJAS: dict[str, DefinicionHoja] = {
    "Piezas": DefinicionHoja(
        columnas=[
            "id_pieza",
            "nombre",
            "descripcion",
            "capacidad",
            "tipo_cama",
            "bano",
            "tarifa_noche",
            "tarifa_finde",
            "tarifa_temporada_alta",
            "tarifa_mes",
            "garantia_mes",
            "incluye",
            "no_incluye",
            "id_calendario",
            "estado",
            "link_fotos",
            "min_noches",
        ],
        validaciones={
            # activa / mantención / inactiva (§3.2, §6.7). El agente solo
            # ofrece piezas con estado = activa (§4.3,
            # consultar_disponibilidad). "inactiva" se agregó en F5.8
            # (Web App): técnico §6.7 exige la regla de integridad
            # "Marcar inactiva en vez de borrar", que no existía como
            # valor válido en el esquema original (solo activa/
            # mantencion) — caso borde no cubierto por el diseño de F1.1,
            # corregido al implementar F5.8. Si el spreadsheet real ya
            # fue provisionado antes de este cambio, hay que volver a
            # ejecutar `setup_sheets.py` (idempotente) para que el
            # desplegable de Sheets acepte "inactiva" también al editar
            # directamente en la hoja.
            "estado": ["activa", "mantencion", "inactiva"],
        },
        notas=(
            "La llenan los dueños a mano tras F1.1. La columna "
            "id_calendario la completa F1.2 (setup_calendars.py) por API."
        ),
    ),
    "Politicas": DefinicionHoja(
        columnas=["campo", "valor"],
        filas_semilla=[
            ["check_in", "15:00 a 21:00, coordinable"],
            ["check_out", "hasta 12:00"],
            [
                "formas_pago",
                "efectivo o transferencia; por días se paga al llegar; "
                "mensual se paga por adelantado los primeros 5 días",
            ],
            ["requisitos_diario", "cédula o pasaporte vigente"],
            [
                "requisitos_mensual",
                "cédula, contrato simple de arriendo, mes de garantía",
            ],
            ["visitas", "no se permiten visitas que pernocten"],
            ["ruido", "silencio desde las 23:00"],
            ["fumar", "prohibido dentro de la casa"],
            ["mascotas", "no se aceptan"],
            [
                "ubicacion_referencial",
                "TODO: completar con la ubicación referencial real "
                "(ej. a 5 min caminando del metro X, comuna Y)",
            ],
            [
                "direccion_exacta",
                "solo se entrega con reserva confirmada",
            ],
            [
                "como_reservar",
                "indicar pieza y fechas; los dueños confirman y "
                "coordinan el pago",
            ],
        ],
        notas=(
            "Valores por defecto según Docs/desarrollo_tecnico.md §3.2. "
            "Los dueños deben revisar y ajustar cada campo a la realidad "
            "del negocio (especialmente ubicacion_referencial, marcado "
            "TODO) antes de poner el agente en producción."
        ),
    ),
    "FAQ": DefinicionHoja(
        columnas=["pregunta", "respuesta"],
        filas_semilla=[
            [
                "TODO: reemplazar con las preguntas reales que reciben "
                "hoy los dueños",
                "Ver Docs/desarrollo_tecnico.md §3.2: 'Sembrarla con las "
                "~20 preguntas más frecuentes que reciben hoy los dueños "
                "(pedírselas explícitamente: es el verdadero "
                "entrenamiento del agente)'. Esta fila es un marcador de "
                "posición, no una FAQ real.",
            ],
        ],
        notas=(
            "Fila semilla es solo un placeholder documental: el "
            "contenido real depende de que el PO entregue las preguntas "
            "frecuentes reales del negocio (dependencia explícita del "
            "documento técnico, no bloquea F1.1 pero sí la calidad del "
            "agente). Crece con el tiempo: cada escalamiento resuelto se "
            "agrega aquí (§3.2)."
        ),
    ),
    "Reservas": DefinicionHoja(
        columnas=[
            "id",
            "id_pieza",
            "nombre_huesped",
            "telefono",
            "canal",
            "fecha_inicio",
            "fecha_fin",
            "monto",
            "comision_pct",
            "monto_neto",
            "pagado_hasta",
            "estado",
            "notas",
            "modalidad",
        ],
        validaciones={
            "canal": ["airbnb", "booking", "whatsapp", "marketplace", "yapo"],
            "estado": ["prereserva", "confirmada", "finalizada", "cancelada"],
            "modalidad": ["diario", "mensual"],
        },
        notas=(
            "La escribe el agente (crear_prereserva, §4.3) y la confirman "
            "los dueños. Registro operacional/contable; la disponibilidad "
            "vive en Calendar, no aquí. Columna 'modalidad' agregada en "
            "F5.16.b (Web App, técnico §6.7): el diseño original no la "
            "persistía en la hoja (crear_prereserva, app/google_service.py, "
            "solo la usaba en memoria para elegir tarifa), lo que impedía "
            "distinguir de forma confiable un contrato mensual de una "
            "estadía diaria al leer la hoja desde la Web App. Es aditiva y "
            "retrocompatible: las filas creadas por el agente de WhatsApp "
            "(F2.4, ya Hecho) siguen sin escribirla (queda vacía) porque "
            "modificar ese módulo está fuera del alcance de esta tarjeta; "
            "'webapp/AlojamientosMensualesServidor.gs' aplica un heurístico "
            "de respaldo (duración del rango fecha_inicio/fecha_fin >= 25 "
            "días) para filas antiguas/del agente que no traigan este "
            "valor. Pendiente recomendado para una futura tarjeta técnica "
            "(toca Fase 2, no Fase 5): que 'crear_prereserva' escriba este "
            "valor directamente, para que el heurístico deje de ser "
            "necesario."
        ),
    ),
    "Escalamientos": DefinicionHoja(
        columnas=[
            "fecha",
            "telefono",
            "motivo",
            "resumen_conversacion",
            "resuelto",
        ],
        validaciones={
            "resuelto": ["si", "no"],
        },
        notas="La escribe el agente (tool escalar_a_humano, §4.3).",
    ),
    "Metricas_Modelos": DefinicionHoja(
        columnas=[
            "fecha",
            "telefono",
            "modelo_usado",
            "latencia_segundos",
            "tokens_entrada",
            "tokens_salida",
            "costo_usd",
            "notas",
        ],
        notas=(
            "Telemetría del LLM para el plan de pruebas A/B (§4.5). La "
            "escribe el backend en cada invocación al LLM."
        ),
    ),
    "Auditoria": DefinicionHoja(
        columnas=["fecha", "usuario", "accion", "detalle"],
        notas=(
            "Log de auditoría base de la Web App de gestión (Fase 5, "
            "técnico §6.7: 'Toda acción queda en un log de auditoría "
            "(quién, qué, cuándo)'). La escribe exclusivamente "
            "webapp/Auditoria.gs (Apps Script), no el backend Python de "
            "WhatsApp (Fase 2) ni ningún script de esta carpeta. "
            "Agregada en F5.8; si el spreadsheet real ya existía antes "
            "de esa tarjeta, `webapp/Auditoria.gs` también la crea de "
            "forma perezosa (lazy) en su primer uso si `setup_sheets.py` "
            "todavía no se volvió a ejecutar."
        ),
    ),
    "Recibos": DefinicionHoja(
        columnas=[
            "folio",
            "fecha_generacion",
            "id_reserva",
            "id_pieza",
            "inquilino",
            "telefono",
            "monto",
            "fecha_pago",
            "periodo_desde",
            "periodo_hasta",
            "estado",
            "correo_envio",
            "fecha_envio",
            "fecha_confirmacion",
        ],
        validaciones={
            "estado": ["generado", "enviado", "confirmado"],
        },
        notas=(
            "Módulo de alojamientos mensuales y recibos (Fase 5, técnico "
            "§6.7, módulo 3): folio correlativo PERSISTIDO (no en memoria "
            "del cliente), con trazabilidad de dos estados sucesivos "
            "'enviado' -> 'confirmado' (documento de F5.5/F5.16). No es un "
            "documento tributario (la boleta SII es responsabilidad de "
            "Fase 0/F0.4 del Product Owner). La escribe exclusivamente "
            "webapp/AlojamientosMensualesServidor.gs (Apps Script), no el "
            "backend Python (Fase 2). Agregada en F5.16.b; igual que "
            "'Auditoria' (F5.8), ese archivo también la crea de forma "
            "perezosa (lazy) en su primer uso si `setup_sheets.py` todavía "
            "no se volvió a ejecutar con este esquema."
        ),
    ),
    "Pagos": DefinicionHoja(
        columnas=[
            "id_pago",
            "id_reserva",
            "id_pieza",
            "fecha_registro",
            "fecha_pago",
            "monto",
            "cubre_desde",
            "cubre_hasta",
            "registrado_por",
            "id_recibo_generado",
        ],
        notas=(
            "Corrección de diseño sobre F5.16.b (probado en vivo por el "
            "PO): 'registrarPago' solo actualizaba el acumulado "
            "'pagado_hasta' de la fila del contrato en 'Reservas' y "
            "dejaba una nota de texto libre en 'notas' -- no existía "
            "ningún registro individual y listable de cada pago, por lo "
            "que el pago no aparecía en ninguna parte visible de la Web "
            "App. Se agrega esta hoja siguiendo el mismo patrón que "
            "'Recibos' (folio -> id_pago con Utilities.getUuid(), mismo "
            "criterio de F5.16.b): cada fila es UN pago real, no un "
            "acumulado. 'cubre_desde'/'cubre_hasta' delimitan el periodo "
            "que ese pago específico cubrió ('cubre_desde' es el "
            "'pagado_hasta' anterior al pago, o 'fecha_inicio' del "
            "contrato si es el primero -- mismo dato que ya se calculaba "
            "en memoria como 'periodoDesdeSugerido' en 'registrarPago', "
            "ahora persistido). 'id_recibo_generado' enlaza el pago con "
            "el folio de 'Recibos' generado a partir de él (vacío si "
            "aún no se generó ninguno) -- con esto 'generarRecibo' cambia "
            "de contrato: ya no recibe monto/fecha/periodo como campos "
            "libres desconectados, sino que toma esos datos DEL pago "
            "real elegido por 'idPago', y rechaza generar un segundo "
            "recibo para el mismo pago (regla de integridad análoga a "
            "'un pago solo puede avanzar pagado_hasta'). La escribe "
            "exclusivamente 'webapp/AlojamientosMensualesServidor.gs' "
            "(Apps Script), no el backend Python (Fase 2); igual que "
            "'Recibos'/'Auditoria', se crea de forma perezosa (lazy) en "
            "su primer uso si 'setup_sheets.py' todavía no se volvió a "
            "ejecutar con este esquema."
        ),
    ),
    "Clientes": DefinicionHoja(
        columnas=[
            "telefono",
            "nombre",
            "canal_origen",
            "fecha_primer_contacto",
            "fecha_ultima_estadia",
            "num_estadias",
            "total_gastado",
            "modalidad_preferida",
            "pieza_preferida",
            "notas",
            "etiqueta",
            "consentimiento_marketing",
            "fecha_consentimiento",
        ],
        validaciones={
            # frecuente/vip: fidelización. moroso/no_arrendar: el agente
            # (Fase 2, §4.3/§6.3) no ofrece disponibilidad a ese número y
            # escala silenciosamente a los dueños; la Web App (F5.6) nunca
            # los incluye como seleccionables en la lista de reactivación
            # aunque cumplan el filtro de inactividad.
            "etiqueta": ["frecuente", "vip", "moroso", "no_arrendar"],
            # Obligatorio antes de cualquier mensaje de campaña (Ley
            # 21.719, técnico §6.5).
            "consentimiento_marketing": ["si", "no"],
        },
        notas=(
            "Hoja declarada en Docs/desarrollo_tecnico.md §3.2 (Fase 4, "
            "F4.2), pero esa historia sigue en Backlog (Docs/TABLERO.md) "
            "al momento de F5.17 (Web App, técnico §6.7): 'Clientes.html' "
            "(F5.6) todavía pinta datos de EJEMPLO, no lee/escribe esta "
            "hoja. Se agrega aquí adelantada, con las columnas EXACTAS de "
            "técnico §3.2, únicamente para dar soporte real a la "
            "funcionalidad nueva de F5.17 'alta de notas de cliente' "
            "(webapp/ClientesServidor.gs, creación perezosa igual que "
            "'Recibos'/'Pagos'/'Multas' si el spreadsheet real ya existía "
            "sin esta hoja). El resto del CRM (lectura real de clientes, "
            "ficha con historial de estadías real, panel de reactivación "
            "con datos reales) sigue pendiente de F5.11/F4.2 — no "
            "confundir esta hoja con que F4.2/F5.11 ya estén 'Hecho'. "
            "'notas' es un campo de texto único (no una hoja de notas "
            "separada): 'agregarNotaCliente' antepone cada nota nueva con "
            "su fecha, separadas por un delimitador, para simular un "
            "historial dentro de una sola celda sin expandir el modelo de "
            "datos del documento técnico."
        ),
    ),
    "Multas": DefinicionHoja(
        columnas=[
            "id_multa",
            "id_reserva",
            "id_pieza",
            "fecha_registro",
            "fecha_multa",
            "monto",
            "motivo",
            "estado",
            "registrado_por",
            "fecha_pago",
        ],
        validaciones={
            # 'pendiente': registrada, aún no paga. 'pagada': el
            # arrendatario la pagó (fecha_pago informada). 'anulada':
            # regla transversal "cancelar, no borrar" (técnico §6.7) — una
            # multa mal registrada nunca se elimina de la hoja, se anula.
            "estado": ["pendiente", "pagada", "anulada"],
        },
        notas=(
            "Subtarea 3/3 de F5.16 (F5.16.c, técnico §6.7, módulo 3): "
            "'multas separadas de recibos'. Antes de esta tarjeta no "
            "existía ningún concepto de multa en el modelo de datos -- "
            "solo 'Recibos' (contraparte de un pago real) y 'Pagos'. Una "
            "multa es un cargo que el dueño aplica a un contrato mensual "
            "(ej. incumplimiento de una política de 'Politicas', daño, "
            "atraso), independiente de si el arrendatario ya pagó o no; "
            "por eso vive en su propia hoja y no como una fila más de "
            "'Recibos' (un recibo siempre representa un pago ya recibido, "
            "una multa no). 'fecha_multa' es la fecha del hecho que la "
            "origina; 'fecha_registro' es la marca de tiempo de alta en el "
            "sistema (mismo patrón que 'Pagos.fecha_registro'/"
            "'fecha_pago'); 'fecha_pago' queda vacía hasta que la multa "
            "pasa a 'pagada'. No genera un folio de 'Recibos' propio: el "
            "histórico combinado (obtenerHistoricoDeContrato, "
            "AlojamientosMensualesServidor.gs) es la vista que junta "
            "recibos + pagos + multas de un contrato en una sola línea de "
            "tiempo, sin necesidad de mezclar sus modelos de datos. La "
            "escribe exclusivamente "
            "'webapp/AlojamientosMensualesServidor.gs' (Apps Script), no "
            "el backend Python (Fase 2); igual que 'Recibos'/'Pagos', se "
            "crea de forma perezosa (lazy) en su primer uso si "
            "'setup_sheets.py' todavía no se volvió a ejecutar con este "
            "esquema."
        ),
    ),
}
