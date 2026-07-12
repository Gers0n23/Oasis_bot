/**
 * Funciones de servidor (Apps Script) para el desplegable "Alojamientos
 * Mensuales" de la pestaña "Alojamientos". Historia F5.16.b (equivalente
 * a F5.10 del backlog original) — Docs/desarrollo_tecnico.md §6.7
 * (módulo 3) y §3.2 (modelo de datos). Reemplaza el arreglo
 * `CONTRATOS_EJEMPLO` client-side de `AlojamientosMensuales.html` (F5.5)
 * por lecturas/escrituras reales, siguiendo el mismo patrón que
 * `PiezasServidor.gs` (F5.8) y `ReservasServidor.gs` (F5.9): guardia
 * `requerirAcceso_()` en cada función expuesta + log de auditoría
 * (`registrarAuditoria_`) en cada escritura. Reutiliza de esos archivos
 * (mismo proyecto Apps Script, mismo scope global, no se redeclaran
 * aquí): `NOMBRE_HOJA_PIEZAS_`, `NOMBRE_HOJA_RESERVAS_`, `obtenerHoja_`,
 * `leerHojaComoObjetos_`, `aFecha_`, `formatearFechaISO_`,
 * `ubicarFilaReserva_`, `guardarFilaReserva_`, `calcularCalendarioPorPieza_`.
 *
 * Decisión de diseño (F5.16.b, no cubierta por el diseño original —
 * anotada también en técnico §6.7 y en `scripts/esquema_sheets.py`): el
 * modelo de datos de técnico §3.2 **no tiene una hoja "Alojamientos"
 * separada** — un contrato mensual es, simplemente, una fila de
 * `Reservas` de larga duración. Tampoco existía una columna que
 * distinguiera "diario" de "mensual" al leer la hoja (el parámetro
 * `modalidad` de `crear_prereserva`, técnico §4.3, solo se usaba en
 * memoria para elegir la tarifa — `app/google_service.py`, F2.4 — nunca
 * se escribía en la fila). Se agregó la columna `modalidad` a `Reservas`
 * (aditiva/retrocompatible, mismo criterio que F5.8 agregó el estado
 * `inactiva` a `Piezas`). Como esa columna queda vacía en las filas ya
 * creadas por el agente de WhatsApp (modificar `app/google_service.py`
 * está fuera de alcance de esta tarjeta de Fase 5), `esContratoMensual_`
 * aplica un heurístico de respaldo por duración del rango de fechas. Ver
 * nota de implementación completa en técnico §6.7.
 *
 * Un "contrato" mensual = la fila de `Reservas` con `estado = confirmada`
 * y `esContratoMensual_` verdadero, cuya `fecha_fin` no haya pasado
 * (si hay más de una para la misma pieza, se toma la de `fecha_inicio`
 * más reciente — no debería ocurrir en operación normal porque
 * `crearContratoMensual` bloquea crear un segundo contrato mientras haya
 * uno activo).
 *
 * TODO(F2.1/F2.2): el envío del recibo por WhatsApp queda explícitamente
 * FUERA de alcance de esta tarjeta — depende de la cuenta Meta for
 * Developers (F2.1) y del webhook/envío de mensajes (F2.2), ambas
 * bloqueadas por pasos manuales del PO. No se declara ninguna función de
 * servidor para ese canal (mismo criterio que `ReservasServidor.gs`, que
 * tampoco declara un stub); el cliente (`AlojamientosMensuales.html`)
 * solo muestra un aviso informativo, sin llamar a `google.script.run`.
 *
 * F5.16.c (subtarea 3/3, este archivo): agrega multas como entidad
 * separada de los recibos (hoja nueva `Multas` — ver
 * `scripts/esquema_sheets.py`) y un histórico combinado de
 * recibos/pagos/multas de un contrato en una sola línea de tiempo
 * (`obtenerHistoricoDeContrato`). Antes de esta tarjeta no existía ningún
 * concepto de multa en el modelo de datos: una multa es un cargo que el
 * dueño aplica al contrato (incumplimiento de política, daño, atraso),
 * independiente de si ya se pagó — por eso no se modeló como una fila más
 * de `Recibos` (un recibo siempre representa un pago ya recibido) ni de
 * `Pagos` (un pago siempre es dinero que entró). Mismo patrón de las
 * otras dos hojas: helpers `hojaMultas_`/`ubicarFilaMulta_`/
 * `guardarFilaMulta_`, id con `Utilities.getUuid()`, creación perezosa.
 * Regla transversal "cancelar, no borrar" (técnico §6.7): una multa mal
 * registrada se anula (`estado = anulada`), nunca se borra la fila.
 *
 * CORRECCIÓN DE DISEÑO sobre F5.16.b (pedida por el PO tras probar en
 * vivo, misma referencia técnico §6.7/§3.2 -- ver también
 * `scripts/esquema_sheets.py`, hoja `Pagos`): `registrarPago` solo
 * actualizaba el acumulado `pagado_hasta` de la fila del contrato y
 * dejaba una nota de texto libre en `notas` -- no existía ningún
 * registro individual y listable de cada pago (el pago no aparecía en
 * ninguna parte visible de la Web App, solo se reflejaba en la columna
 * `pagado_hasta` de `Reservas`). Se agregó la hoja `Pagos` (mismo patrón
 * que `Recibos`: helper `hojaPagos_`/`ubicarFilaPago_`/`guardarFilaPago_`,
 * id con `Utilities.getUuid()`), y `registrarPago` ahora también agrega
 * una fila ahí. `generarRecibo` cambia de contrato: ya NO recibe
 * monto/fecha/periodo como campos libres del formulario -- recibe
 * `{idReserva, idPago}`, busca el pago real por `idPago` y usa SUS datos
 * (evita que el usuario pueda "inventar" un recibo desconectado de un
 * pago real registrado). Rechaza generar un recibo para un pago que ya
 * tenga `id_recibo_generado` (regla de integridad análoga a "un pago
 * solo puede avanzar").
 *
 * Confirmación del recibo por el arrendatario ("enviado" -> "confirmado",
 * técnico §6.7): el diseño original la ata a que el arrendatario
 * "responda o abra un link único" por WhatsApp — ambos canales dependen
 * de F2.1/F2.2. Mientras tanto, `marcarReciboConfirmado` deja ese cambio
 * de estado como una acción manual explícita del dueño (ej. el
 * arrendatario confirmó verbalmente o por un WhatsApp normal, no
 * automatizado), preservando la trazabilidad de dos estados que pide la
 * historia sin inventar infraestructura de envío que no existe todavía.
 */

