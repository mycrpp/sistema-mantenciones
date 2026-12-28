# Sistema de mantenciones (Odoo 19)

Los clientes piden la **mantención de su vehículo desde el mismo portal de Odoo** (sin links externos). Al enviarla se crea el ingreso a taller y **se avisa al taller y al encargado del vehículo**.

**Demo navegable:** https://mycrpp.github.io/sistema-mantenciones/ (datos de ejemplo). Entra a la pestaña **🛠️ Mantenciones**; el botón "Enviar solicitud" muestra lo que recibe cada persona.

**Mantenciones** es una sección propia del portal, junto a **En taller** (que sigue igual: dónde está el auto y cómo va la reparación). Ambas se pueden filtrar.

| Mantenciones (con filtros) | Formulario | Después de enviar |
|---|---|---|
| ![](docs/capturas/12-mantenciones.png) | ![](docs/capturas/10-mantencion.png) | ![](docs/capturas/11-mantencion-enviada.png) |

## Cómo funciona

1. En la pestaña **Mantenciones** (`/my/mantenciones`) el cliente pulsa **Solicitar mantención** (`/my/mantenciones/nueva`).
2. Elige la **patente** (solo ve los vehículos de su empresa), el **taller**, la fecha preferida, el kilometraje, describe la mantención y puede subir fotos.
3. Se crea un **Ingreso a taller** en estado *Agendado*, tipo *Mantención*, marcado como pedido desde el portal.
4. **Avisos:** el taller (contacto marcado como taller) y el encargado del vehículo (*Responsable de flota* del vehículo) reciben un correo y quedan siguiendo el ingreso. Al encargado se le crea la tarea *Confirmar mantención con el taller*. El aviso es una nota interna: el cliente no la recibe.
5. El cliente ve sus solicitudes en **Mantenciones** y el detalle de cada una (estado, taller, novedades y mensajes) igual que en En taller.

## Patentes

Todas las patentes se muestran con guion antes de los números (`HJWR-12`), en el portal, en los avisos y en las vistas del módulo. En la base de datos se guardan tal como están, así que nada que dependa de la patente (GPS, integraciones) cambia. Las búsquedas aceptan con o sin guion (`HJWR-12`, `hjwr12`, `HJWR`).

## Navegación entre secciones

- **Flota → ficha del auto:** al hacer clic en un auto se abre su ficha (`/my/flota/<id>`, o `/my/flota?patente=HJWR-12`): datos del contrato (número, inicio, término, km contratados, km actuales y disponibles), próxima mantención (fecha y km) y **documentos descargables** de esa patente: contrato firmado, permiso de circulación, padrón, revisión técnica y SOAP, con su fecha de vencimiento. Desde la ficha se puede ir al taller (si el auto está ahí) o pedir una mantención.
- **Directo a En taller:** `/my/taller?auto=HJWR-12` abre el ingreso en curso de ese auto.
- **En taller:** la lista "Tus autos en taller" se puede buscar y filtrar; al elegir un auto cambia todo el detalle (estado, pasos, barra de avance, taller y novedades), con animación.

## Contrato y documentos (backend)

En la ficha del vehículo (Flota → Vehículos) hay una pestaña **Contrato y documentos (portal)**: km contratados, próxima mantención (fecha y km) y la lista de documentos (tipo, archivo, vencimiento y el interruptor "Visible para el cliente"). El contrato vigente sale de los contratos estándar de Flota. Los documentos solo se descargan si el auto es de la empresa del cliente.

![](docs/capturas/13-vehiculo.png)

## Flujo de la solicitud: Solicitado → Confirmado

