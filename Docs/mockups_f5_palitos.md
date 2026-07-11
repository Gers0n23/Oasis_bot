# Mockups de baja fidelidad — Web App de gestión (F5.2)

> Insumo de contenido y flujo para F5.1 (sistema de estilo Claude Design). Son diagramas "de palitos": solo estructura, campos y comportamiento — **sin decisiones de color, tipografía ni componentes visuales finales**. Referencia técnica: [`desarrollo_tecnico.md` §6.7](desarrollo_tecnico.md).

Convenciones usadas en los diagramas ASCII:

- `[ Botón ]` = acción/botón
- `( Campo: valor )` = campo editable
- `{Campo: valor}` = campo de solo lectura / bloqueado
- `<chip>` = etiqueta de estado (pill)
- `①②③` = notas de comportamiento, detalladas bajo cada diagrama
- `▨` = celda ocupada (calendario)

---

## 00 — Acceso e inicio

```
┌──────────────────────────────┐
│        Oasis Bot — gestión   │
│                               │
│         ◐ (ícono)            │
│                               │
│  [ ① Ingresar con Google ]   │
│                               │
│  Acceso solo Dueño A / B     │
└──────────────────────────────┘

┌───────────────────────────────────────────┐
│  Menú principal                           │
│  ┌─────────┐ ┌───────────────┐ ┌─────────┐│
│  │ Piezas  │ │ Reservas ②    │ │ Alojam. ││
│  │         │ │ <3 pendientes>│ │         ││
│  └─────────┘ └───────────────┘ └─────────┘│
│  ┌─────────┐ ┌───────────────┐            │
│  │ Clientes│ │ Dashboard     │            │
│  └─────────┘ └───────────────┘            │
└───────────────────────────────────────────┘
```

**Notas:**
1. Autenticación con cuenta Google (personal o compartida, a decidir); no se crean usuarios/contraseña propios.
2. El contador de "pendientes" en Reservas es lo primero que ve el dueño al entrar — es la tarea más frecuente.

---

## 01 — Piezas · Políticas · FAQ

```
┌───────────────┐  ┌─────────────────────────────────────────┐
│ Piezas        │  │ Ficha — P1                               │
│               │  │                                           │
│ P1 <activa>   │  │ (nombre_pieza: Pieza norte)               │
│ P2 <activa>   │  │ (estado: activa ▾)                        │
│ P3 <inactiva> │  │ (tarifa_diaria: $25.000)                  │
│               │  │ (tarifa_finde: $30.000)                   │
│ [+ Agregar]   │  │ {id_calendario: cal_p1_9f3a@...} ①         │
└───────────────┘  │ (link_fotos: drive.../Fotos/P1 ↗)         │
                   │                                           │
                   │ [ Guardar cambios ]  [ Marcar inactiva ② ]│
                   └─────────────────────────────────────────┘

┌───────────────────────────┐  ┌───────────────────────────┐
│ Políticas                 │  │ FAQ                        │
│ (checkin: 15:00)          │  │ pregunta        | respuesta │
│ (checkout: 11:00)         │  │ ¿mascotas?      | No, salvo…│
│ (reglas_convivencia: ...) │  │ ¿estacionam.?   | Sí, 1/pza │
│                           │  │ [+ Agregar pregunta]        │
└───────────────────────────┘  └───────────────────────────┘
```

**Notas:**
1. `id_calendario` es de solo lectura en toda la app: lo escribe el script de aprovisionamiento, nunca el formulario.
2. "Marcar inactiva" reemplaza cualquier "eliminar": si P1 tiene reservas `confirmada`/`prereserva` vigentes, el botón queda deshabilitado con el motivo a la vista.

---

## 02 — Bandeja de reservas

```
┌──────────────────────────────────────────┐  ┌───────────────────────┐
│ Por confirmar (3)                         │  │ Calendario — P1 ②     │
│ huésped        pieza  fechas     canal    │  │  Julio 2026           │
│ M. Rojas       P1     14–17 jul  whatsapp │  │ 1  2  3  ▨  ▨  ▨  7   │
│                 [ ① ✓ Confirmar ] [ ✕ ]   │  │ 8  9 10 11 12 13 14   │
│ Booking #4471  P2     20–22 jul  booking  │  │ ▨  ▨  ▨ 18 19 20 21   │
│                 [ ✓ ] [ ✕ ]                │  │                       │
│ J. Peña        P1     1 ago →    directo  │  │ ▨ = ocupado (espejo   │
│                 [ ✓ ] [ ✕ ]                │  │  de Calendar/iCal)    │
└──────────────────────────────────────────┘  └───────────────────────┘
```

