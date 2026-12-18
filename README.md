# Calendario Real Madrid (suscripción iPhone)

Cada dos semanas, GitHub lee el calendario oficial de realmadrid.com y publica un archivo `realmadrid.ics` con todos los partidos del primer equipo masculino (Liga, Copa del Rey, Champions, Supercopa de España, Supercopa de Europa y Mundial de Clubes) **que ya tienen fecha y hora confirmadas**. Los que salen como "por confirmar" se añaden solos en la ejecución en la que se confirmen.

- Título del evento: `ATH - RMA | LIGA` (local primero, siglas de 3 letras, competición abreviada).
- Ubicación: el estadio donde se juega, según la web del club (incluye sedes neutrales).
- Aviso: 1 hora antes.
- Siglas de competición: LIGA, UCL, CR, SCE (Supercopa de España), SCU (Supercopa de Europa), MDC (Mundial de Clubes).

## Archivos

| Archivo | Qué hace |
|---|---|
| `rm_calendar.py` | Descarga los partidos, filtra y genera el calendario. Solo Python estándar. |
| `teams.json` | Siglas de 3 letras por equipo. Edítalo para cambiar o añadir siglas. |
| `.github/workflows/actualizar.yml` | Ejecución automática quincenal (lunes de semana ISO par, 07:17 hora de Madrid en invierno). |
| `docs/realmadrid.ics` | El calendario publicado. |
| `docs/index.html` | Página para suscribirse desde el iPhone (la que compartes con otros). |
| `docs/last_run.txt` | Resumen de la última ejecución. |

## Puesta en marcha (una vez, unos 20 minutos)

1. **Crear el repositorio.** En github.com: botón **New** > nombre `rm-calendario` > **Public** (GitHub Pages gratis requiere repo público; no contiene nada privado) > **Create repository**.
2. **Subir los archivos.** En el repo vacío: **uploading an existing file** > arrastra `rm_calendar.py`, `teams.json`, `README.md`, `.gitignore` y la carpeta `docs` > **Commit changes**.
3. **Crear el workflow** (la carpeta `.github` suele estar oculta en Finder/Explorador, así que mejor crearla a mano): **Add file > Create new file** > en el nombre escribe `.github/workflows/actualizar.yml` > pega el contenido del archivo > **Commit changes**.
4. **Activar Pages.** **Settings > Pages** > Source: **Deploy from a branch** > Branch: `main` y carpeta `/docs` > **Save**. Tras 1-2 minutos aparece la URL: `https://TU_USUARIO.github.io/rm-calendario/`.
5. **Primera ejecución.** Pestaña **Actions** > si pide habilitar workflows, acéptalo > **Actualizar calendario Real Madrid** > **Run workflow**. Debe terminar en verde.
6. **Suscribirte en el iPhone.** Abre en Safari `https://TU_USUARIO.github.io/rm-calendario/` y pulsa el botón. Al suscribirte, **desactiva "Eliminar alertas"** para que suene el aviso de 1 hora.

Para que se suscriba otra persona, pásale esa misma página.

## Avisos si algo cambia

No hace falta configurar correo: GitHub te manda un email cuando falla una ejecución programada (comprueba en **Settings > Notifications > Actions** que esté activado). El script falla a propósito, sin borrar el calendario publicado, si:

- la web no responde o deja de devolver partidos (cambio de formato),
- faltan campos que necesita (fecha, estado de confirmación, competición, estadio),
- aparece un rival sin sigla en `teams.json` o una competición oficial que no reconoce. En estos dos casos **sí publica** el calendario (con sigla provisional) y el fallo es solo para avisarte. Lo arreglas añadiendo la línea en `teams.json`.

## Cambios habituales

- **Siglas:** edita `teams.json` directamente en GitHub (icono del lápiz).
- **Frecuencia:** en el workflow, el cron `17 6 * * 1` es semanal y el primer paso salta las semanas impares. Para hacerlo semanal, borra ese paso de comprobación.
- **Duración del evento o antelación del aviso:** `MATCH_DURATION` y `ALARM_BEFORE` al principio de `rm_calendar.py`.

## Nota sobre la fuente

Usa el mismo endpoint JSON que carga el calendario de realmadrid.com (no es una API pública documentada). El campo `isScheduled` es el que la web usa para distinguir "fecha y hora por confirmar". Si el club rediseña la web, el script avisará y habrá que adaptarlo.