// Umbral de días para el heurístico de respaldo de `esContratoMensual_`
// (ver nota de cabecera de este archivo y técnico §6.7): un rango de
// fechas de 25 días o más se asume contrato mensual si la columna
// `modalidad` viene vacía (filas antiguas o creadas por el agente de
// WhatsApp antes de esta tarjeta).
var UMBRAL_DIAS_CONTRATO_MENSUAL_ = 25;

// Umbral de días para marcar "vence pronto" en la tarjeta de contrato:
// `pagado_hasta` ya venció o vence dentro de los próximos N días.
// Elegido a criterio de esta tarjeta (no hay un valor explícito en el
// documento técnico para la UI, solo la regla de negocio de §6.2 sobre
// alertar a los dueños "si al día 6 del mes no cubre el mes en curso");
// documentado como decisión de implementación, ajustable a futuro.
var DIAS_ALERTA_VENCIMIENTO_CONTRATO_ = 7;

var NOMBRE_HOJA_RECIBOS_ = 'Recibos';
var ENCABEZADOS_RECIBOS_ = [
  'folio', 'fecha_generacion', 'id_reserva', 'id_pieza', 'inquilino',
  'telefono', 'monto', 'fecha_pago', 'periodo_desde', 'periodo_hasta',
  'estado', 'correo_envio', 'fecha_envio', 'fecha_confirmacion'
];
var ESTADOS_RECIBO_VALIDOS_ = ['generado', 'enviado', 'confirmado'];

// Corrección de diseño sobre F5.16.b (ver nota de cabecera del archivo):
// hoja `Pagos`, un registro individual y listable por cada pago (mismo
// patrón que `Recibos`), declarada también en `scripts/esquema_sheets.py`.
var NOMBRE_HOJA_PAGOS_ = 'Pagos';
var ENCABEZADOS_PAGOS_ = [
  'id_pago', 'id_reserva', 'id_pieza', 'fecha_registro', 'fecha_pago',
  'monto', 'cubre_desde', 'cubre_hasta', 'registrado_por', 'id_recibo_generado'
];

// F5.16.c: hoja `Multas`, entidad separada de `Recibos`/`Pagos` (ver nota
// de cabecera del archivo y `scripts/esquema_sheets.py`).
var NOMBRE_HOJA_MULTAS_ = 'Multas';
var ENCABEZADOS_MULTAS_ = [
  'id_multa', 'id_reserva', 'id_pieza', 'fecha_registro', 'fecha_multa',
  'monto', 'motivo', 'estado', 'registrado_por', 'fecha_pago'
];
var ESTADOS_MULTA_VALIDOS_ = ['pendiente', 'pagada', 'anulada'];

// Campos de un contrato (fila de `Reservas`) que `editarContrato` permite
// modificar. Deliberadamente NO incluye `id_pieza`/`id` (clave), `estado`
// (lo gestiona el flujo de creación/edición de esta pantalla, no un
// campo de formulario libre) ni `pagado_hasta` (solo lo avanza
// `registrarPago`, nunca una edición de contrato).
var CAMPOS_EDITABLES_CONTRATO_ = ['nombre_huesped', 'telefono', 'fecha_fin', 'monto'];

/**
 * Heurístico "¿es esta fila de Reservas un contrato mensual?" — ver nota
 * de diseño de cabecera. Prioriza la columna real `modalidad` si viene
 * informada; si no, cae al heurístico de duración.
 */
function esContratoMensual_(fila) {
  if (fila.modalidad) return fila.modalidad === 'mensual';
  var inicio = aFecha_(fila.fecha_inicio);
  var fin = aFecha_(fila.fecha_fin);
  if (isNaN(inicio.getTime()) || isNaN(fin.getTime())) return false;
  var dias = Math.round((fin.getTime() - inicio.getTime()) / (24 * 60 * 60 * 1000));
  return dias >= UMBRAL_DIAS_CONTRATO_MENSUAL_;
}

/**
 * Devuelve `{id_pieza: filaObjeto}` con el contrato mensual activo de
 * cada pieza (estado confirmada, esContratoMensual_ verdadero,
 * fecha_fin no vencida). Si hay más de una coincidencia para la misma
 * pieza, se queda con la de `fecha_inicio` más reciente.
 */
function contratoActivoPorPieza_() {
  var reservas = leerHojaComoObjetos_(obtenerHoja_(NOMBRE_HOJA_RESERVAS_)).filas;
  var hoy = new Date();
  hoy.setHours(0, 0, 0, 0);
  var mapa = {};
  reservas.forEach(function (r) {
    if (r.estado !== 'confirmada' || !esContratoMensual_(r)) return;
    var fin = aFecha_(r.fecha_fin);
    if (!isNaN(fin.getTime()) && fin < hoy) return; // contrato ya terminado
    var actual = mapa[r.id_pieza];
    if (!actual || aFecha_(r.fecha_inicio) > aFecha_(actual.fecha_inicio)) {
      mapa[r.id_pieza] = r;
    }
  });
  return mapa;
}

/**
 * `google.script.run.obtenerContratosMensuales()` — una tarjeta por cada
 * pieza (igual que la maqueta `CONTRATOS_EJEMPLO` de F5.5): `activo:
 * false` si no tiene contrato mensual vigente ("Disponible"), o los datos
 * del contrato si lo tiene.
 */
function obtenerContratosMensuales() {
  requerirAcceso_();
  var piezas = leerHojaComoObjetos_(obtenerHoja_(NOMBRE_HOJA_PIEZAS_)).filas;
  var mapaContratos = contratoActivoPorPieza_();
  var hoy = new Date();
  hoy.setHours(0, 0, 0, 0);

  return piezas.map(function (p) {
    var reserva = mapaContratos[p.id_pieza];
    if (!reserva) {
      return { id_pieza: p.id_pieza, nombre: p.nombre, activo: false };
    }
    var pagadoHasta = reserva.pagado_hasta ? aFecha_(reserva.pagado_hasta) : null;
    var vencePronto = !pagadoHasta ||
      (pagadoHasta.getTime() - hoy.getTime()) <= DIAS_ALERTA_VENCIMIENTO_CONTRATO_ * 24 * 60 * 60 * 1000;
    return {
      id_pieza: p.id_pieza,
      nombre: p.nombre,
      activo: true,
      idReserva: reserva.id,
      inquilino: reserva.nombre_huesped,
      telefono: reserva.telefono,
      canal: reserva.canal,
      fecha_inicio: formatearFechaISO_(reserva.fecha_inicio),
      fecha_fin: formatearFechaISO_(reserva.fecha_fin),
      tarifa: reserva.monto,
      pagado_hasta: pagadoHasta ? formatearFechaISO_(pagadoHasta) : '',
      vencePronto: vencePronto,
      notas: reserva.notas || ''
    };
  });
}