1. El cliente llena el formulario: vehículo, taller, **región** (y ciudad si es la Región Metropolitana), **fecha en calendario desde 2 semanas** (para coordinar), kilometraje, motivo y fotos.
2. **Traslado:** si el cliente es **Estándar, Premium o VIP** y está en **Santiago**, el formulario pide **dirección de retiro** y **dirección de devolución** (con la opción "misma dirección"). Si es **Operativo** o está en otra región o ciudad, no se piden direcciones: el cliente lleva el vehículo al taller.
3. Se crea el ingreso en estado **Solicitado** y se avisa al cliente ("Solicitado"), al taller y al encargado.
4. Si hay traslado, se crea una **tarea en el proyecto de traslados** (Ajustes → Taller; si no se elige, se usa o se crea el proyecto "Traslados") con patente, direcciones, taller y fecha.
5. El encargado **confirma**: con el botón "Confirmar mantención" del ingreso o, con Helpdesk, desde el ticket. El estado pasa a **Confirmado** y el cliente recibe el aviso.

**Tipo de cliente:** campo "Tipo de cliente" en la ficha de la empresa (Operativo, Estándar, Premium, VIP).

### Confirmación desde Helpdesk (Enterprise)

Módulo `wift_helpdesk_taller` (se instala solo si está Helpdesk). En Ajustes → Taller se eligen el **equipo**, el **tipo de ticket** y la **etapa que confirma la mantención**. Cada solicitud del portal crea un ticket en ese equipo con todos los datos. Se confirma con el botón **Confirmar mantención** del ticket o moviendo el ticket a esa etapa; en ambos casos el cliente recibe "Confirmado". Si se confirma desde el ingreso, el ticket también se mueve a esa etapa.

> Helpdesk es de Odoo Enterprise: el módulo se probó con una versión simulada de Helpdesk. Pruébalo en una rama de staging de Odoo.sh antes de producción.

## Avisos al cliente: correo y WhatsApp

**De dónde sale la información:** de la pestaña **Actualizaciones** de cada ingreso a taller (Flota → Taller → Ingresos a taller). Cada novedad es una fila (fecha, título, detalle, fotos, "Visible para el cliente"). Los cambios de etapa crean su fila solos. Lo mismo que se ve en el portal es lo que se avisa: una sola fuente.

**Qué dispara el aviso:** cada fila visible para el cliente, incluidos los cambios de etapa. Las notas internas (no visibles) no avisan. La columna **Avisado por** muestra si salió por correo, WhatsApp o ambos.

**A quién y por dónde:** en la ficha de la empresa cliente (pestaña Ventas y compras):
- **Avisos del taller por:** Correo, WhatsApp, Correo y WhatsApp, o No avisar.
- **Contactos que reciben los avisos:** si se deja vacío, se avisa a la empresa y al conductor del vehículo.

**Correo:** sale con un diseño propio (patente, estado, barra de avance, taller y botón "Ver el seguimiento"). El cliente puede responder y la respuesta queda en el ingreso.

**WhatsApp (Odoo Enterprise / Odoo.sh):** módulo `wift_taller_whatsapp`, que se instala solo cuando están el módulo WhatsApp de Odoo y este módulo.
1. Instalar la app **WhatsApp** de Odoo y conectar la cuenta de WhatsApp Business de Meta (WhatsApp → Configuración → Cuentas).
2. Crear una plantilla en WhatsApp → Plantillas, sobre el modelo **Actualización de ingreso a taller**, con campo de teléfono **Teléfono WhatsApp** y variables como **Patente**, **Título**, **Detalle**, **Taller** y **Link de seguimiento**. Enviarla a Meta y esperar la aprobación.
3. En Ajustes → Taller, elegir esa plantilla en **Plantilla de novedades del taller**.
4. En la ficha del cliente, elegir WhatsApp o Correo y WhatsApp. Los contactos necesitan teléfono.

Si WhatsApp falla (sin plantilla, número inválido), el correo igual sale y el error queda en el registro del servidor.

> El conector de WhatsApp no se pudo probar aquí porque el módulo WhatsApp es de Odoo Enterprise. Pruébalo primero en una rama de staging de Odoo.sh.

## Filtros

