/**
 * Log de auditoría base de la Web App (Docs/desarrollo_tecnico.md §6.7,
 * "Acceso y permisos": "Toda acción queda en un log de auditoría (quién,
 * qué, cuándo)"). Historia F5.8 — primera escritura real del proyecto
 * Web App sobre el spreadsheet. Se centraliza en este archivo porque
 * toda tarjeta de integración posterior (F5.9-F5.12: Reservas,
 * Alojamientos, Clientes, Dashboard) reutiliza el mismo mecanismo para
 * sus propias escrituras — no cada módulo debe reinventar su propio
 * log.
 */

var NOMBRE_HOJA_AUDITORIA_ = 'Auditoria';
var ENCABEZADOS_AUDITORIA_ = ['fecha', 'usuario', 'accion', 'detalle'];

/**
 * Devuelve la hoja `Auditoria`, creándola si todavía no existe.
 *
 * Nota de implementación (F5.8): la hoja `Auditoria` NO forma parte del
 * esquema original que crea `scripts/setup_sheets.py`
 * (`scripts/esquema_sheets.py`, Fase 1) porque es exclusiva de la Web
 * App (Fase 5), no del backend de WhatsApp (Fase 2). Se declaró también
 * en `scripts/esquema_sheets.py` para que quede documentada como parte
 * del modelo de datos y quede creada con protección de encabezado si el
 * PO vuelve a ejecutar `setup_sheets.py`; este helper la crea de forma
 * perezosa (lazy) la primera vez que se escribe desde la Web App, para
 * que F5.8 no dependa de que el PO re-ejecute ese script antes de poder
 * usarse.
 */
function hojaAuditoria_() {
  var libro = SpreadsheetApp.getActiveSpreadsheet();
  var hoja = libro.getSheetByName(NOMBRE_HOJA_AUDITORIA_);
  if (!hoja) {
    hoja = libro.insertSheet(NOMBRE_HOJA_AUDITORIA_);
    hoja.appendRow(ENCABEZADOS_AUDITORIA_);
    hoja.setFrozenRows(1);
  }
  return hoja;
}

/**
 * Registra una acción en el log de auditoría: quién (correo autenticado
 * real vía `Session.getActiveUser()`, nunca un valor recibido del
 * cliente — no es confiable), qué (nombre de acción corto en
 * snake_case + detalle libre) y cuándo (timestamp del servidor, no del
 * cliente).
 *
 * Nunca lanza una excepción hacia quien la llama: un fallo al auditar
 * (ej. cuota de Sheets agotada) no debe impedir que la operación de
 * negocio que ya se ejecutó se reporte como exitosa al usuario, pero sí
 * queda registrado en el log de ejecución de Apps Script para
 * diagnóstico.
 */
function registrarAuditoria_(accion, detalle) {
  try {
    var correo = Session.getActiveUser().getEmail() || '(correo no disponible)';
    hojaAuditoria_().appendRow([new Date(), correo, accion, detalle || '']);
  } catch (error) {
    Logger.log('No se pudo registrar auditoría de "' + accion + '": ' + error);
  }
}

/**
 * Guardia de acceso para funciones de servidor invocadas vía
 * `google.script.run`.
 *
 * Importante: `doGet` (Codigo.gs) ya filtra qué PÁGINA HTML se sirve
 * con `verificarAcceso_()` (F5.1), pero `google.script.run` expone
 * funciones globales del proyecto de Apps Script directamente al
 * cliente — no vuelve a pasar por `doGet`. Cada función de
 * lectura/escritura sensible sobre el spreadsheet real debe verificar
 * acceso por sí misma para mantener el mismo criterio fail-closed ya
 * usado en F5.1 (nunca asumir que "si llegó hasta aquí es porque pasó
 * por doGet"). Lanza una excepción (que Apps Script propaga al
 * `withFailureHandler` del cliente) si el correo activo no está en
 * `CORREOS_AUTORIZADOS`.
 */
function requerirAcceso_() {
  var correo = verificarAcceso_();
  if (!correo) {
    throw new Error('Acceso no autorizado.');
  }
  return correo;
}