/**
 * `google.script.run.crearContratoMensual(datos)` — alta de un contrato
 * mensual nuevo para una pieza sin contrato activo. A diferencia de
 * `crear_prereserva` (técnico §4.3, punto 4, usada por el agente de
 * WhatsApp), esta función la ejecuta un humano autenticado que ya
 * acordó el contrato fuera del flujo de aprobación de prereservas — crea
 * la fila directamente en `estado = confirmada` (no pasa por "Por
 * confirmar" de `ReservasServidor.gs`) y bloquea las fechas en el
 * calendario de la pieza (evento `RESERVA - {inquilino} - {canal}`,
 * misma convención de técnico §3.3 punto 3) para que
 * `consultar_disponibilidad` (§4.3, punto 1) no vuelva a ofrecerla.
 *
 * Anti-huérfanos/anti-duplicados (técnico §6.7): rechaza crear un
 * segundo contrato activo para una pieza que ya tiene uno.
 */
function crearContratoMensual(datos) {
  requerirAcceso_();
  if (!datos || !datos.id_pieza || !datos.inquilino || !datos.fecha_inicio || !datos.fecha_fin || !datos.tarifa) {
    throw new Error('Faltan campos obligatorios (id_pieza, inquilino, fecha_inicio, fecha_fin, tarifa).');
  }

  // Corrección puntual (bug real reportado por el PO: un doble-click en
  // "Crear contrato" generó 2 filas duplicadas para la misma pieza).
  // Causa raíz: `google.script.run` NO serializa automáticamente
  // ejecuciones concurrentes del mismo usuario -- dos clicks casi
  // simultáneos pueden ambos pasar la verificación "¿ya tiene contrato
  // activo?" (léase más abajo, `contratoActivoPorPieza_()`) antes de que
  // cualquiera de los dos haya escrito su fila (condición de carrera
  // léase-antes-de-escribir). `LockService.getScriptLock()` obliga a que
  // la segunda ejecución espere a que la primera termine (escritura
  // incluida) antes de hacer su propia verificación.
  var candado = LockService.getScriptLock();
  candado.waitLock(10000);
  try {
    return crearContratoMensual_bloqueado_(datos);
  } finally {
    candado.releaseLock();
  }
}

function crearContratoMensual_bloqueado_(datos) {
  var piezas = leerHojaComoObjetos_(obtenerHoja_(NOMBRE_HOJA_PIEZAS_)).filas;
  var pieza = piezas.filter(function (p) { return p.id_pieza === datos.id_pieza; })[0];
  if (!pieza) {
    throw new Error('No existe la pieza "' + datos.id_pieza + '".');
  }
  if (pieza.estado !== 'activa') {
    throw new Error('La pieza "' + datos.id_pieza + '" no está activa (estado="' + pieza.estado + '").');
  }

  var mapaContratos = contratoActivoPorPieza_();
  if (mapaContratos[datos.id_pieza]) {
    throw new Error(
      'La pieza "' + datos.id_pieza + '" ya tiene un contrato mensual activo ' +
      '(regla anti-huérfanos/anti-duplicados, técnico §6.7).'
    );
  }

  var canalesValidos = ['airbnb', 'booking', 'whatsapp', 'marketplace', 'yapo'];
  var canal = datos.canal && canalesValidos.indexOf(datos.canal) !== -1 ? datos.canal : 'whatsapp';

  var hoja = obtenerHoja_(NOMBRE_HOJA_RESERVAS_);
  var lectura = leerHojaComoObjetos_(hoja);
  var fechaInicioIso = formatearFechaISO_(datos.fecha_inicio);
  var fechaFinIso = formatearFechaISO_(datos.fecha_fin);

  var nuevaFila = {
    id: Utilities.getUuid(),
    id_pieza: datos.id_pieza,
    nombre_huesped: datos.inquilino,
    telefono: datos.telefono || '',
    canal: canal,
    fecha_inicio: fechaInicioIso,
    fecha_fin: fechaFinIso,
    monto: datos.tarifa,
    comision_pct: '0',
    monto_neto: datos.tarifa,
    pagado_hasta: '',
    estado: 'confirmada',
    notas: 'Contrato mensual creado directamente desde la Web App (Alojamientos Mensuales, técnico §6.7).',
    modalidad: 'mensual'
  };
  var filaValores = lectura.encabezados.map(function (col) {
    return nuevaFila[col] !== undefined ? nuevaFila[col] : '';
  });
  hoja.appendRow(filaValores);

  var avisoCalendario = '';
  if (pieza.id_calendario) {
    var calendario = CalendarApp.getCalendarById(pieza.id_calendario);
    if (calendario) {
      calendario.createAllDayEvent(
        'RESERVA - ' + datos.inquilino + ' - ' + canal,
        aFecha_(fechaInicioIso),
        aFecha_(fechaFinIso)
      );
    } else {
      avisoCalendario = ' (aviso: no se encontró el calendario de la pieza; bloquea las fechas manualmente).';
    }
  } else {
    avisoCalendario = ' (aviso: la pieza no tiene id_calendario asignado; las fechas NO quedaron bloqueadas en Calendar).';
  }

  registrarAuditoria_('crear_contrato_mensual', datos.id_pieza + ' — ' + datos.inquilino + avisoCalendario);

  return { contratos: obtenerContratosMensuales(), avisoCalendario: avisoCalendario };
}

/**
 * `google.script.run.editarContrato(datos)` — edita nombre/teléfono del
 * inquilino, tarifa mensual (`monto`) y/o extiende `fecha_fin` de un
 * contrato ya confirmado. Si `fecha_fin` cambia, intenta además extender
 * el evento de Calendar correspondiente (mejor esfuerzo — ver caso borde
 * documentado abajo, mismo patrón que `buscarEventoPrereserva_` de
 * `ReservasServidor.gs`/F5.9).
 *
 * Caso borde no cubierto por el diseño original (mismo origen que el de
 * F5.9): `Reservas` no tiene una columna `id_evento_calendario` que
 * enlace la fila con su evento real; la búsqueda del evento a extender
 * es heurística (por prefijo de título + fecha de inicio exacta). Si no
 * se encuentra, la fila de Sheets igual se actualiza — queda como
 * advertencia visible, no bloquea la operación de negocio.
 */
