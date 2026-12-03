# Reglas para el agente

1. Antes de empezar: leé `PROJECT.md`, `BACKLOG.md` y el `verify/Fx.md` de la fase que te pido.
2. Hacé solo lo de esa fase. Lo que encuentres fuera de alcance va a `BACKLOG.md` (sección "Ideas"), no al código.
3. Commits chicos con Conventional Commits, en español: `feat:`, `fix:`, `test:`, `docs:`, `chore:`, `refactor:`. Ejemplo: `feat(api): POST /predict con imagen anotada`.
4. Al terminar la fase:
   - corré todo lo de `verify/Fx.md`, marcá cada casilla y completá la sección "Resultado" (comandos, salidas resumidas, latencias, problemas);
   - actualizá "Estado" en `PROJECT.md` y marcá la fase en `BACKLOG.md`;
   - último commit `docs: cierre Fx`, tag `fx` (por ejemplo `f1`) y `git push --follow-tags`.
5. Si un check no pasa, no lo marques: explicá por qué en "Resultado" y preguntame.
6. Nunca subas `models/`, `data/`, `config.yaml` ni credenciales.
7. Respondé en español.
