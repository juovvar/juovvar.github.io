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
- `cv.mode`: `off` (sin botón ni PDF publicados) | `auto` (PDF generados en el workflow con
  Playwright). El modo `manual` y la propuesta por pull request se descartaron: ver
  "Rediseño del CV".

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
- **En CI el build es estricto:** `WEB3FORMS_KEY` obligatoria si `contact` está visible y, desde el
  rediseño del CV, `CV_DATA` válido si `cv.mode` es `auto`.
- **Acciones por etiqueta mayor** (`@v4`, `@v5`, `@v3`); fijarlas por SHA se evalúa en la fase 5.
- **Cierre del diagnóstico del token (2026-11-30, primera ejecución manual):** con `github.token` se
  leen sin errores GraphQL pinnedItems (3), `portfolio.json` (3/3), history, checkSuites y los 6
  repos públicos → **no se crea `PORTFOLIO_TOKEN`**. `workflowRun` queda **sin confirmar**: ningún
  repo fijado tiene workflows. Cuando `trazabilidad-cafe-cauca` tenga CI se repite el diagnóstico;
  si `workflowRun` sigue en 0 con ejecuciones existentes, se crea `PORTFOLIO_TOKEN`.

## Implementación (fase 5)
- **Guardia permanente `tests/test_site_static.py`** (corre en CI con el resto de pytest): CSP exacta
  de `index.html` y `404.html`; sin `style=""`, `<style>`, manejadores `on*`, scripts en línea ni
  `eval`; URLs externas solo a github.com, www.linkedin.com y api.web3forms.com (enlaces o destino del
  formulario, nunca recursos); CSS sin `@import` ni `url()` externas; nombres de clase/ID (HTML, CSS y
  los que genera el JS) sin palabras prohibidas por segmento; `en.json` y `es.json` con las mismas
  claves y marcadores; toda clave usada existe; un h1, `main`, IDs únicos, svg decorativos con
  `aria-hidden`, controles con `<label>`, `prefers-reduced-motion` y `:focus-visible` para todo
  selector que quite el outline.
- **Auditoría en navegador `scripts/dev/audit.py`** (solo desarrollo, Playwright): variantes normal,
  con CI y hostil (HTML/JS en descripciones, stack y commits). Resultado al cerrar la fase: cero
  peticiones externas, cero violaciones de CSP, contraste AA en todo el texto visible, 25 elementos
  enfocables con outline, sin movimiento con `reduce`, versión sin JS completa en inglés y nada de la
  API se interpreta como HTML.
- **`.stack { overflow-wrap: anywhere }`:** la auditoría hostil mostró scroll horizontal a 390 px con
  un nombre de tecnología largo sin espacios. Con los datos del mockup la captura queda idéntica píxel
  a píxel (comprobado), así que no altera el diseño aprobado.
- **Acciones actualizadas a Node 24:** `checkout@v7`, `setup-python@v7`, `upload-pages-artifact@v5`,
  `deploy-pages@v5` (últimas estables marcadas "Latest" en sus repositorios oficiales). Cambios de
  ruptura revisados: checkout v7 bloquea PR de forks en `pull_request_target`/`workflow_run` (no se
  usan); setup-python v7 quita `pip-install` (no se usa); upload-pages-artifact ≥ v4 excluye dotfiles
  (`_site` no tiene). La documentación oficial aún no muestra la pareja `upload-pages-artifact@v5` +
  `deploy-pages@v5`; se valida con la primera ejecución.
- **Etiquetas mayores + Dependabot en vez de SHA:** las cuatro acciones son de la organización
  `actions` de GitHub. Dependabot (`github-actions`, semanal, agrupado) mantiene las versiones al día.

## Implementación (fase 6 · CV)
- **Base: `docs/design/cv.mockup.html` simplificado** (sin números de sección, Mono solo en fechas, sin
  subrayados, 2 viñetas por proyecto, contacto en dos líneas). Producción: `cv/cv.html` + `cv.css` +
  `cv.js` (módulo); fuentes de `site/assets/fonts/` (sin Google Fonts).
- **CSP del CV:** `default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self';
  img-src 'self' data:; connect-src 'self'; form-action 'none'; base-uri 'self'; object-src 'none';
  frame-src 'none'`. `connect-src 'self'` es para el `fetch` de los datos.
