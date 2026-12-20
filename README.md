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
