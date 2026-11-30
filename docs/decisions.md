# Decisiones del proyecto

Registro de lo decidido y por qué. Las nuevas decisiones se agregan al final.

## Diseño
- **Concepto:** ficha técnica (encabezado y proyectos) + changelog (actividad).
- **Tema:** solo oscuro. Fondo grafito cálido (#1E1D1B), texto hueso, nada de negro ni blanco puro.
- **Acento:** óxido #D9824B, en no más del 5-10 % de la página. Elegido sobre verde salvia
  porque el verde ya está reservado para el estado "CI passing".
- **Tipografía:** IBM Plex Sans + IBM Plex Mono (OFL, autoalojadas). Se descartó Open Sans por genérica.
- **Retícula de 12 columnas** (6 en tablet, 1 en móvil) sobre el ancho del contenido; la regla
  graduada marca exactamente esas columnas y toda división vertical cae en una marca.
- **Barra superior fija:** "NN · Sección · Rev. fecha"; el rótulo cambia por sección
  (IntersectionObserver) y una marca óxido recorre la regla según el avance del scroll.
- **Sin animaciones de aparición del contenido** ni texto rotativo en el rol: son marcas de plantilla.
- **Sin foto.** Sin estrellas ni forks en las tarjetas.
- **Estado de CI** solo se muestra si existe (passing / failing).
- **Rol:** EN "Software developer · Secure, tested, deployed backends" /
  ES "Desarrollador de software · Backend seguro, probado y desplegado".
  Compromete a que los proyectos fijados tengan pruebas.

## Contenido y datos
- **Proyectos:** los repos fijados (pinned) de GitHub, en su orden; el primero es el destacado.
- **Idiomas:** inglés por defecto, español opcional. Descripción ES en GitHub; EN en
  `.github/portfolio.json` de cada repo.
- **Configuración privada:** variable de Actions `SITE_CONFIG` (no es un archivo del repo):
  repos ocultos, secciones visibles y `cv.mode`.
- **Datos generados** en el build, inyectados en el HTML publicado; nunca se suben al repo.
- **No hay panel de administración con login:** GitHub Pages no tiene servidor y la verificación
  en el navegador no da seguridad. GitHub (pins, variables, github.dev) es el panel.

## Formulario
- Web3Forms (plan gratuito), envío con fetch. Anti-spam: honeypot + filtro del servidor.
- **Sin hCaptcha:** es un script de terceros que algunos bloqueadores frenan.

## Bloqueadores de anuncios (requisito)
- Ningún bloqueador debe tener que bloquear ni ocultar nada: cero terceros, fuentes locales,
  CSP estricta y nombres de clases/IDs sin palabras que activan filtros cosméticos.

## CV
- Documento aparte: claro, una página, una columna, apto para ATS, títulos estándar sin números.
- Pensado para los ~7 s de revisión: nombre, rol, proyectos con año, formación y palabras clave.
- `cv.mode`: `off` (sin botón ni PDF publicados) | `manual` (PDF subidos a mano, fase 1) |
  `auto` (generado con Playwright y propuesto por pull request, fase 2).

## Implementación (fase 2)
- **Nombres prohibidos por palabra:** la lista de CLAUDE.md se aplica a segmentos separados por
  `-` o `_`, como hacen los filtros cosméticos. `section__head`, `contact__lead` e `is-fading` valen.
- **Secciones ocultables:** solo `activity` y `contact`. `projects` siempre se muestra (estado vacío
  si no hay fijados). Las visibles se renumeran sin huecos y la barra superior usa esa numeración.
- **Ensamblado atómico en `build_data.py`:** arma `_site/` desde `site/` en una carpeta temporal y
  solo al final reemplaza la anterior. Sustituye al paso "copiar site/ a _site/" del workflow.
- **HTML sin JS generado por el build:** fecha de revisión, pie, enlace del CV (se quita con
  `cv.mode: off`) y secciones ocultas se resuelven en el HTML estático.
- **Clave de Web3Forms en un campo oculto `access_key`** (no en el JSON de datos): así el formulario
  también se envía sin JS (POST nativo, permitido por `form-action`). Las claves de Web3Forms son
  públicas por diseño. Se añade un campo `subject` traducido.
- **Fuentes:** IBM Plex Sans 1.1.0 y Plex Mono 1.1.0 (woff2 "complete" de los paquetes npm
  `@ibm/plex-*`), con OFL.txt. Frente al mockup (Google Fonts) solo cambia el hinting de Plex Sans
  (unos 0,4 % de píxeles en los contornos); la maquetación coincide al píxel.
- **Traducciones en JSON** (`site/i18n/`), con marcadores `{n}`/`{date}` y plurales `_one`/`_other`.
- **Desarrollo:** Python 3.12 en `.venv` (igual que CI). Playwright en `requirements-dev.txt`, que el
  workflow no instala; las capturas van a `.screenshots/` (ignorada por git).

## Implementación (fase 3)
- **Grabación real de la API (`--record`)** con `GH_RECORD_TOKEN`: formato
  `{"format":1,"recordedAt","login","exchanges":[{operation,variables,response}]}`; `response` es solo
  el cuerpo GraphQL. Antes de guardar se comprueba que el token no aparezca y que no haya ningún
  `isPrivate: true`; si falla, no se escribe nada. Con `--fixture`, `generatedAt` = `recordedAt`
  (build reproducible).
- **Login:** `--login`, si no `GITHUB_REPOSITORY_OWNER`, si no `juovvar`. No se usa `viewer`
  (en Actions sería el bot).
- **`--probe` sustituye a la comparación local de tokens:** el GITHUB_TOKEN de Actions no se puede
  imitar en local. `--probe` informa por repo qué se puede leer (pinnedItems, portfolio.json,
  checkSuites/workflowRun, history) sin descripciones, textos, mensajes ni ids; los privados y los
  ocultos salen como `pinned[n] (omitido)`. Se usará en el primer workflow de la fase 4.
- **CI:** los últimos 10 commits; cuenta el primero con suites `COMPLETED` que tengan `workflowRun`.
  Con la API real los repos no tienen Actions: sus suites están en `QUEUED` sin `workflowRun`
  (apps instaladas) → `ci: none`. Los casos passing/failing de las pruebas se derivan de la grabación.
- **topLanguages sin HTML, CSS ni SCSS** (`EXCLUDED_LANGUAGES`): describen maquetas y estilos, no el
  trabajo; con ellos un repo con una maqueta exportada dominaba el ranking. Top 3 en % entero.
- **`stack` opcional en `.github/portfolio.json`** (nombres visibles, en el orden del autor). Si falta:
  topics → `scripts/stack_names.py` sin `html`, `css` ni `pytest` (`EXCLUDED_STACK_TOPICS`); sin topics,
  lenguajes. portfolio.json solo admite `name`, `description_en` y `stack`; otra clave o un tipo
  incorrecto hacen fallar el build.
- **Demo:** `homepageUrl` sin esquema recibe `https://`; solo se aceptan http/https, si no `demo: null`.
- **`SITE_CONFIG.activityExclude`** (opcional, por defecto `[]`): quita repos solo de `recentCommits` y
  `topLanguages`; siguen contando en `publicRepos` y pueden estar fijados. Distinto de `hiddenRepos`,
  que los borra de todo. Opcional para que las configuraciones existentes sigan siendo válidas.
- **Mensajes de commit:** se usa `messageHeadline` tal como lo da GitHub (recorta con "…" los largos).

## Implementación (fase 4)
- **Workflow único `deploy.yml`:** push a `main`, cron diario `17 6 * * *` y `workflow_dispatch`.
  Job `build` (pruebas → build → artefacto) y job `deploy` (`deploy-pages`). Concurrency `pages`
  sin cancelar el despliegue en curso.
- **Permisos por job y nada a nivel global** (`permissions: {}`): `build` solo lee (`contents`,
  `actions`, `checks`); `deploy` tiene `pages: write` + `id-token: write`. El checkout no guarda
  credenciales (`persist-credentials: false`).
- **Token:** `secrets.PORTFOLIO_TOKEN || github.token`. `PORTFOLIO_TOKEN` es opcional y solo se crea
  si el diagnóstico demuestra que `github.token` no alcanza.
- **`--probe` solo a mano** (input `diagnostico`, boolean, por defecto false), antes del build y con
  `continue-on-error`: el diagnóstico nunca impide el despliegue. Imprime la fuente del token
  (`PORTFOLIO_TOKEN` o `github.token`), nunca su valor.
- **Logs públicos:** sin `SITE_CONFIG` válida, `--probe` no imprime ningún nombre de repo (no sabe
  cuáles están ocultos). Con ella, solo los públicos no ocultos. El workflow le pasa `SITE_CONFIG`.
- **En CI el build es estricto:** `WEB3FORMS_KEY` obligatoria si `contact` está visible y los PDF del
  CV obligatorios si `cv.mode` ≠ `off`. Hasta la fase 6 (CV), `cv.mode` debe ser `off`.
- **Acciones por etiqueta mayor** (`@v4`, `@v5`, `@v3`); fijarlas por SHA se evalúa en la fase 5.
