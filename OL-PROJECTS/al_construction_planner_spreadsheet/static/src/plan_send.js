/**
 * Paquete 24 de CREVAL, CR-185: las ventanas «Falta completar el plan» y
 * «Enviar al planificador: plan». Lo que falta lo decide el servidor con la
 * misma regla de las tarjetas y de «Validar».
 */
import { Component, useState, xml } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { Dialog } from "@web/core/dialog/dialog";
import { goToCell } from "@al_construction_planner_spreadsheet/confirm_dates";
import { planWindow } from "@al_construction_planner_spreadsheet/send_to_planner";

export class PlanSendDialog extends Component {
    static components = { Dialog };
    static props = { content: Object, send: Function, goTo: Function, close: Function };
    static template = xml`
        <Dialog title="title" size="'lg'" contentClass="'o_cp_send_plan'">
            <div t-if="!stops" class="d-flex flex-wrap gap-4 mb-3 o_cp_send_totals">
                <span><b class="me-4">Partidas</b><t t-esc="countLabel"/></span>
                <span t-if="content.cost"><b class="me-4">Costo planificado</b><t t-esc="content.cost"/></span>
            </div>
            <div t-if="stops" class="o_cp_send_box o_cp_send_stop mb-3">
                <div class="o_cp_send_head"><i class="fa fa-ban me-1"/>Complete estos datos para enviar el plan</div>
                <div t-foreach="content.blocking" t-as="row" t-key="row_index" class="o_cp_send_row o_cp_send_row4">
                    <b t-esc="row.part_name"/><span><t t-esc="row.item"/> <t t-esc="row.name"/></span><span t-esc="row.text"/>
                    <a href="#" class="o_cp_send_go" t-on-click.prevent="() => this.go(row)">Ir a la celda <i class="fa fa-external-link"/></a>
                </div>
            </div>
            <div t-if="content.warnings.length" class="o_cp_send_box o_cp_send_warn mb-3">
                <div class="o_cp_send_head"><i class="fa fa-exclamation-triangle me-1"/>
                    <t t-if="stops">Avisos: no detienen el envío</t><t t-else="">El plan se envía con estos avisos</t>
                </div>
                <t t-foreach="content.warnings" t-as="group" t-key="group_index">
                    <div class="o_cp_send_row o_cp_send_row3">
                        <b t-esc="group.name"/><span t-esc="group.text"/>
                        <a href="#" class="o_cp_send_see" t-on-click.prevent="() => this.toggle(group_index)">
                            <t t-if="state.open === group_index">Ocultar partidas</t><t t-else="">Ver partidas</t>
                        </a>
                    </div>
                    <div t-if="state.open === group_index" class="o_cp_send_detail">
                        <div t-foreach="group.rows" t-as="row" t-key="row_index" class="o_cp_send_row o_cp_send_row3">
                            <span t-esc="row.item"/><span t-esc="row.name"/>
                            <a href="#" class="o_cp_send_go" t-on-click.prevent="() => this.go(row)">Ir a la celda <i class="fa fa-external-link"/></a>
                        </div>
                    </div>
                </t>
            </div>
            <div t-if="!stops and content.outside.length" class="o_cp_send_box o_cp_outside">
                <div class="o_cp_outside_title fw-bold mb-1">Fuera de la venta</div>
                <div t-foreach="content.outside" t-as="line" t-key="line_index" t-esc="line"/>
            </div>
            <t t-set-slot="footer">
                <button type="button" class="btn btn-primary o_cp_send_confirm" t-att-disabled="stops or state.busy" t-on-click="confirm" t-esc="sendLabel"/>
                <button type="button" class="btn btn-secondary" t-on-click="props.close">Volver a la hoja</button>
            </t>
        </Dialog>`;

    setup() {
        this.state = useState({ open: false, busy: false });
    }

    get content() {
        return this.props.content;
    }

    get stops() {
        return this.content.blocking.length > 0;
    }

    get title() {
        return this.stops ? _t("Falta completar el plan") : _t("Enviar al planificador: plan");
    }

    get sendLabel() {
        return !this.stops && this.content.warnings.length ? _t("Enviar plan con avisos") : _t("Enviar plan");
    }

    get countLabel() {
        const { partidas, outside_count: outside } = this.content;
        return outside
            ? _t("%(all)s · %(sold)s de la venta y %(outside)s fuera de la venta", {
                  all: partidas, sold: partidas - outside, outside,
              })
            : String(partidas);
    }

    toggle(index) {
        this.state.open = this.state.open === index ? false : index;
    }

    go(row) {
        this.props.close();
        this.props.goTo(row);
    }

    async confirm() {
        this.state.busy = true;
        this.props.close();
        await this.props.send();
    }
}

planWindow.open = (env, content, send) =>
    env.constructionDialog(PlanSendDialog, {
        content, send, goTo: (row) => goToCell(env.model, row.cell),
    });
