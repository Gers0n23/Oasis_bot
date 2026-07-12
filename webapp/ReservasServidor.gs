/**
 * Funciones de servidor (Apps Script) para la bandeja de aprobación de
 * Reservas. Historia F5.9 — Docs/desarrollo_tecnico.md §6.7 (módulo 2)
 * y §6.1 (`confirmar_prereserva`, la tool equivalente del agente).
 * Reemplaza los arreglos `*_EJEMPLO` client-side de `Reservas.html`
 * (F5.4) por lecturas/escrituras reales sobre
 * `SpreadsheetApp.getActiveSpreadsheet()` (proyecto ya container-bound
 * desde F5.1), siguiendo el mismo patrón que `PiezasServidor.gs` (F5.8):
 * guardia `requerirAcceso_()` en cada función expuesta + log de
 * auditoría (`registrarAuditoria_`) en cada escritura.
 *
 * Modelo de datos real de `Reservas` (técnico §3.2):
 * `id | id_pieza | nombre_huesped | telefono | canal | fecha_inicio |
 * fecha_fin | monto | comision_pct | monto_neto | pagado_hasta | estado
 * (prereserva/confirmada/finalizada/cancelada) | notas`
 *
 * Reutiliza de `PiezasServidor.gs` (mismo proyecto Apps Script, mismo
 * scope global): `NOMBRE_HOJA_PIEZAS_`, `NOMBRE_HOJA_RESERVAS_`,
 * `obtenerHoja_`, `leerHojaComoObjetos_`. No se redeclaran aquí.
 *
 * Regla de oro (técnico §4.3/§6.7): "Confirmar" y "Rechazar" los
 * ejecuta siempre un humano autenticado (nunca el bot); "cancelar, no
 * borrar" — `rechazarReserva` nunca hace `deleteRow` sobre `Reservas`,
 * solo cambia `estado` a `cancelada`.
 *
 * TODO(F2.1/F2.2): el envío por WhatsApp de la confirmación con la
 * dirección exacta al huésped (técnico §6.1, punto 2 de
 * `confirmar_prereserva`: "envía al huésped la confirmación con la
 * dirección exacta") queda explícitamente FUERA de alcance de esta
 * tarjeta — depende del webhook/envío de mensajes de WhatsApp (F2.2),
 * que a su vez depende de la cuenta Meta for Developers (F2.1), ambas
 * bloqueadas por pasos manuales del PO. Mismo patrón de punto de
 * extensión usado en `app/google_service.py`/`app/llm_service.py`
 * (F2.4/F2.5, parámetro `notificar_callback`): cuando F2.2 exista, el
 * punto natural de integración es justo después de
 * `registrarAuditoria_('confirmar_reserva', ...)` en `confirmarReserva`
 * de este archivo.
 */

// Prefijo de título usado por `_crear_evento_prereserva` en
// `app/google_service.py` (F2.4) al crear el evento de Calendar de una
// prereserva. Debe mantenerse en sincronía con ese módulo Python si
// alguna vez cambia la convención (técnico §3.3, punto 3).
var PREFIJO_EVENTO_PRERESERVA_ = 'PRERESERVA - ';

/**
 * Convierte un valor de celda de Sheets (puede llegar como objeto
 * `Date` si la columna tiene formato de fecha, o como texto ISO
 * `AAAA-MM-DD` si se escribió como texto plano, p. ej. desde
 * `app/google_service.py`) a un objeto `Date`.
 *
 * Corrección puntual (bug reportado por el PO: una prereserva creada
 * para 2026-09-09 → 2026-09-11 se mostraba en la bandeja como
 * 2026-09-08 → 2026-09-10, un día antes). Causa raíz: `new Date(texto)`
 * interpreta un ISO `AAAA-MM-DD` como **medianoche UTC** (spec de JS),
 * y `formatearFechaISO_` luego lo formatea en huso horario
 * `America/Santiago` (detrás de UTC) — el retroceso de huso corre la
 * fecha un día hacia atrás. Se evita construyendo el `Date` a partir de
 * los componentes año/mes/día directamente en huso local del script, en
 * vez de dejar que el constructor de `Date` interprete el string como
 * UTC.
 */