function editarContrato(datos) {
  requerirAcceso_();
  if (!datos || !datos.idReserva) {
    throw new Error('Falta idReserva.');
  }

  var ubicacion = ubicarFilaReserva_(datos.idReserva);
  var reserva = ubicacion.filaObjeto;
  if (reserva.estado !== 'confirmada') {
    throw new Error(
      'Solo se puede editar un contrato en estado "confirmada" (estado actual: "' + reserva.estado + '").'
    );
  }

  var fechaFinAnterior = formatearFechaISO_(reserva.fecha_fin);
  var cambios = [];
  CAMPOS_EDITABLES_CONTRATO_.forEach(function (campo) {
    if (!Object.prototype.hasOwnProperty.call(datos, campo)) return;
    var valorNuevo = campo === 'fecha_fin' ? formatearFechaISO_(datos[campo]) : datos[campo];
    if (valorNuevo !== reserva[campo]) {
      cambios.push(campo + ': "' + reserva[campo] + '" -> "' + valorNuevo + '"');
      reserva[campo] = valorNuevo;
    }
  });
  guardarFilaReserva_(ubicacion.hoja, ubicacion.lectura, reserva);

  var avisoCalendario = '';
  var fechaFinNueva = formatearFechaISO_(reserva.fecha_fin);
  if (fechaFinNueva !== fechaFinAnterior) {
    var idCalendario = calcularCalendarioPorPieza_()[reserva.id_pieza];
    var evento = buscarEventoContratoMensual_(idCalendario, reserva.fecha_inicio, reserva.nombre_huesped);
    if (evento) {
      evento.setAllDayDates(aFecha_(reserva.fecha_inicio), aFecha_(fechaFinNueva));
    } else {
      avisoCalendario = ' (aviso: no se encontró el evento de Calendar para extenderlo; revísalo manualmente — ver técnico §6.7, caso borde F5.16.b).';
    }
  }

  if (cambios.length > 0) {
    registrarAuditoria_('editar_contrato_mensual', datos.idReserva + ' — ' + cambios.join('; ') + avisoCalendario);
  }
  return { contratos: obtenerContratosMensuales(), avisoCalendario: avisoCalendario };
}

/**
 * Busca, en el calendario de la pieza, el evento `RESERVA - {nombre} -
 * ...` cuyo inicio coincide exactamente con `fechaInicio` (ver caso borde
 * documentado en `editarContrato`).
 */
function buscarEventoContratoMensual_(idCalendario, fechaInicio, nombreHuesped) {
  if (!idCalendario) return null;
  var calendario = CalendarApp.getCalendarById(idCalendario);
  if (!calendario) return null;

  var inicio = aFecha_(fechaInicio);
  var desde = new Date(inicio.getTime() - 24 * 60 * 60 * 1000);
  var hasta = new Date(inicio.getTime() + 366 * 24 * 60 * 60 * 1000);
  var eventos = calendario.getEvents(desde, hasta);
  var coincidencias = eventos.filter(function (evento) {
    return evento.getTitle().indexOf('RESERVA - ' + nombreHuesped) === 0 &&
      formatearFechaISO_(evento.getStartTime()) === formatearFechaISO_(inicio);
  });
  return coincidencias[0] || null;
}

/**
 * `google.script.run.registrarPago(datos)` — actualiza `pagado_hasta` de
 * un contrato Y agrega el registro individual del pago a la hoja `Pagos`
 * (corrección de diseño sobre F5.16.b, ver nota de cabecera del
 * archivo). Regla de integridad transversal (técnico §6.7): "Un pago
 * solo puede avanzar `pagado_hasta`, nunca retrocederlo" — se verifica en
 * el servidor (nunca confiar solo en el `min` del input HTML del
 * cliente).
 *
 * `LockService.getScriptLock()` (mismo patrón que `crearContratoMensual`,
 * corrección anterior de esta sesión): verificar-y-escribir sobre datos
 * reales, un doble-click no debe poder registrar el mismo pago dos veces.
 */
function registrarPago(datos) {
  requerirAcceso_();
  if (!datos || !datos.idReserva || !datos.cubreHasta) {
    throw new Error('Faltan campos obligatorios (idReserva, cubreHasta).');
  }

  var candado = LockService.getScriptLock();
  candado.waitLock(10000);
  try {
    return registrarPago_bloqueado_(datos);
  } finally {
    candado.releaseLock();
  }
}

function registrarPago_bloqueado_(datos) {
  var correo = requerirAcceso_();
  var ubicacion = ubicarFilaReserva_(datos.idReserva);
  var reserva = ubicacion.filaObjeto;
  var cubreHasta = formatearFechaISO_(datos.cubreHasta);
  var pagadoHastaActual = reserva.pagado_hasta ? formatearFechaISO_(reserva.pagado_hasta) : '';

  if (pagadoHastaActual && cubreHasta < pagadoHastaActual) {
    throw new Error(
      'No se puede registrar: "cubre hasta" (' + cubreHasta + ') es anterior a pagado_hasta actual (' +
      pagadoHastaActual + '). pagado_hasta solo puede avanzar (técnico §6.7).'
    );
  }

  var fechaPago = datos.fechaPago ? formatearFechaISO_(datos.fechaPago) : formatearFechaISO_(new Date());
  var periodoDesdeAnterior = pagadoHastaActual || formatearFechaISO_(reserva.fecha_inicio);

  reserva.pagado_hasta = cubreHasta;
  var notaPago = fechaPago + ': pago registrado' + (datos.monto ? ' por ' + datos.monto : '') +
    ', cubre hasta ' + cubreHasta + '.';
  reserva.notas = (reserva.notas ? reserva.notas + ' | ' : '') + notaPago;
  guardarFilaReserva_(ubicacion.hoja, ubicacion.lectura, reserva);

  var idPago = Utilities.getUuid();
  var filaPago = [
    idPago,
    reserva.id,
    reserva.id_pieza,
    Utilities.formatDate(new Date(), Session.getScriptTimeZone() || 'America/Santiago', 'yyyy-MM-dd HH:mm:ss'),
    fechaPago,
    datos.monto || '',
    periodoDesdeAnterior,
    cubreHasta,
    correo || '',
    ''
  ];
  hojaPagos_().appendRow(filaPago);

  registrarAuditoria_(
    'registrar_pago_alojamiento',
    datos.idReserva + ' — ' + reserva.nombre_huesped + ' (' + reserva.id_pieza + ') cubre hasta ' + cubreHasta +
      (datos.monto ? ' (' + datos.monto + ')' : '')
  );

  return {
    contratos: obtenerContratosMensuales(),
    pagos: obtenerPagosDeContrato(datos.idReserva),
    idPago: idPago,
    // Se devuelve el "periodo desde" (pagado_hasta anterior a este pago,
    // o el inicio del contrato si es el primer pago) para que el cliente
    // pueda ofrecerlo como valor por defecto al generar el recibo de
    // este pago sin tener que volver a consultarlo.
    periodoDesdeSugerido: periodoDesdeAnterior,
    periodoHastaSugerido: cubreHasta
  };
}

/** Devuelve la hoja `Pagos`, creándola de forma perezosa si no existe
 * todavía (mismo patrón que `hojaRecibos_`) — ver nota de
 * aprovisionamiento en `scripts/esquema_sheets.py`. */
