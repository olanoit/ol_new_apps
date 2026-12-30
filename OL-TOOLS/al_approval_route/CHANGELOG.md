Historial de cambios — Rutas de aprobación (AL)
===============================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_approval_route.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261230.1 — 30/12/2026

- Actualización: una base que recibe de una vez los paquetes 23 y 30 de CREVAL ya no se detiene al crear las rutas de «Partida del catálogo».

## 20261222.3 — 22/12/2026

- «Si cumple, los demás no corren»: un equipo puede tener su propia ruta.
- La solicitud dice qué tramos no corren y por qué.

## 20261222.2 — 22/12/2026

- «Por revisar» muestra documento, tipo, obra, tramo y espera; quien aprueba ve todos los tramos.

## 20261222.1 — 22/12/2026

- Paquete 23 de CREVAL: la ruta admite responsables del documento (residente, coordinador, gerente de operaciones y jefe del departamento), respaldo del aprobador y la condición «Aplica a».
- Paquete 23 de CREVAL: el tramo de quien pide se da por cumplido y, si era el único, aprueba el gerente de la obra. Quien está en dos tramos seguidos aprueba una vez.
- Paquete 23 de CREVAL: «Por revisar» muestra quién solicita y desde cuándo espera.

## 20261212.7 — 12/12/2026

- Paquete 1.32, M132-07: la columna «Documento» de la bandeja muestra el número completo.

## 20261212.6 — 12/12/2026

- Paquete 1.32, M132-07: los grupos de «Por revisar» se abren desplegados.

## 20261212.5 — 12/12/2026

- Paquete 1.32, M132-07: menú «Por revisar» con las aprobaciones del usuario, enlace al documento y botones «Aprobar» y «Rechazar» por fila.

## 20261212.4 — 12/12/2026

- Paquete 1.32, M132-04: el mínimo de aprobadores del tipo no cuenta en las solicitudes con ruta.

## 20261212.3 — 12/12/2026

- Paquete 1.32, M132-05: cada aprobador guarda la fecha en que aprobó y el motor del documento solo lo escribe el sistema.

## 20261212.2 — 12/12/2026

- Paquete 1.32, M132-03: subtotal de cada línea en la solicitud, estado de la aprobación en el documento, y la tarjeta del tablero cuenta solo lo que le toca al usuario.

## 20261212.1 — 12/12/2026

- Paquete 1.32, M132-01: tabla de rutas, tramos, documento de origen y motor de la compañía, separados del planificador de obra. Agrega «Reemplaza los tramos anteriores» y valida los tipos de cambio de cada documento.