function aFecha_(valor) {
  if (valor instanceof Date) return valor;
  if (typeof valor === 'string') {
    var coincidencia = valor.match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (coincidencia) {
      return new Date(Number(coincidencia[1]), Number(coincidencia[2]) - 1, Number(coincidencia[3]));
    }
  }
  return new Date(valor);
}

/** Formatea una fecha como texto ISO `AAAA-MM-DD` (solo fecha, sin hora). */
function formatearFechaISO_(fecha) {
  if (!fecha) return '';
  var d = aFecha_(fecha);
  if (isNaN(d.getTime())) return '';
  var iso = Utilities.formatDate(d, Session.getScriptTimeZone() || 'America/Santiago', 'yyyy-MM-dd');
  return iso;
}

/**
 * Busca, dentro del calendario `idCalendario`, el evento de una
 * prereserva creado por `app/google_service.py`
 * (`_crear_evento_prereserva`, técnico §3.3 punto 3) que corresponda al
 * rango `[fechaInicio, fechaFin)` (fin exclusivo, misma convención de
 * evento de día completo).
 *
 * Caso borde documentado (no cubierto por el diseño original, técnico
 * §3.2): la hoja `Reservas` NO tiene una columna `id_evento_calendar`
 * que enlace cada fila con su evento de Calendar — `crear_prereserva`
 * (F2.4) solo devuelve el `id` del evento en memoria (para
 * `notificar_callback`), nunca lo persiste. Esta función hace
 * *coincidencia por rango de fechas + prefijo de título* como mejor
 * esfuerzo: busca eventos que empiecen exactamente en `fechaInicio` y
 * terminen exactamente en `fechaFin`, cuyo título empiece con
 * `PREFIJO_EVENTO_PRERESERVA_`. Si hay más de una coincidencia (dos
 * prereservas distintas con las mismas fechas exactas en la misma
 * pieza, escenario ya de por sí anómalo porque no deberían poder
 * solaparse ni coincidir exactamente sin que una de las dos fallara la
 * re-verificación de disponibilidad de F2.4), se toma la primera y se
 * registra advertencia en el log de ejecución de Apps Script — no
 * bloquea la operación de negocio.
 *
 * Recomendación dejada para una futura tarjeta técnica (no ejecutable
 * en F5.9 porque tocaría `app/google_service.py`, fuera del alcance de
 * esta historia): agregar una columna `id_evento_calendar` a `Reservas`
 * para que esta búsqueda sea exacta en vez de heurística. Ver nota
 * agregada en técnico §6.7.
 */
function buscarEventoPrereserva_(idCalendario, fechaInicio, fechaFin) {
  if (!idCalendario) return null;
  var calendario = CalendarApp.getCalendarById(idCalendario);
  if (!calendario) return null;

  var inicio = aFecha_(fechaInicio);
  var fin = aFecha_(fechaFin);
  // Se amplía un día a cada lado para tolerar el desfase de huso
  // horario entre cómo Sheets/Python guardó la fecha y cómo Calendar
  // interpreta el evento de día completo.
  var desde = new Date(inicio.getTime() - 24 * 60 * 60 * 1000);
  var hasta = new Date(fin.getTime() + 24 * 60 * 60 * 1000);

  var eventos = calendario.getEvents(desde, hasta);
  var coincidencias = eventos.filter(function (evento) {
    if (evento.getTitle().indexOf(PREFIJO_EVENTO_PRERESERVA_) !== 0) return false;
    return formatearFechaISO_(evento.getStartTime()) === formatearFechaISO_(inicio) &&
      formatearFechaISO_(evento.getEndTime()) === formatearFechaISO_(fin);
  });

  if (coincidencias.length === 0) return null;
  if (coincidencias.length > 1) {
    Logger.log(
      'buscarEventoPrereserva_: ' + coincidencias.length + ' coincidencias para ' +
      idCalendario + ' [' + formatearFechaISO_(inicio) + ', ' + formatearFechaISO_(fin) +
      '); se usa la primera (caso borde, ver comentario en ReservasServidor.gs).'
    );
  }
  return coincidencias[0];
}