function hojaPagos_() {
  var libro = SpreadsheetApp.getActiveSpreadsheet();
  var hoja = libro.getSheetByName(NOMBRE_HOJA_PAGOS_);
  if (!hoja) {
    hoja = libro.insertSheet(NOMBRE_HOJA_PAGOS_);
    hoja.appendRow(ENCABEZADOS_PAGOS_);
    hoja.setFrozenRows(1);
  }
  return hoja;
}

function ubicarFilaPago_(idPago) {
  var hoja = hojaPagos_();
  var lectura = leerHojaComoObjetos_(hoja);
  var filaObjeto = lectura.filas.filter(function (p) { return p.id_pago === idPago; })[0];
  if (!filaObjeto) {
    throw new Error('No existe el pago con id "' + idPago + '".');
  }
  return { hoja: hoja, lectura: lectura, filaObjeto: filaObjeto };
}

function guardarFilaPago_(hoja, lectura, filaObjeto) {
  var filaValores = lectura.encabezados.map(function (col) {
    return filaObjeto[col] !== undefined ? filaObjeto[col] : '';
  });
  hoja.getRange(filaObjeto._fila, 1, 1, lectura.encabezados.length).setValues([filaValores]);
}

/**
 * `google.script.run.obtenerPagosDeContrato(idReserva)` — histórico de
 * pagos de un contrato (fecha, monto, cubre_hasta, si ya tiene recibo
 * generado o no), más reciente primero — mismo patrón que
 * `obtenerRecibosDeContrato`.
 */
// DIAGNÓSTICO TEMPORAL (bug en vivo reportado por el PO, ver
// Docs/TABLERO.md F5.16.b): el idReserva consultado por el cliente
// coincide visualmente con el id_reserva guardado en "Pagos", pero el
// filtro por igualdad estricta (===) no encontraba coincidencias.
// `normalizarId_` fuerza ambos lados a String + trim antes de comparar,
// para cubrir un posible espacio invisible o diferencia de tipo al leer
// la celda con `getValues()`. Quitar el log de diagnóstico una vez
// resuelto (dejar la normalización, es una defensa razonable de todos
// modos).
function normalizarId_(valor) {
  return valor === null || valor === undefined ? '' : String(valor).trim();
}

// DIAGNÓSTICO TEMPORAL / CORRECCIÓN (bug en vivo F5.16.b, ver
// Docs/TABLERO.md): confirmado por Logger.log que el filtro SÍ
// encontraba las filas correctas, pero `google.script.run` igual
// entregaba `null` al cliente -- causa raíz: esta función devolvía
// fechas "crudas" (`p.fecha_registro`, `p.cubre_desde`, etc.) tal como
// las lee `getValues()`. Google Sheets autoconvierte a un objeto Date
// interno cualquier texto con forma de fecha/hora al escribirlo (pasó
// aquí porque `registrarPago_bloqueado_` escribe esos valores como
// texto con `Utilities.formatDate`, pero la celda igual queda con
// formato "Automático"). Un objeto Date dentro de un arreglo de
// objetos es una causa conocida de que la serialización de
// `google.script.run` falle en silencio. Las funciones que SÍ
// funcionaban (`obtenerContratosMensuales`, `editarContrato`, etc.)
// siempre pasaban sus fechas por `formatearFechaISO_` antes de
// devolverlas; esta no lo hacía. `aTextoSeguro_` normaliza cualquier
// valor (Date u otro) a texto plano antes de salir por
// `google.script.run`.
function aTextoSeguro_(valor) {
  if (valor === null || valor === undefined) return '';
  if (valor instanceof Date) {
    return Utilities.formatDate(valor, Session.getScriptTimeZone() || 'America/Santiago', 'yyyy-MM-dd HH:mm:ss');
  }
  return String(valor);
}

// Ajuste sobre la corrección anterior: `aTextoSeguro_` con
// `Utilities.formatDate` + timezone dejaba fechas de SOLO DÍA (sin hora
// real, ej. `cubre_hasta`) con la hora pegada y a veces un día antes
// (ej. "2026-08-08" se mostraba como "2026-08-07 20:00:00"). Causa:
// Google Sheets guarda un valor de solo-fecha anclado a medianoche UTC
// del día calendario, sin importar el huso horario de la hoja;
// `Utilities.formatDate` aplica el huso (America/Santiago, UTC-4) sobre
// ese instante UTC y retrocede al día anterior. Para campos que son
// SOLO fecha (sin hora significativa) hay que leer año/mes/día en UTC
// (`getUTCFullYear`/`getUTCMonth`/`getUTCDate`), no aplicar huso
// horario. `fecha_registro` sí es una marca de tiempo real (hora en que
// se registró la acción) y sigue usando `aTextoSeguro_`.
function aFechaSoloDia_(valor) {
  if (valor === null || valor === undefined || valor === '') return '';
  if (valor instanceof Date) {
    var anio = valor.getUTCFullYear();
    var mes = ('0' + (valor.getUTCMonth() + 1)).slice(-2);
    var dia = ('0' + valor.getUTCDate()).slice(-2);
    return anio + '-' + mes + '-' + dia;
  }
  return String(valor);
}

function obtenerPagosDeContrato(idReserva) {
  requerirAcceso_();
  var pagos = leerHojaComoObjetos_(hojaPagos_()).filas;
  var idBuscado = normalizarId_(idReserva);
  return pagos
    .filter(function (p) { return normalizarId_(p.id_reserva) === idBuscado; })
    .map(function (p) {
      return {
        idPago: aTextoSeguro_(p.id_pago),
        fecha_registro: aTextoSeguro_(p.fecha_registro),
        fecha_pago: aFechaSoloDia_(p.fecha_pago),
        monto: aTextoSeguro_(p.monto),
        cubre_desde: aFechaSoloDia_(p.cubre_desde),
        cubre_hasta: aFechaSoloDia_(p.cubre_hasta),
        registrado_por: aTextoSeguro_(p.registrado_por),
        idReciboGenerado: aTextoSeguro_(p.id_recibo_generado)
      };
    })
    .reverse();
}

/** Devuelve la hoja `Recibos`, creándola de forma perezosa si no existe
 * todavía (mismo patrón que `hojaAuditoria_` de `Auditoria.gs`, F5.8) —
 * ver nota de aprovisionamiento en `scripts/esquema_sheets.py`. */
function hojaRecibos_() {
  var libro = SpreadsheetApp.getActiveSpreadsheet();
  var hoja = libro.getSheetByName(NOMBRE_HOJA_RECIBOS_);
  if (!hoja) {
    hoja = libro.insertSheet(NOMBRE_HOJA_RECIBOS_);
    hoja.appendRow(ENCABEZADOS_RECIBOS_);
    hoja.setFrozenRows(1);
  }
  return hoja;
}

