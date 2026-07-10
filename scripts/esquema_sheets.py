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
            # activa / mantención (§3.2). El agente solo ofrece piezas
            # con estado = activa (§4.3, consultar_disponibilidad).
            "estado": ["activa", "mantencion"],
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
        ],
        validaciones={
            "canal": ["airbnb", "booking", "whatsapp", "marketplace", "yapo"],
            "estado": ["prereserva", "confirmada", "finalizada", "cancelada"],
        },
        notas=(
            "La escribe el agente (crear_prereserva, §4.3) y la confirman "
            "los dueños. Registro operacional/contable; la disponibilidad "
            "vive en Calendar, no aquí."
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
}
