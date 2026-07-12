/**
 * Funciones de servidor (Apps Script) para la vista de Clientes/CRM.
 * Historia F5.17 — Docs/desarrollo_tecnico.md §6.7 (módulo 4) y §3.2
 * (hoja `Clientes`).
 *
 * IMPORTANTE — alcance real de esta tarjeta (léase antes de asumir que
 * el CRM ya tiene backend real): F5.17 es una tarjeta de "fix de UI +
 * una funcionalidad nueva puntual", NO el backend real de Clientes/CRM
 * (eso es F5.11, todavía en Backlog al momento de esta tarjeta, ver
 * Docs/TABLERO.md). `Clientes.html` sigue pintando `CLIENTES_EJEMPLO`
 * (datos de ejemplo estáticos) para la tabla, el detalle y el panel de
 * reactivación. La ÚNICA escritura real de este archivo es
 * `agregarNotaCliente`, que persiste en la hoja `Clientes` (agregada a
 * `scripts/esquema_sheets.py` en esta misma tarjeta, adelantada de F4.2
 * solo para dar soporte a esta función — ver la nota de esa hoja en el
 * esquema). Mismo patrón de creación perezosa que `hojaRecibos_`/
 * `hojaPagos_`/`hojaMultas_` (`AlojamientosMensualesServidor.gs`,
 * F5.16.b/c): si el spreadsheet real ya existía sin la hoja `Clientes`,
 * se crea sola en el primer uso.
 *
 * Diseño de "notas" (técnico §3.2: `Clientes.notas` es UNA sola columna
 * de texto, no una hoja de notas separada con una fila por nota): en vez
 * de expandir el modelo de datos del documento técnico, cada nota nueva
 * se antepone (más reciente primero) al contenido ya existente de la
 * celda, con su fecha y quién la registró, separada por el delimitador
 * `NOTA_DELIMITADOR_`. `obtenerNotasCliente_` hace el parseo inverso
 * para que el cliente (`Clientes.html`) pinte una lista de notas con
 * fecha, igual que ya simulaba `CLIENTES_EJEMPLO[].notas` (F5.6).
 *
 * Regla transversal "cancelar, no borrar" (técnico §6.7): esta tarjeta
 * no expone ninguna forma de editar o eliminar una nota ya guardada
 * (no hay `deleteRow` ni reescritura de una nota existente) — solo alta
 * (append). Si a futuro se requiere corregir una nota mal escrita, el
 * patrón correcto es agregar una nota nueva que la aclare/corrija,
 * nunca borrar la anterior (mismo criterio que `anularMulta`, F5.16.c).
 *
 * Toda escritura real pasa por `registrarAuditoria_()` (Auditoria.gs).
 *
 * ---------------------------------------------------------------------
 * F5.11 — backend real de Clientes/CRM (técnico §6.7, módulo 4 y §6.3).
 * Agrega a este mismo archivo la lectura real que reemplaza
 * `CLIENTES_EJEMPLO` de `Clientes.html`: lista de clientes, ficha con
 * historial de estadías y panel de reactivación con datos reales.
 * Reutiliza de otros archivos del mismo proyecto (mismo scope global,
 * no se redeclaran aquí): `NOMBRE_HOJA_RESERVAS_`/`obtenerHoja_`/
 * `leerHojaComoObjetos_` (`PiezasServidor.gs`), `aFecha_`/
 * `formatearFechaISO_` (`ReservasServidor.gs`), `normalizarId_`
 * (`AlojamientosMensualesServidor.gs`).
 *
 * **Decisión técnica no cubierta por el diseño original** (F4.2, que
 * definiría cómo se mantienen `num_estadias`/`total_gastado`/
 * `fecha_ultima_estadia`/`pieza_preferida` de `Clientes`, sigue en
 * Backlog al momento de esta tarjeta): en vez de confiar en esas
 * columnas de la hoja `Clientes` — hoy sin ningún proceso que las
 * mantenga al día, porque la única escritura real existente
 * (`agregarNotaCliente`, F5.17) nunca las toca — esta tarjeta las
 * **calcula en el servidor a partir de `Reservas`** (fuente de verdad
 * real de qué estadías ocurrieron), cruzando por `telefono`. Se
 * consideran "estadía real" las reservas con `estado` `confirmada` o
 * `finalizada` (una `prereserva` todavía no es una estadía; una
 * `cancelada` nunca lo fue). El resto de columnas de `Clientes`
 * (`etiqueta`, `consentimiento_marketing`, `notas`) sí se leen
 * directamente de la hoja, porque son datos que solo un humano decide
 * (protección/consentimiento), no derivables de `Reservas`. La lista de
 * clientes es la UNIÓN de teléfonos presentes en `Reservas` (aunque
 * todavía no tengan fila en `Clientes`) y teléfonos con fila en
 * `Clientes` (aunque todavía no tengan ninguna estadía real, p. ej. un
 * lead que ya recibió una nota vía F5.17). Cuando F4.2 exista y
 * mantenga esas columnas de forma proactiva (p. ej. vía la tool
 * `ficha_cliente` del agente), este cálculo derivado seguirá siendo
 * correcto igual — simplemente pasará a coincidir con lo que F4.2
 * hubiera escrito.
 */

