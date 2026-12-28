# -*- coding: utf-8 -*-
"""Sesiones de la hoja que se arma o se rehace (paquete 22 de CREVAL, CR-167).

Al rehacer una hoja se borran sus revisiones. La sesión que la tenía abierta
guarda al cerrarse la copia que tiene en memoria y, sin revisiones con qué
compararla, el servidor la aceptaba como la primera: la hoja volvía a ser la de
antes. Aquí cada contenido nuevo nace con su propio número de revisión y lo que
llega de una sesión anterior se rechaza."""
import base64
import json
import uuid

from odoo import models
from odoo.exceptions import UserError

WRITES = ('REMOTE_REVISION', 'REVISION_UNDONE', 'REVISION_REDONE', 'SNAPSHOT')


class DocumentsDocument(models.Model):
    _inherit = 'documents.document'

    def _construction_restart_sheet(self, data, **values):
        """Pone ``data`` como contenido de la hoja y deja atrás sus sesiones:
        las que siguen abiertas vuelven a cargar la hoja y nada de lo que
        guarden sobre la anterior entra."""
        self.ensure_one()
        revision = str(uuid.uuid4())
        self.write(dict(values, datas=base64.b64encode(
            json.dumps(dict(data, revisionId=revision)).encode())))
        self._delete_collaborative_data()
        # Parte de una revisión que nadie conoce: así lo hace Odoo al restaurar
        # una versión para que las demás personas recarguen.
        self._broadcast_spreadsheet_message({
            'type': 'SNAPSHOT_CREATED', 'serverRevisionId': str(uuid.uuid4()),
            'nextRevisionId': revision, 'construction_restart': True})

    def dispatch_spreadsheet_message(self, message, access_token=None):
        if message.get('type') in WRITES:
            self._check_collaborative_spreadsheet_access('write', access_token)
            # sudo: solo se mira si la hoja es de obra y sobre qué revisión escribe.
            document_sudo = self.sudo()
            if (document_sudo.construction_sheet_kind or document_sudo.construction_project_id) \
                    and document_sudo._construction_left_behind(message.get('serverRevisionId')):
                return False
        return super().dispatch_spreadsheet_message(message, access_token=access_token)

    def construction_sheet_revisions(self, revision, access_token=None):
        """Lo guardado después de ``revision``, para la sesión que se quedó
        esperando: un aviso que no llegó o un envío sin respuesta (paquete 30,
        correcciones, punto 9).

        :return: los mensajes en orden, o ``False`` si la hoja se rehízo.
        """
        self.ensure_one()
        self._check_collaborative_spreadsheet_access('read', access_token)
        # sudo: las revisiones no tienen acceso directo; el de la hoja ya se comprobó.
        document_sudo = self.sudo()
        if document_sudo._construction_left_behind(revision):
            return False
        known_sudo = document_sudo._get_revision_by_uuid(revision)
        domain = [('res_model', '=', self._name), ('res_id', '=', self.id)]
        if known_sudo:
            revisions_sudo = document_sudo.env['spreadsheet.revision'].with_context(
                active_test=False).search(domain + [('id', '>', known_sudo.id)], order='id')
        else:
            revisions_sudo = document_sudo.env['spreadsheet.revision'].search(domain, order='id')
        messages, previous = [], revision
        for revision_sudo in revisions_sudo:
            messages.append(dict(
                json.loads(revision_sudo.commands), serverRevisionId=previous,
                nextRevisionId=revision_sudo.revision_uuid))
            previous = revision_sudo.revision_uuid
        return messages

    def _construction_left_behind(self, revision):
        """¿``revision`` es de un contenido que la hoja ya no tiene?"""
        self.ensure_one()
        if self._get_revision_by_uuid(revision):
            return False
        data = json.loads(self._get_spreadsheet_serialized_snapshot() or '{}')
        return revision != data.get('revisionId', 'START_REVISION')

    def construction_plan_rebuild(self, sheets, data=None):
        """«Volver a armar la hoja»: completa una hoja de planificación a la que
        le faltan pestañas. Guarda antes una versión.

        :param sheets: ``{pestaña: filas}``, los valores calculados.
        :param data: el contenido de la hoja (``model.exportData()``).
        :return: la acción que abre la hoja completa.
        """
        self.ensure_one()
        if self.construction_budget_role != 'plan' or not self.construction_project_id:
            raise UserError(self.env._('Esta hoja no es la de planificación de una obra.'))
        action = self._construction_remake_budget(
            sheets, data, self.env._('Antes de volver a armar la hoja'), self.env._(
                'Hoja «%s» vuelta a armar (versión anterior guardada).', self.name))
        action['params'] = dict(action.get('params') or {}, construction_sheet='CRONOGRAMA')
        return action