/** Devuelve `{id_pieza: id_calendario}` a partir de la hoja `Piezas`. */
function calcularCalendarioPorPieza_() {
  var piezas = leerHojaComoObjetos_(obtenerHoja_(NOMBRE_HOJA_PIEZAS_)).filas;
  var mapa = {};
  piezas.forEach(function (p) { mapa[p.id_pieza] = p.id_calendario; });
  return mapa;
}

/**
 * `google.script.run.obtenerReservas()` — todas las filas de `Reservas`
 * tal cual (sin filtrar por estado; el filtro "solo prereserva" para la
 * bandeja "Por confirmar" y el cálculo de días ocupados del calendario
 * visual los hace el cliente, igual que `Piezas.html` hace con
 * `obtenerPiezas()`). Fechas devueltas como texto ISO `AAAA-MM-DD` para
 * que el cliente no dependa de cómo Sheets tipó la celda.
 */
function obtenerReservas() {
  requerirAcceso_();
  var reservas = leerHojaComoObjetos_(obtenerHoja_(NOMBRE_HOJA_RESERVAS_)).filas;
  return reservas.map(function (r) {
    return {
      id: r.id,
      id_pieza: r.id_pieza,
      nombre_huesped: r.nombre_huesped,
      telefono: r.telefono,
      canal: r.canal,
      fecha_inicio: formatearFechaISO_(r.fecha_inicio),
      fecha_fin: formatearFechaISO_(r.fecha_fin),
      monto: r.monto,
      comision_pct: r.comision_pct,
      monto_neto: r.monto_neto,
      pagado_hasta: r.pagado_hasta ? formatearFechaISO_(r.pagado_hasta) : '',
      estado: r.estado,
      notas: r.notas
    };
  });
}

/**
 * Localiza la fila de `Reservas` con `id === idReserva`. Lanza si no
 * existe. Devuelve `{hoja, lectura, filaObjeto}` para que las funciones
 * de escritura reutilicen la misma lectura.
 */
function ubicarFilaReserva_(idReserva) {
  var hoja = obtenerHoja_(NOMBRE_HOJA_RESERVAS_);
  var lectura = leerHojaComoObjetos_(hoja);
  var filaObjeto = lectura.filas.filter(function (r) { return r.id === idReserva; })[0];
  if (!filaObjeto) {
    throw new Error('No existe la reserva "' + idReserva + '".');
  }
  return { hoja: hoja, lectura: lectura, filaObjeto: filaObjeto };
}

/** Escribe de vuelta `filaObjeto` completo en su fila real de `Reservas`. */
function guardarFilaReserva_(hoja, lectura, filaObjeto) {
  var filaValores = lectura.encabezados.map(function (col) {
    return filaObjeto[col] !== undefined ? filaObjeto[col] : '';
  });
  hoja.getRange(filaObjeto._fila, 1, 1, lectura.encabezados.length).setValues([filaValores]);
}

/**
 * `google.script.run.confirmarReserva(idReserva)` — equivalente humano
 * de la tool `confirmar_prereserva` (técnico §6.1): cambia
 * `estado = confirmada` en `Reservas` y renombra el evento de Calendar
 * a `RESERVA - {nombre} - {canal}` (misma convención de técnico §3.3
 * punto 3). Solo procede si el estado actual es `prereserva` (evita
 * reconfirmar una reserva ya confirmada/cancelada/finalizada por
 * error). Si no se encuentra el evento de Calendar (ver caso borde de
 * `buscarEventoPrereserva_`), la fila de Sheets igual se confirma —
 * queda como advertencia visible para el cliente, no bloquea la
 * decisión humana de negocio.
 *
 * TODO(F2.1/F2.2): notificar al huésped por WhatsApp con la dirección
 * exacta — ver comentario de cabecera de este archivo.
 */