var NOMBRE_HOJA_CLIENTES_ = 'Clientes';
var ENCABEZADOS_CLIENTES_ = [
  'telefono', 'nombre', 'canal_origen', 'fecha_primer_contacto',
  'fecha_ultima_estadia', 'num_estadias', 'total_gastado',
  'modalidad_preferida', 'pieza_preferida', 'notas', 'etiqueta',
  'consentimiento_marketing', 'fecha_consentimiento'
];

// Separador entre notas dentro de la misma celda `notas` (ver nota de
// cabecera del archivo). Deliberadamente poco común en texto libre para
// no partir una nota real por accidente.
var NOTA_DELIMITADOR_ = '\n---\n';

/** Devuelve la hoja `Clientes`, creándola de forma perezosa si no existe
 * todavía (mismo patrón que `hojaRecibos_`/`hojaPagos_`/`hojaMultas_` de
 * `AlojamientosMensualesServidor.gs`) — ver nota de aprovisionamiento en
 * `scripts/esquema_sheets.py`. */
function hojaClientes_() {
  var libro = SpreadsheetApp.getActiveSpreadsheet();
  var hoja = libro.getSheetByName(NOMBRE_HOJA_CLIENTES_);
  if (!hoja) {
    hoja = libro.insertSheet(NOMBRE_HOJA_CLIENTES_);
    hoja.appendRow(ENCABEZADOS_CLIENTES_);
    hoja.setFrozenRows(1);
  }
  return hoja;
}

function ubicarFilaCliente_(telefono) {
  var hoja = hojaClientes_();
  var lectura = leerHojaComoObjetos_(hoja);
  var telefonoBuscado = normalizarId_(telefono);
  var filaObjeto = lectura.filas.filter(function (c) {
    return normalizarId_(c.telefono) === telefonoBuscado;
  })[0];
  return { hoja: hoja, lectura: lectura, filaObjeto: filaObjeto };
}

function guardarFilaCliente_(hoja, lectura, filaObjeto) {
  var filaValores = lectura.encabezados.map(function (col) {
    return filaObjeto[col] !== undefined ? filaObjeto[col] : '';
  });
  hoja.getRange(filaObjeto._fila, 1, 1, lectura.encabezados.length).setValues([filaValores]);
}

/**
 * Parsea el contenido de `Clientes.notas` (texto con notas separadas por
 * `NOTA_DELIMITADOR_`, cada una con el prefijo `[fecha | registrado_por]
 * texto`) a una lista de objetos `{fecha, registradoPor, texto}`, más
 * reciente primero (ya vienen antepuestas en ese orden por
 * `agregarNotaCliente`, no hace falta reordenar).
 */
function obtenerNotasCliente_(notasCrudas) {
  if (!notasCrudas) return [];
  return String(notasCrudas).split(NOTA_DELIMITADOR_).filter(function (bloque) {
    return bloque.trim().length > 0;
  }).map(function (bloque) {
    var coincidencia = /^\[(.+?) \| (.*?)\] ([\s\S]*)$/.exec(bloque);
    if (!coincidencia) {
      // Nota antigua/formato libre (ej. escrita a mano directo en la
      // hoja, sin pasar por agregarNotaCliente): se muestra igual, sin
      // fecha/autor reconocibles, en vez de perderla.
      return { fecha: '', registradoPor: '', texto: bloque };
    }
    return { fecha: coincidencia[1], registradoPor: coincidencia[2], texto: coincidencia[3] };
  });
}

