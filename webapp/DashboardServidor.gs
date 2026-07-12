/**
 * Funciones de servidor (Apps Script) para el Dashboard financiero +
 * ocupación + gasto LLM. Historia F5.12 — Docs/desarrollo_tecnico.md
 * §6.7 (módulo 5) y §6.2 (módulo financiero: "mismos datos que el
 * reporte automático" semanal/mensual de WhatsApp a los dueños).
 * Reemplaza los valores de EJEMPLO de `Dashboard.html` (F5.7) por
 * agregaciones reales sobre `SpreadsheetApp.getActiveSpreadsheet()`
 * (proyecto ya container-bound, F5.1), siguiendo el mismo patrón que
 * `PiezasServidor.gs`/`ReservasServidor.gs`/
 * `AlojamientosMensualesServidor.gs`: guardia `requerirAcceso_()` en la
 * única función expuesta al cliente. Este archivo no escribe nada en
 * Sheets (solo lecturas/agregaciones), así que no llama a
 * `registrarAuditoria_()` — mismo criterio que "leer no se audita" ya
 * usado implícitamente por `obtenerPiezas`/`obtenerReservas`.
 *
 * Reutiliza de los archivos ya cargados en el mismo proyecto Apps
 * Script (mismo scope global, no se redeclaran aquí):
 * `NOMBRE_HOJA_PIEZAS_`, `NOMBRE_HOJA_RESERVAS_`, `obtenerHoja_`,
 * `leerHojaComoObjetos_`, `aFecha_` (`PiezasServidor.gs`/
 * `ReservasServidor.gs`) y `obtenerContratosMensuales()`
 * (`AlojamientosMensualesServidor.gs`, panel "Próximos vencimientos" —
 * son los mismos contratos mensuales que ya calcula la pestaña
 * "Alojamientos", no se reimplementa esa lógica ni el heurístico
 * `esContratoMensual_`).
 *
 * Panel "Gasto LLM por modelo": lee la hoja `Metricas_Modelos`
 * (`fecha | telefono | modelo_usado | latencia_segundos |
 * tokens_entrada | tokens_salida | costo_usd | notas`, técnico §3.2),
 * EXACTAMENTE el mismo esquema de columnas que escribe
 * `GoogleService.registrar_metrica_modelo` (`app/google_service.py`,
 * F2.11) — se replica aquí, no se inventa un esquema distinto. El
 * tablero (F5.12) marcaba este panel como bloqueado hasta que F2.11
 * implementara esa escritura/lectura, pero F2.11 ya está ✅ Hecho, así
 * que esta misma tarjeta lo conecta con datos reales en vez de dejarlo
 * pendiente.
 *
 * Decisiones de cálculo — técnico §6.2 no fija fórmulas exactas para el
 * Dashboard (solo dice que el reporte semanal/mensual muestra
 * "ingresos, gastos, neto, ocupación % y piezas problema"); quedan
 * documentadas aquí y en técnico §6.7 como caso borde de esta tarjeta:
 *
 * 1. Periodo: siempre el MES EN CURSO (huso `Session.getScriptTimeZone()`),
 *    no un rango elegible por el usuario todavía (fuera de alcance).
 * 2. Ingresos (brutos/netos): suma de `monto`/`monto_neto` de `Reservas`
 *    con `estado` en (`confirmada`, `finalizada`) cuya `fecha_inicio`
 *    cae dentro del mes en curso — literal a como técnico §6.2 describe
 *    el cálculo ("con comision_pct/monto_neto en Reservas ... se
 *    calcula el neto mensual"), sin agregar una fuente de datos nueva.
 *    Limitación conocida: un contrato MENSUAL activo desde un mes
 *    anterior no vuelve a sumar ingreso en los meses siguientes con
 *    esta regla (su fila de `Reservas` solo se creó una vez, al
 *    firmarlo) — el ingreso recurrente real de esos meses vive en la
 *    hoja `Pagos` (F5.16.b), no en `Reservas`. Conectar `Pagos` a este
 *    KPI queda como recomendación técnica para una tarjeta futura (no
 *    ejecutada aquí para no ampliar el alcance de F5.12 más allá de
 *    "reutilizar los cálculos de técnico §6.2").
 * 3. Ocupación %: noches de `Reservas` (`confirmada`/`finalizada`) que
 *    SE SOLAPAN con el mes en curso (a diferencia del punto 2, aquí sí
 *    importa la estadía completa, no solo su inicio, para no subestimar
 *    la ocupación de una estadía que empezó el mes anterior), sobre el
 *    total de noches disponibles (`piezas activas` × días del mes).
 *    Se calculó a partir de `Reservas` (no de Calendar/`CalendarApp`)
 *    porque ya se lee esa hoja para el punto 2 y evita una segunda
 *    fuente de datos con cuota de API aparte — coherente con que
 *    `Reservas` es "el registro operacional y contable" (técnico §3.2).
 * 4. Gastos: hoja `Gastos` (técnico §3.2) — TODAVÍA NO EXISTE en el
 *    spreadsheet real porque su tarjeta de origen (F4.3, agente
 *    administrador + mini-ERP, Fase 4) sigue en Backlog (ver
 *    `Docs/TABLERO.md`). Se lee de forma opcional/perezosa
 *    (`obtenerHojaOpcional_`): si no existe, `gastos = 0` y
 *    `gastosDisponibles = false` para que el cliente lo muestre como
 *    "sin datos" en vez de un cero real (evitar el falso mensaje de
 *    "no hay gastos este mes"). Cuando F4.3 cree esa hoja, este archivo
 *    ya queda listo para leerla sin cambios.
 */

