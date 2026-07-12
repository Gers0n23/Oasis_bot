/**
 * Funciones de servidor (Apps Script) para la máscara de Piezas/
 * Políticas/FAQ. Historia F5.8 — Docs/desarrollo_tecnico.md §6.7
 * (módulo 1) y §3.2 (modelo de datos real de las hojas `Piezas`,
 * `Politicas`, `FAQ`, `Reservas`). Reemplaza los arreglos `*_EJEMPLO`
 * client-side de `Piezas.html` (F5.3) por lecturas/escrituras reales
 * sobre `SpreadsheetApp.getActiveSpreadsheet()` (proyecto ya
 * container-bound desde F5.1). Invocables desde el cliente vía
 * `google.script.run.<nombreFuncion>(...)`.
 *
 * Nombres de columna: EXACTAMENTE los de técnico §3.2 (`tarifa_noche`,
 * `check_in`, etc.), no los del mockup de palitos (`tarifa_diaria`,
 * `reglas_convivencia`), que no son columnas reales.
 *
 * Reglas de integridad aplicadas aquí (técnico §6.7):
 * - `id_calendario` nunca se acepta como campo editable desde el
 *   cliente, aunque venga en el payload (columna técnica read-only).
 * - "Marcar inactiva" en vez de borrar, y bloqueado si la pieza tiene
 *   reservas `prereserva`/`confirmada` vigentes (lee la hoja `Reservas`
 *   solo para ese chequeo, no la expone completa — eso es F5.9).
 * - Anti-huérfanos/anti-duplicados: `crearPieza` rechaza un `id_pieza`
 *   que ya exista.
 * - Cancelar, no borrar: ninguna función de este archivo hace
 *   `deleteRow`.
 *
 * Toda escritura real pasa por `registrarAuditoria_()` (Auditoria.gs).
 */

var NOMBRE_HOJA_PIEZAS_ = 'Piezas';
var NOMBRE_HOJA_POLITICAS_ = 'Politicas';
var NOMBRE_HOJA_FAQ_ = 'FAQ';
var NOMBRE_HOJA_RESERVAS_ = 'Reservas';

// Estados válidos de Piezas.estado. `activa`/`mantencion` vienen del
// esquema original (scripts/esquema_sheets.py, sin tilde — así quedó
// provisionado el desplegable real en el spreadsheet en F1.1);
// `inactiva` es una extensión de esta tarjeta (F5.8) porque la regla de
// integridad "Marcar inactiva" (técnico §6.7) la exige y el esquema
// original solo contemplaba activa/mantención — ver nota agregada en
// técnico §6.7 y en `scripts/esquema_sheets.py`.
var ESTADOS_PIEZA_VALIDOS_ = ['activa', 'mantencion', 'inactiva'];

// Campos de `Piezas` que esta pantalla permite editar. Deliberadamente
// NO incluye `id_pieza` (clave, no se reasigna) ni `id_calendario`
// (columna técnica read-only, técnico §6.7). El resto de columnas reales
// (`descripcion`, `tarifa_temporada_alta`, `tarifa_mes`, `garantia_mes`,
// `incluye`, `no_incluye`) existen en el modelo de datos pero la ficha
// de F5.3 no las expone todavía en el formulario — se preservan tal
// cual estén en la fila al guardar (no se sobrescriben con vacío).
var CAMPOS_EDITABLES_PIEZA_ = [
  'nombre', 'estado', 'tarifa_noche', 'tarifa_finde',
  'capacidad', 'tipo_cama', 'bano', 'min_noches', 'link_fotos'
];

/** Devuelve la hoja pedida o lanza un error explícito si no existe. */
function obtenerHoja_(nombre) {
  var hoja = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(nombre);
  if (!hoja) {
    throw new Error(
      'No se encontró la hoja "' + nombre + '" en el spreadsheet. ' +
      'Verifica que scripts/setup_sheets.py ya se haya ejecutado (técnico §3.5).'
    );
  }
  return hoja;
}

/**
 * Lee una hoja con encabezados en la fila 1 y la devuelve como
 * `{ encabezados, filas }`, donde cada fila es un objeto
 * `{nombre_columna: valor}` más `_fila` (número de fila real 1-based,
 * útil para escribir de vuelta). Se lee el encabezado real de la hoja
 * (no una constante fija) para ser resiliente a cambios de orden/columnas
 * futuros del esquema.
 */
