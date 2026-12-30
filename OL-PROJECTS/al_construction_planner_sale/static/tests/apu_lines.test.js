/** Paquete 32 de CREVAL, CR-236: la receta de la ficha del APU, por grupos. */
import { expect, test } from "@odoo/hoot";
import { queryAllAttributes, queryAllTexts } from "@odoo/hoot-dom";
import { defineMailModels } from "@mail/../tests/mail_test_helpers";
import { contains, defineModels, fields, models, mountView } from "@web/../tests/web_test_helpers";

class Apu extends models.Model {
    _name = "zz.apu";
    line_ids = fields.One2many({ relation: "zz.apu.line", relation_field: "apu_id" });
    _records = [{ id: 1, line_ids: [1, 2, 3] }];
}
class ApuLine extends models.Model {
    _name = "zz.apu.line";
    apu_id = fields.Many2one({ relation: "zz.apu" });
    name = fields.Char();
    apu_group = fields.Selection({
        selection: [["mo", "Mano de obra"], ["mat", "Materiales"], ["eq", "Equipos"], ["sub", "Subcontratas"]],
        default: "mat",
    });
    amount_unit = fields.Float();
    _records = [
        { id: 1, name: "Cemento", apu_group: "mat", amount_unit: 10.25 },
        { id: 2, name: "Operario", apu_group: "mo", amount_unit: 16 },
        { id: 3, name: "Arena", apu_group: "mat", amount_unit: 0.5 },
    ];
}
defineMailModels();
defineModels([Apu, ApuLine]);

test("the recipe goes by groups and is edited line by line", async () => {
    await mountView({
        type: "form", resModel: "zz.apu", resId: 1,
        arch: `<form><field name="line_ids" widget="construction_apu_lines"><list editable="bottom">
            <field name="apu_group" column_invisible="1"/><field name="name"/><field name="amount_unit"/>
        </list></field></form>`,
    });
    expect(queryAllAttributes(".o_construction_apu_group", "data-group")).toEqual(["mo", "mat", "eq", "sub"]);
    expect(queryAllTexts(".o_construction_apu_group td.text-end")).toEqual(["16.00", "10.75", "0.00", "0.00"]);
    expect(queryAllTexts(".o_data_row td[name=name]")).toEqual(["Operario", "Cemento", "Arena"]);
    await contains(".o_data_row:eq(2) td[name=amount_unit]").click();
    await contains(".o_data_row:eq(2) td[name=amount_unit] input").edit("2.5");
    expect(queryAllTexts(".o_construction_apu_group td.text-end")).toEqual(["16.00", "12.75", "0.00", "0.00"]);
    // Enter en la última agrega una línea, que entra en el grupo de su tipo.
    expect(".o_data_row").toHaveCount(4);
    expect(".o_construction_apu_group[data-group=mat] ~ .o_selected_row").toHaveCount(1);
});
