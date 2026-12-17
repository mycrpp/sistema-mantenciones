# Sistema de mantenciones (Odoo 19)

Los clientes piden la **mantención de su vehículo desde el mismo portal de Odoo** (sin links externos). Al enviarla se crea el ingreso a taller y **se avisa al taller y al encargado del vehículo**.

**Demo navegable:** https://mycrpp.github.io/sistema-mantenciones/ (datos de ejemplo; el botón "Enviar solicitud" muestra lo que recibe cada persona).

| Formulario en el portal | Después de enviar |
|---|---|
| ![](docs/capturas/10-mantencion.png) | ![](docs/capturas/11-mantencion-enviada.png) |

## Cómo funciona

1. En **En taller** (`/my/taller`) el cliente pulsa **Solicitar mantención** (`/my/taller/mantencion`).
2. Elige la **patente** (solo ve los vehículos de su empresa), el **taller**, la fecha preferida, el kilometraje, describe la mantención y puede subir fotos.
3. Se crea un **Ingreso a taller** en estado *Agendado*, tipo *Mantención*, marcado como pedido desde el portal.
4. **Avisos:** el taller (contacto marcado como taller) y el encargado del vehículo (*Responsable de flota* del vehículo) reciben un correo y quedan siguiendo el ingreso. Al encargado se le crea la tarea *Confirmar mantención con el taller*. El aviso es una nota interna: el cliente no la recibe.
5. El cliente ve la solicitud y cada avance del taller en **En taller**, como cualquier ingreso.

**Link directo por vehículo** (para un QR pegado en el auto): `/my/taller/mantencion?patente=RTKP45`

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