var NOMBRE_HOJA_GASTOS_ = 'Gastos';
var NOMBRE_HOJA_METRICAS_MODELOS_ = 'Metricas_Modelos';

/** Devuelve la hoja pedida o `null` si no existe (a diferencia de
 * `obtenerHoja_`, que lanza) — para hojas cuya existencia depende de
 * una tarjeta que todavía no se ejecutó (ej. `Gastos`, F4.3). */
function obtenerHojaOpcional_(nombre) {
  return SpreadsheetApp.getActiveSpreadsheet().getSheetByName(nombre) || null;
}

/**
 * Rango del mes en curso en el huso horario del script (mismo huso que
 * usa `formatearFechaISO_` en `ReservasServidor.gs`).
 * `finExclusivo` es el primer instante del mes siguiente (para
 * comparaciones de solape "medio abierto", igual convención que los
 * eventos de día completo de Calendar, técnico §3.3 punto 3); `fin` es
 * el último instante del mes en curso (para comparaciones "menor o
 * igual que" sobre fechas de solo-día).
 */
function obtenerRangoMesActual_() {
  var huso = Session.getScriptTimeZone() || 'America/Santiago';
  var hoy = new Date();
  var anio = Number(Utilities.formatDate(hoy, huso, 'yyyy'));
  var mes = Number(Utilities.formatDate(hoy, huso, 'MM')) - 1;
  var inicio = new Date(anio, mes, 1);
  var finExclusivo = new Date(anio, mes + 1, 1);
  var fin = new Date(finExclusivo.getTime() - 1);
  var dias = Math.round((finExclusivo.getTime() - inicio.getTime()) / (24 * 60 * 60 * 1000));
  return { inicio: inicio, fin: fin, finExclusivo: finExclusivo, dias: dias, anio: anio, mes: mes };
}

/**
 * Agrega la hoja `Metricas_Modelos` por `modelo_usado`: costo USD
 * acumulado (suma de `costo_usd`) y latencia media (promedio de
 * `latencia_segundos`), sin filtrar por periodo — a diferencia de los
 * KPI financieros, esta telemetría alimenta la decisión de F2.8 (Modo
 * Copiloto A/B) sobre el histórico completo, no solo el mes en curso.
 * Si la hoja todavía no tiene filas (backend F2.11 recién conectado en
 * producción, sin tráfico real todavía) devuelve una lista vacía.
 */