/** Calcula el siguiente folio correlativo a partir del máximo folio ya
 * persistido en `Recibos` (nunca en memoria del cliente, requisito
 * explícito de F5.16.b/F5.10). */
function siguienteFolio_() {
  var filas = leerHojaComoObjetos_(hojaRecibos_()).filas;
  var maxFolio = 0;
  filas.forEach(function (f) {
    var numero = parseInt(f.folio, 10);
    if (!isNaN(numero) && numero > maxFolio) maxFolio = numero;
  });
  return maxFolio + 1;
}

/** Formatea un folio numérico como texto de 4 dígitos (`0143`), igual
 * convención que la maqueta de F5.5. */
function formatearFolio_(numero) {
  var texto = String(numero);
  while (texto.length < 4) texto = '0' + texto;
  return texto;
}

function ubicarFilaRecibo_(folio) {
  var hoja = hojaRecibos_();
  var lectura = leerHojaComoObjetos_(hoja);
  var filaObjeto = lectura.filas.filter(function (r) { return String(r.folio) === String(folio); })[0];
  if (!filaObjeto) {
    throw new Error('No existe el recibo con folio "' + folio + '".');
  }
  return { hoja: hoja, lectura: lectura, filaObjeto: filaObjeto };
}

function guardarFilaRecibo_(hoja, lectura, filaObjeto) {
  var filaValores = lectura.encabezados.map(function (col) {
    return filaObjeto[col] !== undefined ? filaObjeto[col] : '';
  });
  hoja.getRange(filaObjeto._fila, 1, 1, lectura.encabezados.length).setValues([filaValores]);
}

/**
 * `google.script.run.obtenerRecibosDeContrato(idReserva)` — histórico de
 * recibos de un contrato (folio, monto, periodo, estado), más reciente
 * primero.
 */
function obtenerRecibosDeContrato(idReserva) {
  requerirAcceso_();
  var recibos = leerHojaComoObjetos_(hojaRecibos_()).filas;
  var idBuscado = normalizarId_(idReserva);
  return recibos
    .filter(function (r) { return normalizarId_(r.id_reserva) === idBuscado; })
    .map(function (r) {
      return {
        folio: aTextoSeguro_(r.folio),
        monto: aTextoSeguro_(r.monto),
        fecha_pago: aFechaSoloDia_(r.fecha_pago),
        periodo_desde: aFechaSoloDia_(r.periodo_desde),
        periodo_hasta: aFechaSoloDia_(r.periodo_hasta),
        estado: aTextoSeguro_(r.estado),
        correo_envio: aTextoSeguro_(r.correo_envio),
        fecha_generacion: aTextoSeguro_(r.fecha_generacion),
        fecha_envio: aTextoSeguro_(r.fecha_envio),
        fecha_confirmacion: aTextoSeguro_(r.fecha_confirmacion)
      };
    })
    .reverse();
}

/**
 * `google.script.run.generarRecibo(datos)` — genera un recibo con folio
 * correlativo PERSISTIDO en la hoja `Recibos` (técnico §6.7, módulo 3).
 * No lo envía todavía (eso es `enviarReciboCorreo`); queda en estado
 * `generado`. El PDF/formato final del comprobante y su advertencia de
 * "no es documento tributario" se arma en `enviarReciboCorreo` (cuerpo
 * del correo) — esta tarjeta no genera un archivo PDF real en Drive
 * (no había insumo de plantilla visual definido; decisión: el "recibo"
 * es el registro persistido + el correo, no un adjunto PDF — ver
 * nota agregada en técnico §6.7 si se requiere un PDF real a futuro).
 *
 * CORRECCIÓN DE DISEÑO sobre F5.16.b (ver nota de cabecera del archivo):
 * ya NO recibe `{idReserva, monto, fechaPago, periodoDesde, periodoHasta}`
 * como campos libres desconectados de un pago real. Ahora recibe
 * `{idReserva, idPago}`: busca el pago real en `Pagos` por `idPago` y usa
 * SUS datos (`monto`, `fecha_pago`, `cubre_desde` -> periodo_desde,
 * `cubre_hasta` -> periodo_hasta). Rechaza generar un recibo para un pago
 * que ya tenga `id_recibo_generado` (evita duplicar recibos del mismo
 * pago — regla de integridad análoga a "un pago solo puede avanzar").
 * `LockService.getScriptLock()` (mismo patrón que `registrarPago`):
 * verificar-y-escribir sobre datos reales.
 */
function generarRecibo(datos) {
  requerirAcceso_();
  if (!datos || !datos.idReserva || !datos.idPago) {
    throw new Error('Faltan campos obligatorios (idReserva, idPago).');
  }

  var candado = LockService.getScriptLock();
  candado.waitLock(10000);
  try {
    return generarRecibo_bloqueado_(datos);
  } finally {
    candado.releaseLock();
  }
}

function generarRecibo_bloqueado_(datos) {
  var ubicacionReserva = ubicarFilaReserva_(datos.idReserva);
  var reserva = ubicacionReserva.filaObjeto;

  var ubicacionPago = ubicarFilaPago_(datos.idPago);
  var pago = ubicacionPago.filaObjeto;
  if (pago.id_reserva !== datos.idReserva) {
    throw new Error('El pago "' + datos.idPago + '" no pertenece al contrato "' + datos.idReserva + '".');
  }
  if (pago.id_recibo_generado) {
    throw new Error(
      'El pago "' + datos.idPago + '" ya generó el recibo folio ' + pago.id_recibo_generado +
      ' (regla de integridad: un pago solo puede generar un recibo, técnico §6.7).'
    );
  }

  var folio = formatearFolio_(siguienteFolio_());
  var fechaPago = formatearFechaISO_(pago.fecha_pago);
  var periodoDesde = formatearFechaISO_(pago.cubre_desde);
  var periodoHasta = formatearFechaISO_(pago.cubre_hasta);

  var fila = [
    folio,
    Utilities.formatDate(new Date(), Session.getScriptTimeZone() || 'America/Santiago', 'yyyy-MM-dd HH:mm:ss'),
    reserva.id,
    reserva.id_pieza,
    reserva.nombre_huesped,
    reserva.telefono,
    pago.monto || reserva.monto,
    fechaPago,
    periodoDesde,
    periodoHasta,
    'generado',
    '', '', ''
  ];
  hojaRecibos_().appendRow(fila);

  pago.id_recibo_generado = folio;
  guardarFilaPago_(ubicacionPago.hoja, ubicacionPago.lectura, pago);

  registrarAuditoria_('generar_recibo', folio + ' — ' + reserva.nombre_huesped + ' (' + reserva.id_pieza + ') — pago ' + datos.idPago);

  return {
    folio: folio,
    recibos: obtenerRecibosDeContrato(datos.idReserva),
    pagos: obtenerPagosDeContrato(datos.idReserva)
  };
}

