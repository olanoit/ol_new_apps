# -*- coding: utf-8 -*-
from odoo import fields, models
from odoo.fields import Domain


class ResUsers(models.Model):
    _inherit = 'res.users'

    # CREVAL, CR-21: el Cronograma abre desde el menú con el último plan que
    # usó cada usuario.
    construction_schedule_plan_id = fields.Many2one(
        'construction.resource.plan', string='Último plan del Cronograma', ondelete='set null',
        copy=False)

    # ------------------------------------------------------------------
    # «Ve solo sus obras» (paquete 14 de CREVAL, CR-125)
    # ------------------------------------------------------------------
    def _construction_own_site_criteria(self):
        """Qué hace suya una obra: es su residente, su
        coordinador o su gerente de operaciones, la sigue o está en
        su equipo. Hojas de dominio sobre ``project.project``, unidas con «o»;
        el módulo que agrega un equipo a la obra suma las suyas."""
        self.ensure_one()
        return [('user_id', '=', self.id),
                ('construction_resident_id', '=', self.id),
                ('construction_operations_manager_id', '=', self.id),
                ('message_partner_ids', 'in', [self.partner_id.id])]

    def construction_sites_domain(self, project='project_id', reviews='', others=(), owner=''):
        """Dominio de las reglas de acceso «Ve solo sus obras». Sin el grupo,
        todo. Con él: los registros sin obra, los de proyectos que no son
        obras, los de sus obras y los que debe revisar ahora. Con ``reviews``
        (camino a las revisiones del documento), solo el documento que revisa;
        sin él, lo de la obra en la que tiene algo por revisar: el documento
        se abre con sus tareas, su plan y su orden. ``project``: camino a la obra, o vacío si
        el registro es la obra; ``others``: otros caminos a una obra del mismo
        registro (basta que una sea suya); ``owner``: camino a quien lo
        registró, que siempre ve lo suyo."""
        self.ensure_one()
        if not self.has_group('al_construction_planner.group_planner_own_sites'):
            return [(1, '=', 1)]
        criteria = self._construction_own_site_criteria()
        mine, outside = [], []
        for path in [project, *others]:
            prefix = path + '.' if path else ''
            mine += [Domain(prefix + field, operator, value)
                     for field, operator, value in criteria]
            outside.append(Domain(prefix + 'is_construction_site', '=', False)
                           | (Domain(path, '=', False) if path
                              else Domain('is_template', '=', True)))
        if owner:
            mine.append(Domain(owner, '=', self.id))
        for path in [reviews] if reviews else [
                (path + '.' if path else '') + 'construction_review_ids'
                for path in [project, *others]]:
            mine.append(Domain(path, 'any', [
                ('construction_todo', '=', True), ('reviewer_ids', 'in', [self.id])]))
        return list(Domain.OR([Domain.AND(outside), *mine]))

    def _construction_sees_site(self, record):
        """``record`` es de una obra suya (sin contar lo que le toca revisar)."""
        self.ensure_one()
        field = record._fields.get('project_id')
        if not field or field.comodel_name != 'project.project' or not record.project_id:
            return True
        # sudo: se pregunta por la obra, que quizá no puede leer.
        return bool(record.project_id.sudo().filtered_domain(
            self.sudo(False).construction_sites_domain('')))
