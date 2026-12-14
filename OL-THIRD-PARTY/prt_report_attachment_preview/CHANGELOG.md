Historial de cambios — Open PDF Reports and PDF Attachments in Browser
======================================================================

Módulo de Ivan Sokolov y Cetmix. Aquí se registran su incorporación a este
repositorio y los cambios locales hechos sobre la versión original.

## 20.0.1.0.2 — 14/12/2026

- Cambio local: el estado del motor de PDF se pide a la ruta del núcleo de Odoo 20 (`/report/get_pdf_engine_state`). La anterior usaba un método que ya no existe y ningún informe PDF se abría.

## 19.0.1.0.1 — 28/09/2026

- Cambio local: una sola cabecera `Content-Disposition` al descargar un informe. Con dos, Chrome rechazaba la respuesta y fallaba la impresión de comprobantes desde el TPV.
- Cambio local: las opciones del informe ya no se decodifican dos veces, lo que convertía «+» en espacios y rompía «%».
- Cambio local: API de usuario de Odoo 19 y pruebas de las cabeceras y de la URL del informe.

## 19.0.1.0.0 — 01/09/2026

- Incorporado sin cambios desde la versión de Cetmix para Odoo 19.
