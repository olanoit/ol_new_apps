/**
 * «Descargar para Project» (paquete 30, correcciones, punto 8): el archivo baja, la
 * ventana se cierra y un aviso dice su nombre. Si la descarga falla, la ventana queda
 * abierta con el motivo.
 */
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { configureBlobDownloadXHR } from "@web/core/network/download";
import { registry } from "@web/core/registry";

function fetchFile(url) {
    return new Promise((resolve, reject) => {
        const xhr = new browser.XMLHttpRequest();
        xhr.open("GET", url);
        configureBlobDownloadXHR(xhr, { onSuccess: resolve, onFailure: reject, url });
        xhr.send();
    });
}

export async function downloadProject(env, { params }) {
    try {
        await fetchFile(params.url);
    } catch (error) {
        env.services.notification.add(
            error.data?.message || _t("Revise su conexión e inténtelo de nuevo."),
            { title: _t("No se descargó el cronograma"), type: "danger" }
        );
        return;
    }
    env.services.notification.add(params.name, { title: _t("Cronograma descargado"), type: "success" });
    return { type: "ir.actions.act_window_close" };
}

registry.category("actions").add("al_gantt_project_download", downloadProject);