function obtenerGastoLlmPorModelo_() {
  var hoja = obtenerHojaOpcional_(NOMBRE_HOJA_METRICAS_MODELOS_);
  if (!hoja) return [];
  var filas = leerHojaComoObjetos_(hoja).filas;
  var acumulado = {};
  filas.forEach(function (f) {
    var modelo = f.modelo_usado;
    if (!modelo) return;
    if (!acumulado[modelo]) {
      acumulado[modelo] = { costo: 0, latenciaSuma: 0, cantidad: 0 };
    }
    acumulado[modelo].costo += Number(f.costo_usd) || 0;
    acumulado[modelo].latenciaSuma += Number(f.latencia_segundos) || 0;
    acumulado[modelo].cantidad += 1;
  });
  return Object.keys(acumulado).map(function (modelo) {
    var datos = acumulado[modelo];
    return {
      modelo: modelo,
      costoUsd: datos.costo,
      latenciaMediaSegundos: datos.cantidad > 0 ? datos.latenciaSuma / datos.cantidad : 0,
      cantidadInvocaciones: datos.cantidad
    };
  }).sort(function (a, b) { return b.costoUsd - a.costoUsd; });
}

/**
 * `google.script.run.obtenerResumenDashboard()` — único punto de
 * entrada del Dashboard: devuelve en una sola llamada todo lo que la
 * pantalla necesita pintar (KPIs, barras de ingresos por pieza/canal,
 * reservas por confirmar, próximos vencimientos y gasto LLM por
 * modelo), evitando varios viajes `google.script.run` para una sola
 * carga de página.
 */