function leerHojaComoObjetos_(hoja) {
  var valores = hoja.getDataRange().getValues();
  if (valores.length < 1) {
    return { encabezados: [], filas: [] };
  }
  var encabezados = valores[0];
  var filas = [];
  for (var i = 1; i < valores.length; i++) {
    var fila = valores[i];
    var vacia = fila.every(function (v) { return v === '' || v === null; });
    if (vacia) continue;
    var objeto = {};
    for (var c = 0; c < encabezados.length; c++) {
      objeto[encabezados[c]] = fila[c];
    }
    objeto._fila = i + 1;
    filas.push(objeto);
  }
  return { encabezados: encabezados, filas: filas };
}

/**
 * Calcula, a partir de la hoja `Reservas`, qué `id_pieza` tienen al
 * menos una reserva `prereserva`/`confirmada` vigente (no vencida). Se
 * usa exclusivamente para bloquear "Marcar inactiva" (regla anti-
 * huérfanos, técnico §6.7) — esta pantalla NO expone el detalle de
 * Reservas (eso es F5.9).
 */
function calcularReservasVigentesPorPieza_() {
  var libro = SpreadsheetApp.getActiveSpreadsheet();
  var hojaReservas = libro.getSheetByName(NOMBRE_HOJA_RESERVAS_);
  if (!hojaReservas) {
    // No debería faltar en un spreadsheet provisto por F1.1, pero no
    // debe bloquear la lectura de Piezas si por algún motivo faltara.
    return {};
  }
  var reservas = leerHojaComoObjetos_(hojaReservas).filas;
  var hoy = new Date();
  hoy.setHours(0, 0, 0, 0);
  var vigentesPorPieza = {};
  reservas.forEach(function (r) {
    var estadoVigente = r.estado === 'prereserva' || r.estado === 'confirmada';
    if (!estadoVigente) return;
    var fechaFin = r.fecha_fin ? new Date(r.fecha_fin) : null;
    // Si la fecha no se puede interpretar, se trata de forma
    // conservadora como vigente: es preferible bloquear "Marcar
    // inactiva" de más que dejar pasar una desactivación sobre una
    // reserva activa (anti-huérfanos, técnico §6.7).
    var vigentePorFecha = !fechaFin || isNaN(fechaFin.getTime()) || fechaFin >= hoy;
    if (vigentePorFecha) {
      vigentesPorPieza[r.id_pieza] = true;
    }
  });
  return vigentesPorPieza;
}

/**
 * `google.script.run.obtenerPiezas()` — todas las piezas (sin filtrar
 * por estado; el filtro "solo activa" es del agente de WhatsApp,
 * técnico §4.3, no de esta pantalla de administración) con
 * `reservasVigentes` calculado para deshabilitar "Marcar inactiva" en
 * el cliente.
 */
function obtenerPiezas() {
  requerirAcceso_();
  var piezas = leerHojaComoObjetos_(obtenerHoja_(NOMBRE_HOJA_PIEZAS_)).filas;
  var vigentesPorPieza = calcularReservasVigentesPorPieza_();
  return piezas.map(function (p) {
    return {
      id_pieza: p.id_pieza,
      nombre: p.nombre,
      descripcion: p.descripcion,
      capacidad: p.capacidad,
      tipo_cama: p.tipo_cama,
      bano: p.bano,
      tarifa_noche: p.tarifa_noche,
      tarifa_finde: p.tarifa_finde,
      tarifa_temporada_alta: p.tarifa_temporada_alta,
      tarifa_mes: p.tarifa_mes,
      garantia_mes: p.garantia_mes,
      incluye: p.incluye,
      no_incluye: p.no_incluye,
      id_calendario: p.id_calendario,
      estado: p.estado,
      link_fotos: p.link_fotos,
      min_noches: p.min_noches,
      reservasVigentes: !!vigentesPorPieza[p.id_pieza]
    };
  });
}

