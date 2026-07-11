/**
 * Punto de entrada de la Web App de gestión (Google Apps Script, HTML
 * Service). Historia F5.1 — Docs/desarrollo_tecnico.md §6.7.
 *
 * Por ahora sirve únicamente la Guía de Estilo (GuiaDeEstilo.html), que
 * es la validación visual del sistema de diseño "Claude Design" (paleta,
 * tipografía, espaciados y componentes base definidos en Estilos.html).
 * Las pantallas reales de negocio (Piezas/Reservas/Recibos/CRM/Dashboard)
 * llegan con F5.3-F5.7 y reusarán `incluir('Estilos')` de la misma forma.
 *
 * Control de acceso (decisión del PO, 11-Jul-2026 — Opción A, ver
 * README.md "Permisos de acceso"): `appsscript.json` usa
 * `webapp.access: ANYONE` (requisito de la plataforma: Apps Script no
 * ofrece una lista de cuentas individuales a nivel de despliegue fuera
 * de un dominio Workspace), y `doGet` filtra en código con
 * `verificarAcceso_()` antes de servir cualquier contenido: solo las
 * cuentas Google presentes en `CORREOS_AUTORIZADOS` (más abajo) ven la
 * Guía de Estilo; cualquier otra cuenta recibe una página de "Acceso no
 * autorizado". El filtro es fail-closed: si la lista está vacía (estado
 * actual, placeholder) o el correo del visitante no aparece en ella, se
 * deniega.
 */
function doGet(peticion) {
  var correoAutorizado = verificarAcceso_();
  if (!correoAutorizado) {
    return HtmlService.createHtmlOutput(
      '<p style="font-family: sans-serif; padding: 2rem;">' +
        'Acceso no autorizado. Esta aplicación está restringida a las ' +
        'cuentas Google de los dueños del negocio. Si crees que deberías ' +
        'tener acceso, contacta al administrador del sistema.' +
        '</p>'
    ).setTitle('Oasis Bot — Acceso no autorizado');
  }

  return HtmlService.createTemplateFromFile('GuiaDeEstilo')
    .evaluate()
    .setTitle('Oasis Bot — Guía de estilo')
    .setFaviconUrl('https://www.google.com/images/icons/product/sheets-32.png')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1');
}

/**
 * Lista blanca de dueños autorizados a usar la Web App (decisión del PO,
 * 11-Jul-2026 — Opción A). Se mantiene como constante de código (no en
 * Propiedades del Script) para que sea fácil de editar directamente
 * desde el editor de Apps Script sin pasar por Configuración del
 * proyecto.
 *
 * Contiene por ahora solo el correo del Product Owner (agregado
 * 11-Jul-2026); el resto de los dueños lo completa el propio PO
 * directamente en el editor de Apps Script una vez desplegado el
 * proyecto container-bound (dato de negocio, no algo que dev-oasis deba
 * inventar).
 *
 * Ejemplo de cómo debe quedar con más de un dueño:
 *   var CORREOS_AUTORIZADOS = ['duena1@gmail.com', 'dueno2@gmail.com'];
 */
var CORREOS_AUTORIZADOS = [
  'gerson.cordero.x@gmail.com',
  'alojamiento.oasis.pa@gmail.com'
];

/**
 * Verifica si la cuenta Google que hace la petición está en la lista
 * blanca `CORREOS_AUTORIZADOS`. Devuelve el correo (normalizado) si está
 * autorizado, o `null` si no lo está (o si Apps Script no pudo
 * determinar el correo del visitante, o si la lista está vacía).
 *
 * Fail-closed por diseño: cualquier caso ambiguo (sin correo, lista
 * vacía, correo no encontrado) deniega el acceso en vez de permitirlo.
 */
function verificarAcceso_() {
  var correo = Session.getActiveUser().getEmail();
  if (!correo) {
    return null;
  }

  if (!CORREOS_AUTORIZADOS || CORREOS_AUTORIZADOS.length === 0) {
    // Lista todavía vacía (placeholder): se deniega por defecto en vez
    // de dejar pasar a cualquier cuenta Google.
    return null;
  }

  var correoNormalizado = correo.trim().toLowerCase();
  var autorizados = CORREOS_AUTORIZADOS.map(function (correoLista) {
    return correoLista.trim().toLowerCase();
  });

  return autorizados.indexOf(correoNormalizado) !== -1 ? correo : null;
}

/**
 * Helper estándar de Apps Script para componer plantillas HTML a partir
 * de varios archivos .html (patrón oficial recomendado por Google,
 * documentado también en README.md de esta carpeta). Toda página nueva
 * debe usar `<?!= incluir('Estilos'); ?>` dentro de su <head> en vez de
 * declarar CSS propio.
 */
function incluir(nombreArchivo) {
  return HtmlService.createHtmlOutputFromFile(nombreArchivo).getContent();
}