/**
 * `google.script.run.obtenerNotasCliente(telefono)` — notas existentes
 * de un cliente identificado por teléfono, más reciente primero. Si el
 * cliente todavía no tiene fila en `Clientes` (típico mientras F5.11/F4.2
 * no estén Hecho y la ficha siga viniendo de `CLIENTES_EJEMPLO`), devuelve
 * una lista vacía en vez de lanzar error — "sin notas" es un estado
 * válido, no una falla.
 */
function obtenerNotasCliente(telefono) {
  requerirAcceso_();
  if (!telefono) {
    throw new Error('Falta el teléfono del cliente.');
  }
  var ubicacion = ubicarFilaCliente_(telefono);
  if (!ubicacion.filaObjeto) return [];
  return obtenerNotasCliente_(ubicacion.filaObjeto.notas);
}

/**
 * `google.script.run.agregarNotaCliente(datos)` — alta de una nota de
 * cliente (F5.17, única funcionalidad nueva real de esta tarjeta).
 * `datos = {telefono, nombre, texto}`. Si el cliente no tiene fila
 * todavía en `Clientes` (caso esperado mientras F5.11/F4.2 sigan
 * pendientes), crea una fila mínima con `telefono`/`nombre` y
 * `fecha_primer_contacto` de hoy, en vez de rechazar la operación —
 * "alta de nota" no debería depender de que el CRM real ya esté
 * poblado. Nunca sobrescribe una nota anterior: antepone (regla
 * "cancelar, no borrar", técnico §6.7 — aquí no hay nada que anular,
 * pero el mismo espíritu de "nunca perder historial" aplica).
 *
 * `LockService.getScriptLock()` (mismo patrón que `registrarPago`/
 * `crearContratoMensual`): dos clicks casi simultáneos en "Guardar nota"
 * no deben pisarse la escritura del uno al otro sobre la misma celda.
 */
function agregarNotaCliente(datos) {
  requerirAcceso_();
  if (!datos || !datos.telefono || !datos.texto || !datos.texto.trim()) {
    throw new Error('Faltan campos obligatorios (telefono, texto).');
  }

  var candado = LockService.getScriptLock();
  candado.waitLock(10000);
  try {
    return agregarNotaCliente_bloqueado_(datos);
  } finally {
    candado.releaseLock();
  }
}

function agregarNotaCliente_bloqueado_(datos) {
  var correo = requerirAcceso_();
  var ubicacion = ubicarFilaCliente_(datos.telefono);
  var ahora = Utilities.formatDate(new Date(), Session.getScriptTimeZone() || 'America/Santiago', 'yyyy-MM-dd HH:mm:ss');
  var notaFormateada = '[' + ahora + ' | ' + correo + '] ' + datos.texto.trim();

  if (!ubicacion.filaObjeto) {
    // Cliente sin fila real todavía (ver nota de cabecera de la
    // función): se crea una fila mínima, el resto de columnas del CRM
    // real (num_estadias, total_gastado, etc.) quedan vacías hasta que
    // F5.11/F4.2 las completen.
    var nuevaFila = {
      telefono: datos.telefono,
      nombre: datos.nombre || '',
      fecha_primer_contacto: Utilities.formatDate(new Date(), Session.getScriptTimeZone() || 'America/Santiago', 'yyyy-MM-dd'),
      notas: notaFormateada,
      consentimiento_marketing: ''
    };
    var filaValores = ubicacion.lectura.encabezados.map(function (col) {
      return nuevaFila[col] !== undefined ? nuevaFila[col] : '';
    });
    ubicacion.hoja.appendRow(filaValores);
  } else {
    var cliente = ubicacion.filaObjeto;
    cliente.notas = cliente.notas ? notaFormateada + NOTA_DELIMITADOR_ + cliente.notas : notaFormateada;
    guardarFilaCliente_(ubicacion.hoja, ubicacion.lectura, cliente);
  }

  registrarAuditoria_('agregar_nota_cliente', datos.telefono + ' — ' + (datos.nombre || '') + ': ' + datos.texto.trim());

  return obtenerNotasCliente_(agregarNotaCliente_leerNotasActuales_(datos.telefono));
}

/** Re-lee la celda `notas` recién guardada (en vez de reusar la variable
 * en memoria) para que el valor devuelto al cliente sea siempre el que
 * realmente quedó persistido. */
