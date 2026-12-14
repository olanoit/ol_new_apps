# Reglas de entrega de los paquetes del planificador

Valen para todos los paquetes desde el 15 de CREVAL. El requerimiento solo
anota lo que cambie para él.

1. **Diseño**: `docs/planificador/DISENO_<paquete>.md`, con la sección
   «Diferencias frente al requerimiento».
2. **Pruebas en la suite**: al menos una por código, hecha con un usuario sin
   derechos de administrador (el de quien usa la pantalla).
3. **Prueba de pantalla** para cada pantalla nueva o cambiada: la abre y recorre
   cada clic.
4. **Capturas**: una por criterio de aceptación en la base de desarrollo del
   cliente, junto a la maqueta del mismo estado. Las capturas no van al
   repositorio, que es público.
5. **Verificación** en la base de construcción con su caso de referencia y en la
   de mobiliario, para comprobar que la otra vertical no cambia.
6. **`ARQUITECTURA_COMUN.md` al día** en el mismo commit cuando se toca algo
   común.
7. **Tabla final por código**: commit, versión, pruebas y diferencias, con la
   salida de la suite.
