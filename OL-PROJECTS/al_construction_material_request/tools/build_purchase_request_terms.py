# -*- coding: utf-8 -*-
"""Genera ``translations/purchase_request_es.po`` desde las traducciones de OCA
(paquete 14, CR-117): los textos de vistas, campos, menús y acciones de
``purchase_request`` con un solo nombre, «Requerimiento de compra», y los
estados y botones como se usan en la empresa.

    python tools/build_purchase_request_terms.py <carpeta purchase_request>
"""
import os
import re
import sys

import polib

FIXES = {
    'Approver': 'Aprobador', 'To approve': 'Por aprobar', 'To Approve': 'Por aprobar',
    'To be approved': 'Por aprobar', 'In progress': 'En progreso', 'In Progress': 'En progreso',
    'Done': 'Hecho', 'Cancel': 'Cancelar', 'Reset': 'Volver a borrador', 'Reject': 'Rechazar',
    'Create RFQ': 'Crear solicitud de presupuesto',
    'Existing RFQ to update:': 'Solicitud de cotización existente',
    'New PO details:': 'Datos de la solicitud nueva',
    'Match existing PO lines by Scheduled Date': 'Juntar líneas solo si coincide la fecha prevista',
    'When checked, PO lines on the selected purchase order are only reused if the scheduled date '
    'matches as well.': 'Marcada, una línea de la orden elegida solo se reutiliza si también '
                        'coincide su fecha prevista.',
    'Quantity to purchase': 'Por ordenar',
    'Copy descriptions to new PO': 'Copiar la descripción a la orden',
    'Purchase Order': 'Orden de compra', 'Purchase Orders': 'Órdenes de compra',
    'Purchase Order Lines': 'Líneas de orden de compra',
    'Purchase Order Line': 'Línea de orden de compra',
    'Purchase Request': 'Requerimiento de compra',
    'Purchase Requests': 'Requerimientos de compra',
    'Purchase Request Line': 'Línea de requerimiento de compra',
    'Purchase Request Lines': 'Líneas de requerimiento de compra',
    'Purchase Request User': 'Usuario de requerimientos de compra',
    'Purchase Request Manager': 'Responsable de requerimientos de compra',
    'Purchase Request Line Make Purchase Order': 'Crear solicitud de presupuesto',
    'Purchase Request Line Make Purchase Order Item': 'Línea de la solicitud de presupuesto',
    'Purchase Request approved': 'Requerimiento de compra aprobado',
    'Purchase Request done': 'Requerimiento de compra hecho',
    'Purchase Request is done': 'El requerimiento de compra está hecho',
    'Purchase Request rejected': 'Requerimiento de compra rechazado',
    'Purchase Request to be approved': 'Requerimiento de compra por aprobar',
    'Purchase Order confirmation': 'Orden de compra confirmada',
    'Purchase Order is confirmed': 'La orden de compra está confirmada',
    'PR Description': 'Descripción del requerimiento de compra',
    'RFQ/PO Qty': 'En órdenes', 'Purchase Status': 'Estado de la compra',
    'Request': 'Requerimiento', 'Request Reference': 'Referencia',
    'Request Date': 'Fecha requerida', 'Request Lines': 'Líneas del requerimiento',
    'Request state': 'Estado del requerimiento', 'Request status': 'Estado del requerimiento',
    'Request is approved': 'El requerimiento está aprobado',
    'Request is done': 'El requerimiento está hecho',
    'Request is in progress': 'El requerimiento está en progreso',
    'Request is rejected': 'El requerimiento está rechazado',
    'Request is to be approved': 'El requerimiento está por aprobar',
    'My requests': 'Mis requerimientos', 'Unassigned': 'Sin aprobador',
    'Unassigned Request': 'Requerimiento sin aprobador',
    'Assigned to': 'Aprobador', 'Assigned to me': 'Me toca aprobar',
    'Requested by': 'Solicitado por', 'Requested By': 'Solicitado por',
    'Requested for Quotation': 'En solicitud de presupuesto',
    'Source Document': 'Documento de origen', 'Source': 'Origen',
    'Estimated Cost': 'Costo estimado', 'Total Estimated Cost': 'Costo estimado total',
    'Products to Purchase': 'Productos por comprar',
    'Picking Type': 'Tipo de operación', 'Picking': 'Transferencia', 'Pickings': 'Transferencias',
    'Preferred supplier': 'Proveedor preferido', 'Supplier': 'Proveedor', 'Vendor': 'Proveedor',
    'Lines': 'Líneas', 'Creation date': 'Fecha de creación', 'UoM': 'Und',
    'Currency': 'Moneda', 'Cancelled': 'Cancelada', 'All Bought': 'Todo comprado',
    'Purchasing not started': 'Compra sin empezar',
    'Click to start a new purchase request process.': 'Cree un requerimiento de compra.',
    'Search Purchase Request': 'Buscar requerimiento de compra',
    '<strong>Request Reference:</strong>\n                                <br/>':
        '<strong>Referencia:</strong>\n                                <br/>',
    '<strong>Requested Date</strong>': '<strong>Fecha requerida</strong>',
    '<strong>Specifications</strong>': '<strong>Especificaciones</strong>',
    '<strong>Estimated Cost</strong>': '<strong>Costo estimado</strong>',
    '<strong>Source:</strong>\n                                <br/>':
        '<strong>Origen:</strong>\n                                <br/>',
    '<strong>Picking Type:</strong>\n                                <br/>':
        '<strong>Tipo de operación:</strong>\n                                <br/>',
    '<strong>Assigned to:</strong>\n                                <br/>':
        '<strong>Aprobador:</strong>\n                                <br/>',
}
#: Lo que no se corrige a mano cambia el nombre del documento con su género.
RULES = [
    (r'\b[Ll]as (solicitudes|peticiones) de compra', 'los requerimientos de compra'),
    (r'\b[Ll]a (solicitud|petición) de compra', 'el requerimiento de compra'),
    (r'\b[Dd]e el requerimiento', 'del requerimiento'),
    (r'\bUna (solicitud|petición) de compra', 'Un requerimiento de compra'),
    (r'\buna (solicitud|petición) de compra', 'un requerimiento de compra'),
    (r'\b(Solicitudes|Peticiones) de [Cc]ompra', 'Requerimientos de compra'),
    (r'\b(solicitudes|peticiones) de [Cc]ompra', 'requerimientos de compra'),
    (r'\b(Solicitud|Petición) de [Cc]ompra', 'Requerimiento de compra'),
    (r'\b(solicitud|petición) de [Cc]ompra', 'requerimiento de compra'),
    (r'[Cc]oste\b', 'Costo'),
]


def main(source):
    old = {entry.msgid: entry.msgstr for entry in polib.pofile(os.path.join(source, 'i18n/es.po'))}
    result = polib.POFile()
    result.metadata = {'Content-Type': 'text/plain; charset=UTF-8', 'Language': 'es',
                       'Content-Transfer-Encoding': '8bit'}
    for entry in polib.pofile(os.path.join(source, 'i18n/purchase_request.pot')):
        occurrences = [o for o in entry.occurrences if not o[0].startswith('code')]
        if not occurrences:
            continue
        text = FIXES.get(entry.msgid) or old.get(entry.msgid) or ''
        if entry.msgid not in FIXES:
            for pattern, value in RULES:
                text = re.sub(pattern, value, text)
            text = text[:1].upper() + text[1:]
        if text:
            result.append(polib.POEntry(
                msgid=entry.msgid, msgstr=text, occurrences=occurrences,
                comment='module: purchase_request'))
    path = os.path.join(os.path.dirname(__file__), '..', 'translations',
                        'purchase_request_es.po')
    result.save(path)


if __name__ == '__main__':
    main(sys.argv[1])
