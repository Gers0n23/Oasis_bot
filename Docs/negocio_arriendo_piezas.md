# Proyecto: Negocio de arriendo de piezas — contexto comercial y formalización

**Documento de contexto de negocio** — versión 1.0 — julio 2026

> Este documento cubre el negocio: formalización tributaria, publicación en plataformas, operación diaria y roadmap comercial. El diseño técnico (arquitectura, Sheets/Calendar, agente de WhatsApp, tools, pruebas) vive en [`desarrollo_tecnico.md`](desarrollo_tecnico.md).

---

## 1. Resumen del proyecto

Negocio familiar de arriendo de piezas (habitaciones) en Chile, con dos modalidades:

- **Arriendo por días** (tipo alojamiento turístico / Airbnb)
- **Arriendo por mes** (piezas amobladas para residentes)

**Problemas actuales:**

1. Baja ocupación de las piezas.
2. Difusión insuficiente: solo se publica en Facebook Marketplace.
3. Gestión 100% manual de publicaciones y respuestas a interesados.
4. El negocio no está formalizado, lo que ha impedido publicar en plataformas como Airbnb y Booking.

**Objetivos del proyecto:**

1. Formalizar el negocio (SII, SERNATUR, patente municipal) para operar sin riesgo tributario y acceder a las grandes plataformas.
2. Publicar en Airbnb, Booking y portales de arriendo mensual (Yapo, CompartoDepto), manteniendo Facebook Marketplace.
3. Centralizar disponibilidad e información en Google Workspace (Sheets \+ Calendar) como fuente única de verdad, a costo cero o mínimo (ver detalle técnico en [`desarrollo_tecnico.md`](desarrollo_tecnico.md)).
4. Implementar un agente de IA por WhatsApp que responda consultas de interesados, informe disponibilidad real y genere prereservas, escalando a humano cuando corresponda.
5. Automatizar la difusión en redes sociales (Instagram/Facebook).

**Comisiones de plataformas:** Airbnb \~3% comisión de anfitrión / Booking \~15%.

---

## 2. FASE 0 — Formalización (semanas 1-2)

⚠️ Esta sección es un mapa general basado en información pública. **Validar los pasos tributarios con un contador** antes de ejecutar, especialmente el punto 2.4 (IVA). Los requisitos municipales varían por comuna.

### 2.1 Inicio de actividades en el SII

**Qué es:** declaración jurada ante el Servicio de Impuestos Internos sobre el comienzo del negocio. Es el primer paso de toda formalización.

**Decisión previa:** operar como **persona natural** (recomendado para partir: más simple, sin costos de constitución) o crear una sociedad. Este documento asume persona natural.

**Paso a paso:**