function obtenerResumenDashboard() {
  requerirAcceso_();

  var piezas = leerHojaComoObjetos_(obtenerHoja_(NOMBRE_HOJA_PIEZAS_)).filas;
  var piezasActivas = piezas.filter(function (p) { return p.estado === 'activa'; });
  var reservas = leerHojaComoObjetos_(obtenerHoja_(NOMBRE_HOJA_RESERVAS_)).filas;
  var rango = obtenerRangoMesActual_();

  // --- Ingresos (punto 2 de la nota de cabecera): por fecha_inicio dentro del mes ---
  var reservasDelMes = reservas.filter(function (r) {
    if (r.estado !== 'confirmada' && r.estado !== 'finalizada') return false;
    var inicio = aFecha_(r.fecha_inicio);
    return !isNaN(inicio.getTime()) && inicio >= rango.inicio && inicio <= rango.fin;
  });

  var ingresosBrutos = 0;
  var ingresosNetos = 0;
  var acumuladoPiezaCanal = {};
  reservasDelMes.forEach(function (r) {
    var monto = Number(r.monto) || 0;
    var montoNeto = Number(r.monto_neto) || 0;
    ingresosBrutos += monto;
    ingresosNetos += montoNeto;
    var clave = r.id_pieza + ' · ' + (r.canal || '?');
    acumuladoPiezaCanal[clave] = (acumuladoPiezaCanal[clave] || 0) + montoNeto;
  });

  // --- Ocupación % (punto 3): noches que se solapan con el mes en curso ---
  var nochesOcupadasPorPieza = {};
  reservas.forEach(function (r) {
    if (r.estado !== 'confirmada' && r.estado !== 'finalizada') return;
    var inicio = aFecha_(r.fecha_inicio);
    var fin = aFecha_(r.fecha_fin);
    if (isNaN(inicio.getTime()) || isNaN(fin.getTime())) return;
    var desde = inicio > rango.inicio ? inicio : rango.inicio;
    var hasta = fin < rango.finExclusivo ? fin : rango.finExclusivo;
    var noches = Math.round((hasta.getTime() - desde.getTime()) / (24 * 60 * 60 * 1000));
    if (noches <= 0) return;
    nochesOcupadasPorPieza[r.id_pieza] = (nochesOcupadasPorPieza[r.id_pieza] || 0) + noches;
  });
  var totalNochesDisponibles = piezasActivas.length * rango.dias;
  var totalNochesOcupadas = 0;
  piezasActivas.forEach(function (p) {
    totalNochesOcupadas += Math.min(nochesOcupadasPorPieza[p.id_pieza] || 0, rango.dias);
  });
  var ocupacionPct = totalNochesDisponibles > 0
    ? Math.round((totalNochesOcupadas / totalNochesDisponibles) * 100)
    : 0;

  // --- Gastos (punto 4): hoja Gastos, opcional (F4.3 pendiente) ---
  var hojaGastos = obtenerHojaOpcional_(NOMBRE_HOJA_GASTOS_);
  var gastosDisponibles = !!hojaGastos;
  var gastos = 0;
  if (hojaGastos) {
    var filasGastos = leerHojaComoObjetos_(hojaGastos).filas;
    filasGastos.forEach(function (g) {
      var fecha = aFecha_(g.fecha);
      if (isNaN(fecha.getTime()) || fecha < rango.inicio || fecha > rango.fin) return;
      gastos += Number(g.monto) || 0;
    });
  }
  var neto = ingresosNetos - gastos;

  // --- Ingresos por pieza/canal (barras) ---
  var ingresosPorPiezaCanal = Object.keys(acumuladoPiezaCanal).map(function (clave) {
    return { etiqueta: clave, valor: acumuladoPiezaCanal[clave] };
  }).sort(function (a, b) { return b.valor - a.valor; }).slice(0, 6);
  var maxIngreso = ingresosPorPiezaCanal.reduce(function (m, i) { return Math.max(m, i.valor); }, 0);
  ingresosPorPiezaCanal.forEach(function (i, idx) {
    i.pctAltura = maxIngreso > 0 ? Math.round((i.valor / maxIngreso) * 100) : 0;
    i.destacado = idx === 0 && i.valor > 0;
  });

  // --- Reservas por confirmar (estado = prereserva, sin filtrar por periodo) ---
  var prereservasPendientes = reservas.filter(function (r) { return r.estado === 'prereserva'; })
    .map(function (r) {
      return { id: r.id, nombre_huesped: r.nombre_huesped, id_pieza: r.id_pieza, canal: r.canal };
    });

  // --- Próximos vencimientos: reutiliza el cálculo real de AlojamientosMensualesServidor.gs ---
  var hoy = new Date();
  hoy.setHours(0, 0, 0, 0);
  var proximosVencimientos = obtenerContratosMensuales()
    .filter(function (c) { return c.activo && c.vencePronto; })
    .map(function (c) {
      var pagadoHasta = c.pagado_hasta ? aFecha_(c.pagado_hasta) : null;
      var diasRestantes = pagadoHasta && !isNaN(pagadoHasta.getTime())
        ? Math.round((pagadoHasta.getTime() - hoy.getTime()) / (24 * 60 * 60 * 1000))
        : null;
      return {
        id_pieza: c.id_pieza,
        inquilino: c.inquilino,
        pagado_hasta: c.pagado_hasta,
        diasRestantes: diasRestantes
      };
    })
    .sort(function (a, b) { return (a.pagado_hasta || '').localeCompare(b.pagado_hasta || ''); });

  return {
    periodoEtiqueta: Utilities.formatDate(rango.inicio, Session.getScriptTimeZone() || 'America/Santiago', 'MMMM yyyy'),
    ocupacionPct: ocupacionPct,
    ingresosBrutos: ingresosBrutos,
    ingresosNetos: ingresosNetos,
    gastos: gastos,
    gastosDisponibles: gastosDisponibles,
    neto: neto,
    ingresosPorPiezaCanal: ingresosPorPiezaCanal,
    prereservasPendientes: prereservasPendientes,
    proximosVencimientos: proximosVencimientos,
    gastoLlmPorModelo: obtenerGastoLlmPorModelo_()
  };
}