- **Papel por `<link>`:** Letter en `cv.css`; si los datos piden A4, `cv.js` añade `cv-a4.css`. El mockup
  reescribía un `<style>` y fijaba variables con `style.setProperty`; eso se sustituye por archivos y
  por la clase `.page-probe` en `checkFit()`, sin estilos en línea.
- **Aviso estático en `cv.html`:** si el CV se abre como `file://` (los módulos ES se bloquean) o sin JS,
  se queda visible un aviso con `python -m http.server` → `http://localhost:8000/cv/cv.html`. `cv.js`
  lo reemplaza al cargar, o muestra su propio aviso si los datos no cargan.
- **Cursos sin año:** proveedor y estado en Sans dentro del texto ("Udemy · In progress" / "Udemy ·
  En curso"); la columna de la derecha (Mono) queda solo para fechas. `status`: `inProgress` | `done`.
  Los nombres de los cursos van tal como aparecen en Udemy (no se traducen).
- **Datos reales del CV:** no están en el repo (ver `cv/cv.local.json`, ignorado por git, y el secret
  `CV_DATA`). El año de cada proyecto lo da Juan; nunca se deriva de `createdAt`.
- **Verificación:** `scripts/render_cv.py` (Playwright, `preferCSSPageSize`, `printBackground`) exige
  una página y cero errores; `scripts/dev/check_cv_pdf.py` (pypdf, solo en `requirements-dev.txt`)
  comprueba tamaño, orden del texto con los títulos estándar, fuentes IBM Plex incrustadas y enlaces.
  `tests/test_site_static.py` cubre también `cv/`.

## Rediseño del CV (datos fuera del repo)
- **Los datos reales nunca entran al repo:** `cv/cv.local.json` (ignorado por git) en local y el
  secret `CV_DATA` en CI. `cv/cv.json` desaparece. `cv/cv.example.json` tiene datos ficticios con el
  mismo esquema y sirve de plantilla y para las pruebas. Una prueba compara sus campos
  identificativos con `cv.local.json` cuando existe; si no, comprueba una lista de identificadores
  ya públicos.
- **`CV_DATA` es un secret, no una variable:** las variables se ven en la configuración del repo y
  los secrets se enmascaran en el log. Va minificado en una línea y en ASCII
  (`cv_schema.py --minify`), para que el pegado no rompa ni la codificación ni el enmascarado.
- **Esquema estricto (`scripts/cv_schema.py`):** las claves son exactas. Los errores dan solo la ruta
  del campo, nunca el valor, y un JSON roto da línea y columna, sin el contenido.
- **Solo `off` | `auto`:** `manual` se elimina; un `SITE_CONFIG` con `manual` falla con un mensaje
  que lo explica. `site/assets/cv/` nunca se copia a `_site`: los PDF los escribe `render_cv.py`
  directamente en `_site/assets/cv/`, así que un PDF local no puede publicarse por error.
- **Orden en el workflow:** `build_data.py` valida `CV_DATA` antes de llamar a la API y deja
  `cv_mode` en `$GITHUB_OUTPUT`. Solo con `auto` se restaura la caché de Chromium
  (`actions/cache@v6`, clave por `requirements-cv.txt`), se instala Playwright y se genera el CV.
  Si falla cualquier paso (falta el secret, datos inválidos o más de una página), no se sube el
  artefacto y Pages sigue sirviendo la versión anterior.
- **Copia temporal:** `render_cv.py` copia la plantilla y las fuentes a un directorio temporal, escribe
  ahí los datos como `cv.local.json`, sirve esa carpeta en `127.0.0.1` y la borra al terminar.
  Los errores de consola se cuentan; su texto solo sale con `--verbose` (en local).
- **Una sola versión de Playwright:** `requirements-cv.txt` (`playwright==1.48.0`, la que ya tenía
  `requirements-dev.txt` y la instalada en `.venv`), y `requirements-dev.txt` la incluye con `-r`.
- **Nombre en el título:** `cv.html` y `cv.js` ya no llevan el nombre fijo: el título del documento
  sale de `name` en los datos.