/**
 * `google.script.run.enviarReciboCorreo(datos)` — envía el recibo real
 * por Gmail (`GmailApp`, cuenta del negocio, ya autorizada vía OAuth de
 * la propia ejecución del script) y avanza su estado de `generado` a
 * `enviado`. El envío por WhatsApp queda fuera de alcance (ver nota de
 * cabecera de este archivo).
 */
function enviarReciboCorreo(datos) {
  requerirAcceso_();
  if (!datos || !datos.folio) {
    throw new Error('Falta folio.');
  }
  if (!datos.correoDestino) {
    throw new Error('Falta el correo de destino del arrendatario.');
  }

  var ubicacion = ubicarFilaRecibo_(datos.folio);
  var recibo = ubicacion.filaObjeto;
  if (recibo.estado === 'confirmado') {
    throw new Error('El recibo folio ' + recibo.folio + ' ya fue confirmado por el arrendatario.');
  }

  var asunto = 'Comprobante de pago — folio ' + recibo.folio + ' — ' + recibo.id_pieza;
  var cuerpo =
    'Comprobante interno de pago — folio ' + recibo.folio + '\n\n' +
    'Arrendatario: ' + recibo.inquilino + '\n' +
    'Pieza: ' + recibo.id_pieza + '\n' +
    'Monto: ' + recibo.monto + '\n' +
    'Fecha de pago: ' + recibo.fecha_pago + '\n' +
    'Periodo cubierto: ' + recibo.periodo_desde + ' a ' + recibo.periodo_hasta + '\n\n' +
    'Este comprobante es interno y no constituye un documento tributario ' +
    '(boleta/factura del SII).\n';

  GmailApp.sendEmail(datos.correoDestino, asunto, cuerpo);

  recibo.estado = 'enviado';
  recibo.correo_envio = datos.correoDestino;
  recibo.fecha_envio = Utilities.formatDate(new Date(), Session.getScriptTimeZone() || 'America/Santiago', 'yyyy-MM-dd HH:mm:ss');
  guardarFilaRecibo_(ubicacion.hoja, ubicacion.lectura, recibo);

  registrarAuditoria_('enviar_recibo_correo', recibo.folio + ' — ' + datos.correoDestino);

  return obtenerRecibosDeContrato(recibo.id_reserva);
}

/**
 * `google.script.run.marcarReciboConfirmado(datos)` — cierra la
 * trazabilidad `enviado -> confirmado` (técnico §6.7) como acción manual
 * del dueño mientras no exista el link único / respuesta automática por
 * WhatsApp (F2.1/F2.2, ver nota de cabecera).
 */
function marcarReciboConfirmado(datos) {
  requerirAcceso_();
  if (!datos || !datos.folio) {
    throw new Error('Falta folio.');
  }

  var ubicacion = ubicarFilaRecibo_(datos.folio);
  var recibo = ubicacion.filaObjeto;
  if (recibo.estado !== 'enviado') {
    throw new Error(
      'Solo se puede confirmar un recibo en estado "enviado" (estado actual: "' + recibo.estado + '").'
    );
  }

  recibo.estado = 'confirmado';
  recibo.fecha_confirmacion = Utilities.formatDate(new Date(), Session.getScriptTimeZone() || 'America/Santiago', 'yyyy-MM-dd HH:mm:ss');
  guardarFilaRecibo_(ubicacion.hoja, ubicacion.lectura, recibo);

  registrarAuditoria_(
    'confirmar_recibo',
    recibo.folio + ' — marcado manualmente por el dueño (sin link único automático; fuera de alcance F5.16.b, depende de F2.1/F2.2)'
  );

  return obtenerRecibosDeContrato(recibo.id_reserva);
}

/** Devuelve la hoja `Multas`, creándola de forma perezosa si no existe
 * todavía (mismo patrón que `hojaRecibos_`/`hojaPagos_`) — ver nota de
 * aprovisionamiento en `scripts/esquema_sheets.py`. F5.16.c. */
function hojaMultas_() {
  var libro = SpreadsheetApp.getActiveSpreadsheet();
  var hoja = libro.getSheetByName(NOMBRE_HOJA_MULTAS_);
  if (!hoja) {
    hoja = libro.insertSheet(NOMBRE_HOJA_MULTAS_);
    hoja.appendRow(ENCABEZADOS_MULTAS_);
    hoja.setFrozenRows(1);
  }
  return hoja;
}

function ubicarFilaMulta_(idMulta) {
  var hoja = hojaMultas_();
  var lectura = leerHojaComoObjetos_(hoja);
  var filaObjeto = lectura.filas.filter(function (m) { return m.id_multa === idMulta; })[0];
  if (!filaObjeto) {
    throw new Error('No existe la multa con id "' + idMulta + '".');
  }
  return { hoja: hoja, lectura: lectura, filaObjeto: filaObjeto };
}

function guardarFilaMulta_(hoja, lectura, filaObjeto) {
  var filaValores = lectura.encabezados.map(function (col) {
    return filaObjeto[col] !== undefined ? filaObjeto[col] : '';
  });
  hoja.getRange(filaObjeto._fila, 1, 1, lectura.encabezados.length).setValues([filaValores]);
}

/**
 * `google.script.run.registrarMulta(datos)` — alta de una multa (F5.16.c,
 * técnico §6.7): monto, motivo, fecha del hecho y contrato/alojamiento
 * asociado. Entidad SEPARADA de un recibo/pago: registrarla no mueve
 * `pagado_hasta` ni ninguna otra columna de `Reservas` — es un cargo
 * pendiente, no un pago recibido. Nace en estado `pendiente`.
 */
function registrarMulta(datos) {
  requerirAcceso_();
  if (!datos || !datos.idReserva || !datos.monto || !datos.motivo || !datos.fechaMulta) {
    throw new Error('Faltan campos obligatorios (idReserva, monto, motivo, fechaMulta).');
  }

  var correo = requerirAcceso_();
  var ubicacionReserva = ubicarFilaReserva_(datos.idReserva);
  var reserva = ubicacionReserva.filaObjeto;

  var idMulta = Utilities.getUuid();
  var filaMulta = [
    idMulta,
    reserva.id,
    reserva.id_pieza,
    Utilities.formatDate(new Date(), Session.getScriptTimeZone() || 'America/Santiago', 'yyyy-MM-dd HH:mm:ss'),
    formatearFechaISO_(datos.fechaMulta),
    datos.monto,
    datos.motivo,
    'pendiente',
    correo || '',
    ''
  ];
  hojaMultas_().appendRow(filaMulta);

  registrarAuditoria_(
    'registrar_multa',
    datos.idReserva + ' — ' + reserva.nombre_huesped + ' (' + reserva.id_pieza + ') — ' +
      datos.motivo + ' (' + datos.monto + ')'
  );

  return {
    idMulta: idMulta,
    multas: obtenerMultasDeContrato(datos.idReserva),
    historico: obtenerHistoricoDeContrato(datos.idReserva)
  };
}

