# -*- coding: utf-8 -*-
"""Un solo nombre para el documento de OCA: «Requerimiento de compra»
(paquete 14, CR-117). Los textos de ``purchase_request`` se corrigen con un
catálogo propio, sin tocar el módulo de OCA, cada vez que se cargan sus
traducciones o las de este módulo."""
from odoo import models
from odoo.tools.translate import TranslationImporter

TERMS_FILE = 'al_construction_material_request/translations/purchase_request_es.po'


class IrModuleModule(models.Model):
    _inherit = 'ir.module.module'

    def _load_module_terms(self, modules, langs, overwrite=False):
        res = super()._load_module_terms(modules, langs, overwrite=overwrite)
        if {'purchase_request', 'al_construction_material_request'} & set(modules):
            importer = TranslationImporter(self.env.cr, verbose=False)
            for lang in langs:
                if lang.split('_')[0] == 'es':
                    importer.load_file(TERMS_FILE, lang)
            importer.save(overwrite=True, force_overwrite=True)
        return res
