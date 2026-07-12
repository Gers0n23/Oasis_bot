/**
 * Punto de entrada de la Web App de gestión (Google Apps Script, HTML
 * Service). Historia F5.1 — Docs/desarrollo_tecnico.md §6.7.
 *
 * Enruta por el parámetro de query `pagina` (patrón estándar de Apps
 * Script para Web Apps multi-página: no hay enrutador de cliente, la
 * "navegación" son enlaces reales `<a href="...">?pagina=x"
 * target="_top">` que vuelven a pedirle a `doGet` la página siguiente —
 * ver `Navegacion.html` y la nota de implementación F5.3 en
 * `webapp/README.md`). `PAGINAS_` mapea el valor de query al nombre del
 * archivo .html a evaluar; si `pagina` no viene o no está en el mapa, se
 * sirve `dashboard` (pantalla de inicio tras el ingreso, igual que en el
 * mockup de referencia).
 *
 * Control de acceso (decisión del PO, 11-Jul-2026 — Opción A, ver
 * README.md "Permisos de acceso"): `appsscript.json` usa
 * `webapp.access: ANYONE` (requisito de la plataforma: Apps Script no
 * ofrece una lista de cuentas individuales a nivel de despliegue fuera
 * de un dominio Workspace), y `doGet` filtra en código con
 * `verificarAcceso_()` antes de servir cualquier contenido: solo las
 * cuentas Google presentes en `CORREOS_AUTORIZADOS` (más abajo) ven la
 * app; cualquier otra cuenta recibe una página de "Acceso no
 * autorizado". El filtro es fail-closed: si la lista está vacía (estado
 * actual, placeholder) o el correo del visitante no aparece en ella, se
 * deniega. La verificación corre en CADA petición `doGet`, incluida
 * cada navegación entre páginas — no hay forma de "saltarse" el guardia
 * cambiando el query param.
 */
var PAGINAS_ = {
  dashboard: { archivo: 'Dashboard', titulo: 'Oasis Bot — Dashboard' },
  // Corrección de diseño (11-Jul-2026, técnico §6.7): F5.15/F5.16.a habían
  // fusionado "Piezas"/"Políticas y FAQ" y "Reservas por día"/"Alojamientos
  // Mensuales" en dos pantallas combinadas con acordeones de CONTENIDO
  // (`Configuraciones.html`, `Alojamientos.html`). El PO aclaró que el
  // desplegable pedido va en el SIDEBAR de navegación (`Navegacion.html`),
  // no en el contenido: cada sección vuelve a ser una página real y
  // distinta. `configuraciones` y `alojamientos` ya NO son claves de
  // página — son solo etiquetas visuales de grupo en el sidebar (ver
  // Navegacion.html). `Configuraciones.html`/`Alojamientos.html` (los
  // archivos combinados) quedan retirados del mapa, marcados "RETIRADO"
  // en su cabecera, igual criterio que ya se aplicó antes a Piezas.html/
  // Reservas.html — ver decisión completa en webapp/README.md.
  piezas: { archivo: 'Piezas', titulo: 'Oasis Bot — Piezas' },
  'politicas-faq': { archivo: 'PoliticasFaq', titulo: 'Oasis Bot — Políticas y FAQ' },
  reservas: { archivo: 'Reservas', titulo: 'Oasis Bot — Reservas por día' },
  'alojamientos-mensuales': { archivo: 'AlojamientosMensuales', titulo: 'Oasis Bot — Alojamientos Mensuales' },
  clientes: { archivo: 'Clientes', titulo: 'Oasis Bot — Clientes' }
  // F5.18: se retira la clave `guia` (Guía de Estilo, F5.1) — ya cumplió
  // su función de validar el sistema de diseño y no forma parte del
  // flujo real de negocio; el archivo se elimina del repo.
};
var PAGINA_POR_DEFECTO_ = 'dashboard';

function doGet(peticion) {
  var correoAutorizado = verificarAcceso_();
  if (!correoAutorizado) {
    var correoVisitante = Session.getActiveUser().getEmail() || '';
    var plantillaAcceso = HtmlService.createTemplateFromFile('Acceso');
    plantillaAcceso.correoActivo = correoVisitante;
    plantillaAcceso.urlBase = ScriptApp.getService().getUrl();
    return plantillaAcceso
      .evaluate()
      .setTitle('Oasis Bot — Acceso no autorizado')
      .addMetaTag('viewport', 'width=device-width, initial-scale=1');
  }

  var clavePagina = (peticion && peticion.parameter && peticion.parameter.pagina) || PAGINA_POR_DEFECTO_;
  var pagina = PAGINAS_[clavePagina] || PAGINAS_[PAGINA_POR_DEFECTO_];
  var claveActiva = PAGINAS_[clavePagina] ? clavePagina : PAGINA_POR_DEFECTO_;

  var plantilla = HtmlService.createTemplateFromFile(pagina.archivo);
  // Variables disponibles dentro de cada página vía scriptlets `<?= ... ?>`
  // y que cada página reenvía a `incluir('Navegacion', {...})` para pintar
  // la barra lateral compartida (ver Navegacion.html).
  plantilla.paginaActiva = claveActiva;
  plantilla.urlBase = ScriptApp.getService().getUrl();
  plantilla.correoActivo = correoAutorizado;

  return plantilla
    .evaluate()
    .setTitle(pagina.titulo)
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
 *
 * Extensión aditiva (F5.3, no rompe el uso existente `incluir('Estilos')`):
 * acepta un segundo parámetro opcional `datos` (objeto plano). Si viene,
 * el parcial se evalúa como plantilla propia (con sus propios scriptlets
 * `<?= ... ?>`/`<?!= ... ?>`) en vez de insertarse como HTML estático —
 * lo usa `Navegacion.html` para resaltar el item activo y construir los
 * enlaces reales de navegación (`urlBase` + `?pagina=...`) sin duplicar
 * el markup del sidebar en cada página de negocio (F5.3-F5.7).
 *
 * `datos` se expone a la plantilla incluida como una única propiedad
 * `plantilla.datos` (en vez de recorrer sus claves con `for...in` y
 * asignar cada una como propiedad suelta del `HtmlTemplate`): es el
 * patrón documentado por Google para pasar variables a una plantilla
 * evaluada dentro de otra (ver "Templated HTML" en la guía oficial de
 * Apps Script) y evita depender de asignación dinámica de propiedades
 * sobre un objeto host de Apps Script, que no está garantizada de la
 * misma forma que sobre un objeto JS plano.
 */
function incluir(nombreArchivo, datos) {
  if (datos) {
    var plantilla = HtmlService.createTemplateFromFile(nombreArchivo);
    plantilla.datos = datos;
    return plantilla.evaluate().getContent();
  }
  return HtmlService.createHtmlOutputFromFile(nombreArchivo).getContent();
}