/**
 * `google.script.run.obtenerMultasDeContrato(idReserva)` — histórico de
 * multas de un contrato, más reciente primero (mismo patrón que
 * `obtenerPagosDeContrato`/`obtenerRecibosDeContrato`).
 */
function obtenerMultasDeContrato(idReserva) {
  requerirAcceso_();
  var multas = leerHojaComoObjetos_(hojaMultas_()).filas;
  var idBuscado = normalizarId_(idReserva);
  return multas
    .filter(function (m) { return normalizarId_(m.id_reserva) === idBuscado; })
    .map(function (m) {
      return {
        idMulta: aTextoSeguro_(m.id_multa),
        fecha_registro: aTextoSeguro_(m.fecha_registro),
        fecha_multa: aFechaSoloDia_(m.fecha_multa),
        monto: aTextoSeguro_(m.monto),
        motivo: aTextoSeguro_(m.motivo),
        estado: aTextoSeguro_(m.estado),
        registrado_por: aTextoSeguro_(m.registrado_por),
        fecha_pago: aFechaSoloDia_(m.fecha_pago)
      };
    })
    .reverse();
}

/**
 * `google.script.run.marcarMultaPagada(datos)` — el arrendatario pagó la
 * multa. Solo válida desde `pendiente` (no se puede "pagar" una multa ya
 * anulada). Deliberadamente NO toca `pagado_hasta` de `Reservas` (una
 * multa es un cargo aparte del arriendo mensual, técnico §6.7) ni genera
 * un folio de `Recibos` — el histórico combinado la muestra igual sin
 * necesidad de mezclar los modelos de datos.
 */
function marcarMultaPagada(datos) {
  requerirAcceso_();
  if (!datos || !datos.idMulta) {
    throw new Error('Falta idMulta.');
  }
  var ubicacion = ubicarFilaMulta_(datos.idMulta);
  var multa = ubicacion.filaObjeto;
  if (multa.estado !== 'pendiente') {
    throw new Error('Solo se puede marcar pagada una multa "pendiente" (estado actual: "' + multa.estado + '").');
  }
  multa.estado = 'pagada';
  multa.fecha_pago = formatearFechaISO_(datos.fechaPago || new Date());
  guardarFilaMulta_(ubicacion.hoja, ubicacion.lectura, multa);

  registrarAuditoria_('marcar_multa_pagada', datos.idMulta + ' — ' + multa.id_reserva);

  return {
    multas: obtenerMultasDeContrato(multa.id_reserva),
    historico: obtenerHistoricoDeContrato(multa.id_reserva)
  };
}

/**
 * `google.script.run.anularMulta(datos)` — regla transversal "cancelar,
 * no borrar" (técnico §6.7): una multa mal registrada nunca se elimina de
 * la hoja, se anula (misma filosofía que `rechazarReserva` en
 * `ReservasServidor.gs`, F5.9, que cambia `estado = cancelada`).
 */
function anularMulta(datos) {
  requerirAcceso_();
  if (!datos || !datos.idMulta) {
    throw new Error('Falta idMulta.');
  }
  var ubicacion = ubicarFilaMulta_(datos.idMulta);
  var multa = ubicacion.filaObjeto;
  if (multa.estado === 'anulada') {
    throw new Error('La multa "' + datos.idMulta + '" ya está anulada.');
  }
  multa.estado = 'anulada';
  guardarFilaMulta_(ubicacion.hoja, ubicacion.lectura, multa);

  registrarAuditoria_(
    'anular_multa',
    datos.idMulta + ' — ' + multa.id_reserva + (datos.motivo ? ' — motivo: ' + datos.motivo : '')
  );

  return {
    multas: obtenerMultasDeContrato(multa.id_reserva),
    historico: obtenerHistoricoDeContrato(multa.id_reserva)
  };
}

/**
 * `google.script.run.obtenerHistoricoDeContrato(idReserva)` — F5.16.c,
 * subtarea 2/2: línea de tiempo única, ordenada cronológicamente
 * (descendente, más reciente primero — mismo criterio que los otros
 * históricos de este archivo), que combina `Pagos`, `Recibos` y `Multas`
 * de un contrato. Cada elemento normaliza `tipo`/`monto`/`fecha`/`estado`
 * para que el cliente pinte una sola lista sin conocer los tres modelos
 * de datos distintos. La fecha usada para ordenar es la más significativa
 * de cada tipo de movimiento: `fecha_pago` en pagos, `fecha_generacion`
 * en recibos, `fecha_multa` en multas.
 */
function obtenerHistoricoDeContrato(idReserva) {
  requerirAcceso_();
  var idBuscado = normalizarId_(idReserva);

  var pagos = leerHojaComoObjetos_(hojaPagos_()).filas
    .filter(function (p) { return normalizarId_(p.id_reserva) === idBuscado; })
    .map(function (p) {
      return {
        tipo: 'pago',
        fecha: aFechaSoloDia_(p.fecha_pago),
        monto: aTextoSeguro_(p.monto),
        estado: p.id_recibo_generado ? 'con recibo' : 'sin recibo',
        detalle: 'Cubre hasta ' + aFechaSoloDia_(p.cubre_hasta)
      };
    });

  var recibos = leerHojaComoObjetos_(hojaRecibos_()).filas
    .filter(function (r) { return normalizarId_(r.id_reserva) === idBuscado; })
    .map(function (r) {
      return {
        tipo: 'recibo',
        fecha: aTextoSeguro_(r.fecha_generacion).slice(0, 10) || aFechaSoloDia_(r.fecha_pago),
        monto: aTextoSeguro_(r.monto),
        estado: aTextoSeguro_(r.estado),
        detalle: 'Folio ' + aTextoSeguro_(r.folio)
      };
    });

  var multas = leerHojaComoObjetos_(hojaMultas_()).filas
    .filter(function (m) { return normalizarId_(m.id_reserva) === idBuscado; })
    .map(function (m) {
      return {
        tipo: 'multa',
        fecha: aFechaSoloDia_(m.fecha_multa),
        monto: aTextoSeguro_(m.monto),
        estado: aTextoSeguro_(m.estado),
        detalle: aTextoSeguro_(m.motivo)
      };
    });

  return pagos.concat(recibos, multas).sort(function (a, b) {
    return (b.fecha || '').localeCompare(a.fecha || '');
  });
}