function confirmarReserva(idReserva) {
  requerirAcceso_();
  if (!idReserva) throw new Error('Falta idReserva.');

  var ubicacion = ubicarFilaReserva_(idReserva);
  var reserva = ubicacion.filaObjeto;
  if (reserva.estado !== 'prereserva') {
    throw new Error(
      'Solo se puede confirmar una reserva en estado "prereserva" ' +
      '(estado actual: "' + reserva.estado + '").'
    );
  }

  reserva.estado = 'confirmada';
  guardarFilaReserva_(ubicacion.hoja, ubicacion.lectura, reserva);

  var idCalendario = calcularCalendarioPorPieza_()[reserva.id_pieza];
  var evento = buscarEventoPrereserva_(idCalendario, reserva.fecha_inicio, reserva.fecha_fin);
  var avisoCalendario = '';
  if (evento) {
    evento.setTitle('RESERVA - ' + reserva.nombre_huesped + ' - ' + reserva.canal);
  } else {
    avisoCalendario =
      ' (aviso: no se encontró el evento correspondiente en Calendar para renombrarlo; ' +
      'revísalo manualmente — ver técnico §6.7, caso borde F5.9)';
  }

  registrarAuditoria_(
    'confirmar_reserva',
    idReserva + ' — ' + reserva.nombre_huesped + ' (' + reserva.id_pieza + ')' + avisoCalendario
  );

  var resultado = obtenerReservas();
  return { reservas: resultado, avisoCalendario: avisoCalendario };
}

/**
 * `google.script.run.rechazarReserva(idReserva, motivo)` — cambia
 * `estado = cancelada` en `Reservas` (nunca borra la fila, regla
 * "cancelar, no borrar", técnico §6.7) y elimina el evento
 * `PRERESERVA - {nombre}` correspondiente en Calendar, liberando esas
 * fechas para otras consultas de disponibilidad (`consultar_
 * disponibilidad`, técnico §4.3, punto 1) — a diferencia de la fila de
 * Sheets, el evento de Calendar SÍ se borra porque una prereserva
 * rechazada nunca llegó a ser una ocupación real; conservarlo
 * bloquearía esas fechas para siempre sin motivo de negocio. Solo
 * procede si el estado actual es `prereserva` (mismo criterio que
 * `confirmarReserva`; rechazar una reserva ya `confirmada` es en la
 * práctica una cancelación distinta, fuera de alcance de esta
 * tarjeta).
 */
function rechazarReserva(idReserva, motivo) {
  requerirAcceso_();
  if (!idReserva) throw new Error('Falta idReserva.');

  var ubicacion = ubicarFilaReserva_(idReserva);
  var reserva = ubicacion.filaObjeto;
  if (reserva.estado !== 'prereserva') {
    throw new Error(
      'Solo se puede rechazar una reserva en estado "prereserva" ' +
      '(estado actual: "' + reserva.estado + '").'
    );
  }

  reserva.estado = 'cancelada';
  if (motivo) {
    reserva.notas = (reserva.notas ? reserva.notas + ' | ' : '') + 'Rechazada: ' + motivo;
  }
  guardarFilaReserva_(ubicacion.hoja, ubicacion.lectura, reserva);

  var idCalendario = calcularCalendarioPorPieza_()[reserva.id_pieza];
  var evento = buscarEventoPrereserva_(idCalendario, reserva.fecha_inicio, reserva.fecha_fin);
  var avisoCalendario = '';
  if (evento) {
    evento.deleteEvent();
  } else {
    avisoCalendario =
      ' (aviso: no se encontró el evento correspondiente en Calendar para liberarlo; ' +
      'revísalo manualmente — ver técnico §6.7, caso borde F5.9)';
  }

  registrarAuditoria_(
    'rechazar_reserva',
    idReserva + ' — ' + reserva.nombre_huesped + ' (' + reserva.id_pieza + ')' +
      (motivo ? ' — motivo: ' + motivo : '') + avisoCalendario
  );

  var resultado = obtenerReservas();
  return { reservas: resultado, avisoCalendario: avisoCalendario };
}