function agregarNotaCliente_leerNotasActuales_(telefono) {
  var ubicacion = ubicarFilaCliente_(telefono);
  return ubicacion.filaObjeto ? ubicacion.filaObjeto.notas : '';
}

// -------------------------------------------------------------------
// F5.11 — lectura real para la lista de clientes, la ficha con
// historial de estadías y el panel de reactivación. Ver nota de
// cabecera del archivo ("Decisión técnica no cubierta por el diseño
// original") para el porqué de calcular num_estadias/total_gastado/
// fecha_ultima_estadia/pieza_preferida a partir de `Reservas` en vez de
// leerlos directo de `Clientes`.
// -------------------------------------------------------------------

// Solo estas dos cuentan como "estadía real" (técnico §3.2): una
// `prereserva` todavía puede caerse, una `cancelada` nunca ocurrió.
var ESTADOS_RESERVA_ESTADIA_REAL_ = ['confirmada', 'finalizada'];

/**
 * Meses completos transcurridos entre `fecha` (Date o texto ISO) y hoy.
 * Redondea hacia abajo (ej. 3 meses y 20 días => 3), mismo criterio que
 * usa el filtro de reactivación (técnico §6.3: "inactivos 3-6 meses").
 * Devuelve `null` si `fecha` no es interpretable (nunca tuvo estadía).
 */
function calcularMesesInactivo_(fecha) {
  if (!fecha) return null;
  var d = aFecha_(fecha);
  if (isNaN(d.getTime())) return null;
  var ahora = new Date();
  var meses = (ahora.getFullYear() - d.getFullYear()) * 12 + (ahora.getMonth() - d.getMonth());
  if (ahora.getDate() < d.getDate()) meses -= 1;
  return Math.max(meses, 0);
}

/**
 * Lee `Reservas` completa y agrupa por `telefono` (normalizado) las
 * reservas que cuentan como estadía real (`ESTADOS_RESERVA_ESTADIA_REAL_`),
 * calculando por cliente: lista de estadías (más reciente primero),
 * número de estadías, total gastado (suma de `monto`), fecha de la
 * última estadía (Date) y pieza preferida (la más repetida; empate =
 * gana la primera encontrada). Devuelve `{telefonoNormalizado: {...}}`.
 */
function calcularHistorialEstadiasPorTelefono_() {
  var reservas = leerHojaComoObjetos_(obtenerHoja_(NOMBRE_HOJA_RESERVAS_)).filas;
  var historial = {};

  reservas.forEach(function (r) {
    if (ESTADOS_RESERVA_ESTADIA_REAL_.indexOf(r.estado) === -1) return;
    var telefonoNormalizado = normalizarId_(r.telefono);
    if (!telefonoNormalizado) return;

    if (!historial[telefonoNormalizado]) {
      historial[telefonoNormalizado] = {
        telefono: r.telefono,
        nombreHuesped: '',
        estadias: [],
        numEstadias: 0,
        totalGastado: 0,
        fechaUltimaEstadia: null,
        piezas: {}
      };
    }
    var h = historial[telefonoNormalizado];

    var fechaInicio = formatearFechaISO_(r.fecha_inicio);
    var fechaFin = formatearFechaISO_(r.fecha_fin);
    var monto = Number(r.monto) || 0;

    h.estadias.push({
      fechas: (fechaInicio || '?') + ' → ' + (fechaFin || '?'),
      fechaFinOrden: fechaFin,
      pieza: r.id_pieza,
      monto: monto,
      canal: r.canal
    });
    h.numEstadias += 1;
    h.totalGastado += monto;
    if (r.id_pieza) {
      h.piezas[r.id_pieza] = (h.piezas[r.id_pieza] || 0) + 1;
    }

    var finDate = aFecha_(r.fecha_fin);
    if (!isNaN(finDate.getTime()) && (!h.fechaUltimaEstadia || finDate > h.fechaUltimaEstadia)) {
      h.fechaUltimaEstadia = finDate;
      // Nombre más reciente visto en Reservas -- útil si `Clientes.nombre`
      // todavía está vacío (cliente sin fila propia, ver más abajo).
      h.nombreHuesped = r.nombre_huesped || h.nombreHuesped;
    }
  });

  Object.keys(historial).forEach(function (telefonoNormalizado) {
    var h = historial[telefonoNormalizado];
    h.estadias.sort(function (a, b) {
      return (b.fechaFinOrden || '').localeCompare(a.fechaFinOrden || '');
    });
    var piezaPreferida = '';
    var maxRepeticiones = 0;
    Object.keys(h.piezas).forEach(function (idPieza) {
      if (h.piezas[idPieza] > maxRepeticiones) {
        maxRepeticiones = h.piezas[idPieza];
        piezaPreferida = idPieza;
      }
    });
    h.piezaPreferida = piezaPreferida;
  });

  return historial;
}

