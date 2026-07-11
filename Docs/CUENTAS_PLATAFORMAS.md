# Catastro de cuentas — Alojamiento El Oasis

**Documento de gobernanza** — versión 1.0 — julio 2026

> Registro de las cuentas oficiales del negocio en cada plataforma (Google, Facebook, Instagram, Meta Business, WhatsApp Cloud API). Se va completando a medida que se crea cada cuenta. **No se guardan contraseñas ni tokens en este documento** — solo IDs, estados y referencia a dónde vive cada credencial real (gestor de contraseñas o Secret Manager). Ligado a la historia [F2.1](TABLERO.md) y a la Fase 0 de [negocio_arriendo_piezas.md](negocio_arriendo_piezas.md).

**Convención de estado:** ⬜ Pendiente / 🔄 En progreso / ✅ Completo

---

## 1. Google (`alojamiento.oasis.pa@gmail.com`)

**Estado:** 🔄 En progreso

| Campo | Valor |
| --- | --- |
| Correo | `alojamiento.oasis.pa@gmail.com` |
| Fecha de creación | |
| Teléfono de recuperación | |
| Correo alternativo de recuperación | |
| Verificación en 2 pasos | ⬜ Pendiente de activar / método: |
| Administradores con acceso a la cuenta | |
| Dónde se guarda la contraseña | |

**Servicios en uso**

| Servicio | Detalle |
| --- | --- |
| Gmail | |
| Google Drive | |
| Google Calendar | Calendarios por pieza (ver [desarrollo_tecnico.md](desarrollo_tecnico.md)) |
| Google Sheets | Planilla operativa (Piezas, Políticas, FAQ, Reservas, Escalamientos, Métricas) |
| Google Cloud Console | Project ID: <br> Billing Account ID: <br> Service Account(s) (F1.3): |

**Notas**

-

---

## 2. Facebook — Página "Alojamiento El Oasis"

**Estado:** ⬜ Pendiente

| Campo | Valor |
| --- | --- |
| URL de la Página | |
| Page ID | |
| Categoría | |
| Fecha de creación | |
| Administradores (perfiles y rol) | |
| Vinculada a Business Manager ID | (ver sección 4) |

**Notas**

-

---

## 3. Instagram (cuenta profesional)

**Estado:** ⬜ Pendiente

| Campo | Valor |
| --- | --- |
| @usuario | |
| Tipo de cuenta | Profesional / Empresa |
| Correo asociado | `alojamiento.oasis.pa@gmail.com` |
| Vinculada a Página de Facebook | ⬜ Sí / No |
| Administradores | |

**Notas**

-

---

## 4. Meta Business Manager

**Estado:** ⬜ Pendiente

| Campo | Valor |
| --- | --- |
| Nombre del Business Manager | |
| Business Manager ID | |
| Correo asociado | `alojamiento.oasis.pa@gmail.com` |
| Estado de verificación del negocio | ⬜ Pendiente / En revisión / Verificado |
| Documentos usados para verificar | |
| Activos vinculados | Página de Facebook (§2), Instagram (§3), WABA (§5) |
| Administradores / System Users | |

**Notas**

-

---

## 5. WhatsApp Cloud API (Meta for Developers)

**Estado:** ⬜ Pendiente — bloqueado por pasos manuales previos (§2, §3, §4)

| Campo | Valor |
| --- | --- |
| Nombre de la App | |
| App ID | |
| WABA ID | |
| Phone Number ID | |
| Número de teléfono dedicado | |
| Token permanente (System User) | Referencia en Secret Manager: |
| VERIFY_TOKEN | Referencia en Secret Manager: |
| Estado | ⬜ Sandbox de prueba / Producción |

**Notas**

-

---

## Historial de cambios

| Fecha | Cambio |
| --- | --- |
| 11-Jul-2026 | Creación del documento. Cuenta Google `alojamiento.oasis.pa@gmail.com` en uso, resto de campos pendientes de completar. |