/**
 * `google.script.run.guardarPieza(datos)` — actualiza los campos
 * editables (`CAMPOS_EDITABLES_PIEZA_`) de una pieza existente.
 * `datos.id_calendario`, si viene, se ignora silenciosamente (columna
 * read-only). Devuelve la lista actualizada de piezas (mismo formato de
 * `obtenerPiezas()`) para que el cliente repinte sin una segunda
 * llamada.
 */
function guardarPieza(datos) {
  requerirAcceso_();
  if (!datos || !datos.id_pieza) {
    throw new Error('Falta id_pieza.');
  }
  if (datos.estado && ESTADOS_PIEZA_VALIDOS_.indexOf(datos.estado) === -1) {
    throw new Error('Estado inválido: "' + datos.estado + '".');
  }

  var hoja = obtenerHoja_(NOMBRE_HOJA_PIEZAS_);
  var lectura = leerHojaComoObjetos_(hoja);
  var filaObjeto = lectura.filas.filter(function (p) { return p.id_pieza === datos.id_pieza; })[0];
  if (!filaObjeto) {
    throw new Error('No existe la pieza "' + datos.id_pieza + '".');
  }

  var cambios = [];
  CAMPOS_EDITABLES_PIEZA_.forEach(function (campo) {
    if (!Object.prototype.hasOwnProperty.call(datos, campo)) return;
    var valorNuevo = datos[campo];
    if (valorNuevo !== filaObjeto[campo]) {
      cambios.push(campo + ': "' + filaObjeto[campo] + '" -> "' + valorNuevo + '"');
      filaObjeto[campo] = valorNuevo;
    }
  });

  var filaValores = lectura.encabezados.map(function (col) {
    return filaObjeto[col] !== undefined ? filaObjeto[col] : '';
  });
  hoja.getRange(filaObjeto._fila, 1, 1, lectura.encabezados.length).setValues([filaValores]);

  if (cambios.length > 0) {
    registrarAuditoria_('editar_pieza', datos.id_pieza + ' — ' + cambios.join('; '));
  }
  return obtenerPiezas();
}

/**
 * `google.script.run.crearPieza(datos)` — agrega una fila nueva a
 * `Piezas`. `id_calendario` queda siempre vacío: lo completa
 * `scripts/setup_calendars.py` (F1.2, requiere OAuth de la cuenta del
 * negocio) o el PO a mano — la Web App nunca crea calendarios de Google
 * Calendar por su cuenta (fuera de alcance de F5.8).
 */
function crearPieza(datos) {
  requerirAcceso_();
  if (!datos || !datos.id_pieza || !datos.nombre) {
    throw new Error('Faltan campos obligatorios (id_pieza, nombre).');
  }

  var hoja = obtenerHoja_(NOMBRE_HOJA_PIEZAS_);
  var lectura = leerHojaComoObjetos_(hoja);
  var yaExiste = lectura.filas.some(function (p) { return p.id_pieza === datos.id_pieza; });
  if (yaExiste) {
    throw new Error(
      'Ya existe una pieza con id_pieza "' + datos.id_pieza +
      '" (anti-huérfanos/anti-duplicados, técnico §6.7).'
    );
  }

  var nuevaFila = {
    id_pieza: datos.id_pieza,
    nombre: datos.nombre,
    descripcion: datos.descripcion || '',
    capacidad: datos.capacidad || '',
    tipo_cama: datos.tipo_cama || '',
    bano: datos.bano || '',
    tarifa_noche: datos.tarifa_noche || '',
    tarifa_finde: datos.tarifa_finde || '',
    tarifa_temporada_alta: '',
    tarifa_mes: datos.tarifa_mes || '',
    garantia_mes: datos.garantia_mes || '',
    incluye: datos.incluye || '',
    no_incluye: datos.no_incluye || '',
    id_calendario: '',
    estado: 'activa',
    link_fotos: datos.link_fotos || '',
    min_noches: datos.min_noches || ''
  };
  var filaValores = lectura.encabezados.map(function (col) {
    return nuevaFila[col] !== undefined ? nuevaFila[col] : '';
  });
  hoja.appendRow(filaValores);
  registrarAuditoria_(
    'crear_pieza',
    datos.id_pieza + ' — ' + datos.nombre + ' (sin id_calendario, pendiente de scripts/setup_calendars.py o del PO)'
  );
  return obtenerPiezas();
}