/**
 * Construye la lista real de clientes: unión de teléfonos con fila en
 * `Clientes` (etiqueta/consentimiento/notas — dato humano, no derivable)
 * y teléfonos vistos en `Reservas` (historial de estadías real, ver
 * `calcularHistorialEstadiasPorTelefono_`). Cada objeto queda listo para
 * pintar tanto la tabla como la ficha de detalle (incluye `estadias` y
 * `notas` ya parseadas).
 */
function construirListaClientes_() {
  var historialPorTelefono = calcularHistorialEstadiasPorTelefono_();
  var filasClientes = leerHojaComoObjetos_(hojaClientes_()).filas;

  var porTelefono = {};
  filasClientes.forEach(function (c) {
    var telefonoNormalizado = normalizarId_(c.telefono);
    if (!telefonoNormalizado) return;
    porTelefono[telefonoNormalizado] = {
      telefono: c.telefono,
      nombre: c.nombre || '',
      etiqueta: c.etiqueta || '',
      // Se normaliza a booleano aquí (en vez de dejar el texto crudo
      // "si"/"no" del desplegable de Sheets, técnico §3.2) para que
      // `Clientes.html` reutilice tal cual `badgeConsentimiento()`/el
      // filtro de reactivación ya escritos en F5.6/F5.17 sobre datos de
      // EJEMPLO (que ya usaban booleano) sin tener que tocar esa lógica.
      consentimiento_marketing: normalizarId_(c.consentimiento_marketing).toLowerCase() === 'si',
      notas: obtenerNotasCliente_(c.notas)
    };
  });

  // Teléfonos con estadías reales pero sin fila propia todavía en
  // `Clientes` (esperable: F4.2, que crearía esa fila proactivamente al
  // primer contacto, sigue en Backlog) -- se agregan igual, sin
  // etiqueta/consentimiento (ambos requieren decisión humana explícita).
  Object.keys(historialPorTelefono).forEach(function (telefonoNormalizado) {
    if (!porTelefono[telefonoNormalizado]) {
      porTelefono[telefonoNormalizado] = {
        telefono: historialPorTelefono[telefonoNormalizado].telefono,
        nombre: '',
        etiqueta: '',
        consentimiento_marketing: false,
        notas: []
      };
    }
  });

  return Object.keys(porTelefono).map(function (telefonoNormalizado) {
    var base = porTelefono[telefonoNormalizado];
    var h = historialPorTelefono[telefonoNormalizado];
    return {
      telefono: base.telefono,
      nombre: base.nombre || (h && h.nombreHuesped) || base.telefono,
      num_estadias: h ? h.numEstadias : 0,
      total_gastado: h ? h.totalGastado : 0,
      fecha_ultima_estadia: h && h.fechaUltimaEstadia ? formatearFechaISO_(h.fechaUltimaEstadia) : '',
      pieza_preferida: h ? h.piezaPreferida : '',
      etiqueta: base.etiqueta,
      consentimiento_marketing: base.consentimiento_marketing,
      inactivaMeses: h && h.fechaUltimaEstadia ? calcularMesesInactivo_(h.fechaUltimaEstadia) : null,
      estadias: h ? h.estadias : [],
      notas: base.notas
    };
  });
}

/**
 * `google.script.run.obtenerClientes()` — reemplaza `CLIENTES_EJEMPLO`
 * de `Clientes.html`: alimenta la tabla de clientes, la ficha de detalle
 * (historial de estadías incluido) y el panel de reactivación, todo con
 * un solo viaje al servidor (mismo criterio que `obtenerReservas`/
 * `obtenerPiezas`, F5.8/F5.9 — el cliente filtra/ordena en memoria).
 */
function obtenerClientes() {
  requerirAcceso_();
  return construirListaClientes_();
}
