# -*- coding: utf-8 -*-
from odoo.tools import SQL


def create_missing_links(env):
    """Una dependencia fin a comienzo sin desfase por cada par que ya estaba en
    «Bloqueada por» (al instalar y al actualizar una base anterior)."""
    env.flush_all()
    env.cr.execute(SQL("""
        INSERT INTO al_gantt_link (predecessor_id, successor_id, link_type, lag,
                                   create_uid, write_uid, create_date, write_date)
        SELECT rel.depends_on_id, rel.task_id, 'FS', 0, %(uid)s, %(uid)s,
               now() AT TIME ZONE 'UTC', now() AT TIME ZONE 'UTC'
          FROM task_dependencies_rel rel
         WHERE rel.depends_on_id != rel.task_id
           AND NOT EXISTS (SELECT 1 FROM al_gantt_link link
                            WHERE link.predecessor_id = rel.depends_on_id
                              AND link.successor_id = rel.task_id)
    """, uid=env.uid))
    env.invalidate_all()