**Notas:**
1. `✓ Confirmar` → `estado=confirmada`, renombra el evento y envía al huésped la dirección exacta. Solo el humano autorizado ejecuta esta acción — el bot nunca confirma solo.
2. El calendario es de solo lectura aquí (espejo); bloquear fechas por mantención se hace desde 01, no arrastrando celdas.

---

## 03 — Alojamientos y recibos

```
┌────────────────────────┐   ┌─────────────────────────────────┐
│ Contrato — P2           │   │ Registrar pago — J. Peña         │
│ J. Peña — Pieza sur      │   │                                   │
│ (inicio: 01-mar-2026)    │   │ (monto: $250.000)                │
│ (fin: 01-mar-2027)        │   │ (fecha de pago: 27-jul-2026)      │
│ (pagado_hasta: 31-jul-26) │   │ (cubre hasta: 31-ago-2026)        │
│   <vence en 4 d.> ①       │   │                                   │
│ [ Registrar pago ]        │   │ [ Generar recibo → ]              │
└────────────────────────┘   └─────────────────────────────────┘

┌──────────────────────────────────────────────────────────┐
│ Recibo — folio 0142 ②                                     │
│ J. Peña · Pieza sur · $250.000 · periodo 01-ago→31-ago-26 │
│ "Comprobante interno de pago — no válido como documento   │
│  tributario"                                               │
│ [ Enviar por correo ]  [ Enviar por WhatsApp ]             │
│ estado: <enviado> → <confirmado (pendiente)>               │
└──────────────────────────────────────────────────────────┘
```

**Notas:**
1. `pagado_hasta` solo puede avanzar: el formulario no permite ingresar una fecha anterior a la actual.
2. El recibo trae folio correlativo y queda en dos estados sucesivos, **enviado** y **confirmado por el arrendatario** (este último al responder por WhatsApp o abrir un link único) — no reemplaza la boleta SII.

---

## 04 — Clientes / CRM

```
┌──────────────────────────────────────────────────────────────────┐
│ Base de clientes (14)                                             │
│ nombre     estadías  última estadía   pieza pref.  etiqueta  mkt  │
│ M. Rojas   4         10-jun-2026      P1          <frecuente> sí  │
│ C. Soto    1         02-ene-2026 ①    P2          <—>         sí  │
│ R. Ibarra  2         18-may-2026      P1          <moroso>    no  │
└──────────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────┐
│ Candidatos a reactivación ②                    │
│ Inactivos 3–6 meses · consentimiento_mkt = sí  │
│ [☑] C. Soto — sin estadía hace 6 meses          │
│ [ Enviar lista a aprobación de los dueños ]     │
└──────────────────────────────────────────────┘
```

**Notas:**
1. Clientes con etiqueta **moroso** / **no_arrendar** no son seleccionables en la lista de reactivación, aunque cumplan el filtro de inactividad.
2. La app solo prepara y aprueba la lista; el envío real de la campaña sigue las reglas de plantilla "marketing" de Meta y el consentimiento de la Ley 21.719 — nunca se dispara sola.

---

## 05 — Dashboard

```
┌───────────┐ ┌───────────────┐ ┌───────────┐ ┌───────────┐
│ Ocupación │ │ Ingresos netos│ │ Gastos    │ │ Neto      │
│  78%      │ │ $1.240.000    │ │ $180.000  │ │ $1.060.000│
└───────────┘ └───────────────┘ └───────────┘ └───────────┘

┌───────────────────────────────────┐  ┌──────────────────────┐
│ Ingresos netos por pieza/canal ①   │  │ Gasto LLM por modelo②│
│                                     │  │ modelo       costo   │
│  ▂▄  ▂▃  ▆▇  ▂▂                    │  │ Haiku 4.5    $1,80    │
│  P1  P1  P2  P3                    │  │ DeepSeek-V3  $0,90    │
│  air dir men boo                   │  │                       │
└───────────────────────────────────┘  └──────────────────────┘
```

**Notas:**
1. Mismos datos que el reporte semanal de WhatsApp a los dueños (§6.2) — el dashboard no agrega una fuente nueva, solo los visualiza.
2. El panel de gasto LLM alimenta la decisión de F2.8 (Modo Copiloto A/B): qué modelo usar en producción.

---

## Resumen de reglas de integridad transversales

Válidas en las 6 pantallas (detalle en `desarrollo_tecnico.md` §6.7):

- Cancelar, no borrar: ninguna acción elimina filas de `Reservas` o `Piezas`; solo cambia `estado`.
- Anti-huérfanos: no se puede referenciar un `id_pieza` inexistente ni desactivar una pieza con reservas vigentes.
- Columnas técnicas (`id_calendario`, `id_reserva`, timestamps) de solo lectura para el usuario.
- Un pago solo puede avanzar `pagado_hasta`, nunca retrocederlo.
