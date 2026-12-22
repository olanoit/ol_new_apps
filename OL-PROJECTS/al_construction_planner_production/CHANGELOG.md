Historial de cambios — Planificación de obra: orden de fabricación del mueble (AL)
==================================================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_construction_planner_production.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261222.2 — 22/12/2026

- El coordinador y el residente del documento siguen la forma de trabajo de la obra.

## 20261222.1 — 22/12/2026

- Paquete 23 de CREVAL: los textos dicen «Coordinador de obra».

## 20261214.1 — 14/12/2026

- El requerimiento de accesorios con cambios se puede enviar a aprobación sin permisos de administrador.

## 20261212.1 — 12/12/2026

- Paquete 1.32, M132-02: declara los tipos de cambio de los accesorios de armado en la tabla de rutas genérica.

## 20261101.8 — 16/11/2026

- Seguridad: en el pedido de accesorios, el accesorio del plan, su saldo y su costo los pone el sistema, y lo enviado a aprobación ya no se cambia. Antes se podía subir el saldo a mano para que el pedido entrara a la orden sin aprobación, o subir la cantidad con el pedido en aprobación.

## 20261101.7 — 01/11/2026

- M116-08: el cuadro dinámico «Presupuestado frente a real de fabricación» parte los nombres largos con el ancho máximo de Ajustes.

## 20261027.6 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261019.5 — 23/10/2026

- Requerimiento CREVAL v1.0, capítulo 5: accesos, menús y botones con los grupos en dos ejes (Plan: consulta, planificador, aprueba; Ejecución: reporta avance, ejecuta, valida, aprueba).

## 20261019.4 — 19/10/2026

- Paquete 1.10, M110-04: «Pedir accesorios» y su aviso salen de las etapas marcadas «Accesorios a pedido desde la orden» (ya no del código de armado) y el informe compara solo las etapas de la orden. M110-08: cifras de la solicitud del pedido de accesorios.

## 20261018.3 — 18/10/2026

- Confirmar la orden sin accesorios ya no falla para el comprador: el aviso a Logística se arma aunque no pueda leer las compañías de los demás usuarios.

## 20261017.2 — 17/10/2026

- El pedido de accesorios no vuelve a proponer lo que la orden ya trae en sus componentes (prueba en dev1 del 17-oct).

## 20261017.1 — 17/10/2026

- Puente nuevo (paquete 1.9, M19-02 y M19-05): accesorios de armado desde la orden y presupuestado frente a real en la orden y en el planificador.