/**
 * `google.script.run.marcarPiezaInactiva(idPieza)` — "Marcar inactiva"
 * en vez de borrar (técnico §6.7). Bloqueada (lanza error) si la pieza
 * tiene reservas `prereserva`/`confirmada` vigentes.
 */
function marcarPiezaInactiva(idPieza) {
  requerirAcceso_();
  var vigentesPorPieza = calcularReservasVigentesPorPieza_();
  if (vigentesPorPieza[idPieza]) {
    throw new Error(
      'No se puede desactivar "' + idPieza + '": tiene reservas ' +
      'prereserva/confirmada vigentes (regla de integridad, técnico §6.7).'
    );
  }
  return guardarPieza({ id_pieza: idPieza, estado: 'inactiva' });
}

/**
 * `google.script.run.obtenerPoliticas()` — hoja `Politicas` completa
 * como objeto `{campo: valor}` (mismo formato campo→valor de técnico
 * §3.2, no una lista de filas).
 */
function obtenerPoliticas() {
  requerirAcceso_();
  var hoja = obtenerHoja_(NOMBRE_HOJA_POLITICAS_);
  var valores = hoja.getDataRange().getValues();
  var politicas = {};
  for (var i = 1; i < valores.length; i++) {
    var campo = valores[i][0];
    if (!campo) continue;
    politicas[campo] = valores[i][1];
  }
  return politicas;
}

/**
 * `google.script.run.guardarPoliticas(objetoValores)` — actualiza solo
 * las filas `campo` que ya existen en `Politicas`; cualquier clave del
 * objeto recibido que no corresponda a un `campo` ya sembrado en la
 * hoja se ignora a propósito (esta pantalla edita valores existentes,
 * no agrega políticas nuevas sin nombre reconocido por el resto del
 * sistema — `Politicas.direccion_exacta`, por ejemplo, se lee por
 * nombre exacto de campo en `app/security_guard.py`, técnico §4.3).
 */
function guardarPoliticas(objetoValores) {
  requerirAcceso_();
  if (!objetoValores) {
    throw new Error('Sin datos para guardar.');
  }
  var hoja = obtenerHoja_(NOMBRE_HOJA_POLITICAS_);
  var valores = hoja.getDataRange().getValues();
  var cambios = [];
  for (var i = 1; i < valores.length; i++) {
    var campo = valores[i][0];
    if (!campo || !Object.prototype.hasOwnProperty.call(objetoValores, campo)) continue;
    var valorNuevo = objetoValores[campo];
    if (valorNuevo !== valores[i][1]) {
      cambios.push(campo);
      hoja.getRange(i + 1, 2).setValue(valorNuevo);
    }
  }
  if (cambios.length > 0) {
    registrarAuditoria_('editar_politicas', 'campos: ' + cambios.join(', '));
  }
  return obtenerPoliticas();
}

/**
 * `google.script.run.obtenerFAQ()` — lista `[{fila, pregunta,
 * respuesta}]` de la hoja `FAQ`.
 */
function obtenerFAQ() {
  requerirAcceso_();
  var hoja = obtenerHoja_(NOMBRE_HOJA_FAQ_);
  var valores = hoja.getDataRange().getValues();
  var preguntas = [];
  for (var i = 1; i < valores.length; i++) {
    if (!valores[i][0] && !valores[i][1]) continue;
    preguntas.push({ fila: i + 1, pregunta: valores[i][0], respuesta: valores[i][1] });
  }
  return preguntas;
}

/**
 * `google.script.run.agregarPreguntaFAQ({pregunta, respuesta})` —
 * agrega una fila nueva a `FAQ`. No hay edición/borrado de preguntas
 * existentes en esta tarjeta (la máscara de F5.3 solo exponía "+
 * Agregar pregunta"); queda para una iteración posterior si se
 * necesita.
 */
function agregarPreguntaFAQ(datos) {
  requerirAcceso_();
  if (!datos || !datos.pregunta || !datos.respuesta) {
    throw new Error('La pregunta y la respuesta son obligatorias.');
  }
  var hoja = obtenerHoja_(NOMBRE_HOJA_FAQ_);
  hoja.appendRow([datos.pregunta, datos.respuesta]);
  registrarAuditoria_('agregar_faq', datos.pregunta);
  return obtenerFAQ();
}
