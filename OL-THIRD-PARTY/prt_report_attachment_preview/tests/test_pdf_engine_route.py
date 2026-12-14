import re

from odoo.tests import HttpCase, tagged
from odoo.tools import file_open

JS_HANDLER = 'prt_report_attachment_preview/static/src/js/report.esm.js'


@tagged('post_install', '-at_install')
class TestPdfEngineRoute(HttpCase):
    def test_client_engine_route_exists(self):
        """La ruta que consulta el JS antes de abrir un PDF existe y responde
        uno de los estados que el JS entiende."""
        with file_open(JS_HANDLER) as js:
            route = re.search(r'rpc\("(/report/[^"]+)"', js.read()).group(1)
        self.authenticate('admin', 'admin')
        self.assertIn(self.make_jsonrpc_request(route, {}),
                      ('ok', 'upgrade', 'workers', 'broken', 'install'))