1. Obtener **Clave Tributaria** en [www.sii.cl](http://www.sii.cl) (si no la tienen). Requiere cédula de identidad vigente.
2. Ingresar a [www.sii.cl](http://www.sii.cl) → *Servicios online* → *RUT e inicio de actividades* → *Inicio de actividades*.
3. Completar el formulario indicando:
   - **Código(s) de actividad económica.** Consultar con contador los códigos correctos según la operación real. Códigos de referencia a evaluar: los asociados a *alojamiento turístico / hospedaje* (arriendo por días) y a *arriendo de inmuebles amoblados* (arriendo mensual). Es posible registrar más de un giro.
   - Dirección de la actividad (la casa donde están las piezas).
4. Enviar. El trámite es 100% online, gratuito e inmediato en la mayoría de los casos (puede requerir acreditar el domicilio).
5. Guardar el certificado de inicio de actividades (se descarga del mismo sitio).

**Requisitos:** ser mayor de 18 años, persona natural chilena o extranjera con residencia, y contar con clave tributaria.

### 2.2 Registro en SERNATUR (Registro Nacional de Prestadores de Servicios Turísticos)

**Qué es:** registro obligatorio por ley para servicios de alojamiento turístico (Ley 20.423 y Decreto 19). Es **gratuito** y online. Además de cumplir la ley, publica el alojamiento gratis en el buscador de servicios turísticos de Sernatur y da acceso a capacitaciones y herramientas de fomento.

**Paso a paso:**

1. Reunir antecedentes: copia de cédula/RUT del prestador, certificado de inicio de actividades del SII, y antecedentes del inmueble según lo que pida la plataforma.
2. Ir a la ficha del trámite en ChileAtiende ("Inscripción en el registro nacional de prestadores de servicios turísticos") o directamente al portal de registro de Sernatur (registro.sernatur.cl / Portal de Prestadores de Servicios Turísticos).
3. Crear cuenta de usuario, validar el correo electrónico.
4. Completar el formulario del servicio: tipo (alojamiento turístico), clase (evaluar la que mejor calce: hostal / residencial / bed & breakfast, según las definiciones de la norma NCh2760), dirección, capacidad, servicios.
5. Adjuntar la documentación solicitada y enviar.
6. En un plazo de \~5 días hábiles llega un correo confirmando el registro exitoso, o contactan para corregir documentos. El certificado de registro se descarga desde la misma plataforma.
7. **Guardar el número de registro Sernatur**: se agrega después al anuncio de Airbnb en el campo correspondiente.

### 2.3 Patente municipal / Microempresa Familiar (MEF)

**Qué es:** permiso municipal para ejercer actividad comercial. Como el negocio opera en la casa familiar, conviene evaluar la figura de **Microempresa Familiar (MEF)**, que simplifica la obtención de patente para negocios que funcionan en la vivienda de la familia (solo personas naturales).

**Paso a paso (general — varía por comuna):**

1. Llamar o visitar la Dirección de Rentas / Patentes de la municipalidad correspondiente y preguntar específicamente por: (a) patente para alojamiento/hospedaje en vivienda, y (b) si aplica la figura MEF.
2. Requisitos típicos que pedirán: inicio de actividades SII, acreditación de dominio o autorización del dueño del inmueble, declaración jurada MEF, y en algunos casos informe sanitario o de zonificación.
3. Presentar la solicitud y pagar la patente (las MEF suelen tener costos reducidos).
4. Conservar el comprobante; algunas plataformas o fiscalizaciones pueden pedirlo.

**Nota sobre resolución sanitaria:** los alojamientos turísticos deben contar con condiciones básicas (agua potable y alcantarillado). Si la casa está conectada a la red pública, en general no se requiere trámite adicional, pero confirmarlo en la municipalidad/SEREMI de Salud según la clase de alojamiento elegida.

### 2.4 Régimen tributario e IVA (⚠️ punto crítico — requiere contador)

- El SII considera que el **arriendo de inmuebles amoblados está afecto a IVA**. Esto impacta directamente el arriendo por días y el mensual amoblado.
- Existen regímenes y mecanismos simplificados para pequeños contribuyentes; el contador debe recomendar el más conveniente (por ejemplo, cómo emitir boletas, si conviene régimen Pro Pyme, tasas efectivas tras créditos, etc.).
- **Contexto importante:** la ley obliga a Airbnb a reportar al SII, dos veces al año, información de los anfitriones con alojamientos en Chile. Además, desde marzo de 2026 el SII exige a ciertas plataformas y entidades de pago verificar la situación tributaria de sus usuarios. Operar informalmente en estas plataformas ya no es viable.
- Presupuestar 1-2 sesiones con contador al inicio y luego apoyo mensual básico (declaración F29 si corresponde).

### 2.5 Checklist de salida de Fase 0

- [ ] Clave tributaria de ambos padres (o del titular elegido)
- [ ] Inicio de actividades SII con giros correctos (validados por contador)
- [ ] Registro Sernatur enviado (número de registro obtenido o en trámite)
- [ ] Consulta municipal hecha; patente/MEF en trámite
- [ ] Contador definió régimen tributario y forma de boletear
- [ ] Fotos profesionales-caseras de cada pieza tomadas (ver 3.1)

---

## 3. FASE 1 — Publicación en plataformas (semanas 2-3)

### 3.1 Preparación de material (antes de publicar en cualquier lado)

1. **Fotos** (factor \#1 de conversión). Por cada pieza: 5-10 fotos con luz natural (día, cortinas abiertas), pieza ordenada y cama hecha. Incluir: la pieza desde 2 ángulos, el baño (aclarando si es compartido), cocina, espacios comunes, fachada/entrada. Guardarlas en una carpeta de Google Drive por pieza (`/Fotos/P1`, `/Fotos/P2`, ...) con enlace compartido de solo lectura.
2. **Textos base** por pieza: título (máx \~50 caracteres, con el atributo diferenciador: "Pieza amoblada con baño privado a 5 min de metro X"), descripción (qué incluye, ambiente de la casa, quiénes viven, reglas resumidas), y lista de comodidades.
3. **Tarifario**: precio por noche, precio mensual, garantía (si aplica), y descuentos por semana/mes.
4. Todo esto se vuelca primero en el Google Sheets (fuente de verdad, detalle técnico en [`desarrollo_tecnico.md` §3.2](desarrollo_tecnico.md#32-google-sheets--la-base-de-datos)) y desde ahí se copia a cada plataforma, para que la información nazca centralizada.

### 3.2 Airbnb — paso a paso detallado

1. **Crear cuenta** en [www.airbnb.cl](http://www.airbnb.cl) a nombre del titular que hizo inicio de actividades. Verificar identidad (cédula \+ teléfono \+ correo). La verificación puede tardar hasta 24 h.
2. **"Publica tu espacio" (Airbnb Setup)**. Se crea **un anuncio por pieza**:
   - Tipo de propiedad: casa → **"Habitación privada"**.
   - Ubicación: dirección exacta (no se muestra públicamente; los huéspedes ven solo la zona hasta reservar).
   - Datos básicos: nº de huéspedes, camas, tipo de cama.
   - **Baño**: declarar honestamente si es privado o compartido y con cuántas personas se comparte. Mentir aquí genera malas reseñas que hunden el anuncio.
   - Comodidades: wifi, ropa de cama, acceso a cocina, lavadora, estacionamiento, etc. Marcar todo lo real; los filtros de búsqueda usan estos campos.
3. **Fotos y textos**: subir las fotos de Drive, título y descripción preparados en 3.1. Elegir como foto de portada la mejor de la pieza (no la fachada).
4. **Precio**:
   - Fijar tarifa por noche. Airbnb sugiere un precio; para partir, ubicarse levemente bajo el promedio de la zona para conseguir las primeras reseñas rápido.
   - Activar **descuento semanal y mensual** (permite capturar en un mismo anuncio al huésped de días y al de mes). Activar también el descuento de lanzamiento ("primeros 3 huéspedes") si Airbnb lo ofrece.
5. **Configuración de reservas**:
   - Modo **"Solicitud de reserva"** al inicio (los dueños aprueban cada huésped). Cambiar a "Reserva inmediata" cuando haya rodaje (mejora posicionamiento, pero exige calendario impecable).
   - Horarios de check-in/check-out.
   - **Reglas de la casa**: visitas, ruido, fumar, mascotas.
   - **Política de cancelación**: Flexible o Moderada al partir (mejor conversión y posicionamiento).
6. **Requisitos para huéspedes**: exigir identidad verificada.
7. **Mensajes automáticos nativos de Airbnb** (Menú Mensajes → Mensajes programados). Configurar desde el día 1:
   - Bienvenida al reservar (agradecimiento \+ qué esperar).
   - Instrucciones de llegada (24 h antes del check-in): dirección exacta, cómo llegar, a quién contactar.
   - Recordatorio de check-out (la noche anterior).
   - Estos mensajes nativos conviven con el agente de WhatsApp: Airbnb gestiona su propio canal; el agente cubre los canales directos.
8. **Sincronización de calendario (iCal)** — por cada anuncio/pieza:
   - En Airbnb: Calendario → Disponibilidad → *Conectar calendarios* / "Conectar otro sitio web".
   - **Exportar**: copiar la URL iCal que entrega Airbnb → en Google Calendar: *Otros calendarios* → `+` → *Desde URL* → pegar. (Esto trae las reservas de Airbnb al Calendar de la pieza. Google refresca URLs externas con horas de desfase.)
   - **Importar**: en Google Calendar, ir a Configuración del calendario de la pieza → *Integrar calendario* → copiar la **dirección secreta en formato iCal** → pegarla en Airbnb como calendario a importar. (Esto bloquea en Airbnb las reservas directas.)
   - Verificar con un evento de prueba en ambas direcciones.
9. **Número Sernatur**: cuando llegue, agregarlo en el campo "Número de registro de Sernatur" del anuncio.
10. **Ritmo operacional para el algoritmo**: responder solicitudes en \< 1 hora las primeras semanas (el tiempo de respuesta afecta el posicionamiento), pedir reseña a cada huésped al finalizar, y mantener el calendario actualizado. La ocupación promedio de un Airbnb en Chile ronda el 42%; la comunicación rápida y las reseñas son el principal diferenciador para superarla.

### 3.3 Booking.com — paso a paso

1. Registrarse en **join.booking.com** con el correo del negocio.
2. Tipo de propiedad: elegir la categoría de **casa de huéspedes / guest house** (o equivalente) con **varias unidades (habitaciones)** bajo una misma propiedad — es el modelo que mejor calza con varias piezas en una casa. Alternativa: "habitación privada".
3. Completar por unidad: nombre, capacidad, camas, baño privado/compartido, fotos, comodidades.
4. **Datos administrativos**: Booking pide datos bancarios (para transferir los pagos) y datos tributarios. Aquí se usa el RUT con inicio de actividades de la Fase 0.
5. **Pagos**: activar que Booking procese los pagos online ("Pagos gestionados por Booking") para no cobrar presencialmente a desconocidos.
6. **Políticas**: cancelación (partir con flexible), check-in/out, reglas.
7. **Sincronización iCal**: Calendario → *Sincronización de calendarios* → exportar URL iCal de Booking hacia Google Calendar e importar la dirección secreta iCal del Calendar de cada pieza. Igual que con Airbnb, verificar con evento de prueba.
8. **Comisión**: \~15% (vs \~3% de comisión de anfitrión en Airbnb). Recomendación: lanzar primero Airbnb, sumar Booking \~1 mes después con el sistema de calendarios ya probado.

### 3.4 Plataformas para arriendo mensual

Estas no tienen iCal; su flujo desemboca en WhatsApp, donde opera el agente.

1. **Yapo.cl**: crear cuenta → publicar en categoría *Arriendo de piezas* → usar los textos y fotos del Sheets → en el aviso, dirigir el contacto al WhatsApp del negocio.
2. **CompartoDepto.cl**: especializado en piezas y roommates. Crear perfil del anfitrión \+ aviso por pieza. Responder rápido: su ranking premia actividad.
3. **Facebook Marketplace** (mantener, ya que funciona hoy): republicar con las fotos nuevas; renovar la publicación cada 1-2 semanas (los avisos recientes rankean mejor); dirigir a WhatsApp.
4. **Grupos de Facebook** de arriendo de la comuna: publicar 1 vez/semana.

**Regla transversal:** todos los avisos de canales sin calendario deben decir "consultas y disponibilidad al WhatsApp \+56 9 XXXX XXXX", que es el número conectado al agente.

---

## 4. Operación diaria y responsabilidades

| Tarea | Quién | Frecuencia |
| :---- | :---- | :---- |
| Confirmar/rechazar prereservas | Dueños | al recibir notificación |
| Registrar reservas directas en Calendar | Dueños (o agente vía prereserva) | inmediato |
| Revisar `Escalamientos` | Dueños | diario |
| Alimentar `FAQ` con nuevas respuestas | Hijo/a (admin) | semanal |
| Revisar conversaciones del agente | Hijo/a (admin) | semanal |
| Renovar avisos Marketplace/Yapo | Dueños | semanal |
| Solicitar reseñas a huéspedes salientes | Dueños / mensaje automático | por estadía |
| Declaraciones tributarias | Contador | mensual |

---

## 5. Roadmap resumido

| Semana | Hito |
| :---- | :---- |
| 1-2 | Formalización en curso (SII listo, Sernatur enviado, consulta municipal). Sheets \+ Calendars creados. Fotos listas. |
| 2-3 | Anuncios Airbnb publicados (1 por pieza), iCal sincronizado. Avisos en Yapo/CompartoDepto/Marketplace renovados apuntando a WhatsApp. |
| 3-4 | WhatsApp Cloud API operativa. Backend en Cloud Run con tools de disponibilidad y FAQ. Agente en modo copiloto. |
| 5-6 | Agente autónomo supervisado con prereservas. |
| 7-8 | Alta en Booking.com con calendarios ya probados. |
| 9+ | Fase 3: publicación automática en Instagram/Facebook. Métricas de ocupación. |

**Criterio de éxito inicial (3 meses):** ocupación sobre el promedio nacional (\~42% en modalidad diaria), primeras 5+ reseñas en Airbnb, y \>80% de las consultas de WhatsApp resueltas por el agente sin escalar.

---

## 6. Riesgos de negocio y mitigaciones

| Riesgo | Mitigación |
| :---- | :---- |
| Fiscalización tributaria | Formalización Fase 0 \+ contador \+ boletas al día |
| Cambios de precios/políticas de Meta o plataformas (Airbnb, Booking) | Revisar términos vigentes al implementar cada integración |
| Dependencia de una sola persona técnica | Los dueños dominan Sheets y Calendar, que son la fuente de verdad; ver también los riesgos técnicos en [`desarrollo_tecnico.md`](desarrollo_tecnico.md) |