- **Mantenciones:** estado (Agendadas, En curso, Terminadas, Canceladas, Todas), taller, búsqueda por patente o modelo y orden.
- **En taller:** los filtros de siempre (En taller, Entregados, Todos) más taller, tipo (Reparación o Mantención) y búsqueda por patente o modelo.

**Link directo por vehículo** (para un QR pegado en el auto): `/my/mantenciones/nueva?patente=RTKP-45`

En el backend: Flota → Taller → Ingresos a taller → filtro **Mantenciones pedidas en el portal**.

## Instalación

1. Copiar la carpeta `wift_taller_seguimiento` a los addons de Odoo 19 (Odoo.sh o servidor propio; Odoo Online no admite módulos propios).
2. Actualizar la lista de aplicaciones e instalar o actualizar **Seguimiento de vehículos en taller**.
3. Configurar:
   - Cada taller: contacto con **Es taller** marcado y con **correo**.
   - Cada vehículo: **Conductor** = empresa cliente (o un contacto de ella) y **Responsable de flota** = encargado que debe recibir el aviso.
   - Correo saliente configurado en Odoo.

## Pruebas

5 pruebas automáticas (incluye la solicitud desde el portal, los avisos y que un cliente no pueda pedir mantención para un vehículo ajeno). Se ejecutan en GitHub Actions en cada cambio:

    odoo-bin -d <db> -i wift_taller_seguimiento --test-tags /wift_taller_seguimiento --stop-after-init

## Aviso de mantención por kilometraje del GPS

Cuando el GPS indica que a una patente le quedan **2.000 km o menos** para su próxima mantención:

1. Se envía un aviso al cliente (correo, WhatsApp o ambos, según su ficha) con el botón **Agendar mantención**, que abre el formulario del portal con la patente ya elegida.
2. Se crea una actividad "Agendar mantención: faltan X km" para el responsable del vehículo.
3. Queda registro en el chatter del vehículo. El aviso se manda una sola vez por cada km de mantención y no se manda si ya hay una mantención solicitada o en curso.

**De dónde sale el km:** de la tarea de cada patente en el proyecto del GPS. Se revisa cada vez que cambia el km en la tarea, y además una vez por hora (acción planificada "Taller: aviso de mantención por km del GPS").

**Configuración** (Ajustes → Taller → Aviso de mantención por km):

- Proyecto GPS por patente.
- Campo de la tarea con el km actual (obligatorio).
- Campo de la tarea con el km de la mantención (opcional; si no, se usa "Próxima mantención (km)" del vehículo).
- Campo de la tarea con la patente (opcional; si no, se busca la patente en el título de la tarea, con o sin guion).
- Km de anticipación (2.000 por defecto).

Para WhatsApp, crea en Odoo una plantilla sobre el modelo **Vehículo**, aprobada por Meta, y elígela en Ajustes → Taller → Plantilla de aviso de mantención por km.

## Avisos de "En mantención" y hora de retiro

- Cuando una **mantención** pasa a "En reparación", el cliente recibe el aviso **"En mantención"** (correo y/o WhatsApp, según su ficha) y lo ve en el portal. Las reparaciones siguen diciendo "En reparación".
- En el ingreso a taller hay un campo **Hora de retiro**. Al guardarlo se avisa al cliente:
  - **Sin traslado** (clientes Operativos, o cualquier cliente fuera de Santiago): "Hora de retiro en el taller", con fecha, hora y dirección del taller.
  - **Con traslado** (Estándar, Premium y VIP en Santiago): "Hora de salida hacia tu dirección", con fecha, hora y dirección de devolución.
- Los tres textos se cambian en **Ajustes → Taller → Textos de los avisos al cliente**. Marcadores disponibles: `{patente}`, `{modelo}`, `{cliente}`, `{taller}`, `{direccion_taller}`, `{direccion_devolucion}`, `{fecha}`, `{hora}`.
