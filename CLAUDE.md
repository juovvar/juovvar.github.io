# CLAUDE.md — juovvar.github.io

Portafolio personal de Juan José Oviedo Varona. Landing estática en GitHub Pages que se
actualiza sola a partir de la actividad pública en GitHub, más un CV en PDF.

## Fuente de verdad del diseño
- `docs/design/index.mockup.html` y `docs/design/cv.mockup.html` son los mockups APROBADOS.
  No se editan nunca. Todo el diseño, los textos, los tokens CSS y el comportamiento salen de ahí.
- Si algo del mockup choca con una regla de este archivo, gana este archivo; si la duda es de
  diseño, pregunta antes de inventar.
- `docs/decisions.md` registra las decisiones y su porqué. Agrega ahí cada decisión nueva.

## Reglas de trabajo
- **No ejecutes comandos git** (ni commit, ni add, ni push, ni branch). Juan maneja Git.
- Trabaja por fases. Al cerrar cada fase: detente, resume qué cambió, cómo probarlo y qué
  commit sugieres (mensaje en Conventional Commits). No avances sin su confirmación.
- Antes de un cambio grande, presenta un plan corto y espera aprobación.
- El entorno de desarrollo es Windows (PowerShell). Da comandos compatibles.
- Si falta un dato (token, URL, año), deja un TODO visible y avísalo; no lo inventes.

## Arquitectura
- `site/` es la fuente de la página publicada. El build genera `_site/` (en .gitignore) y
  solo `_site/` se despliega con `actions/deploy-pages`. Nada generado se sube al repo.
- `scripts/build_data.py` consulta la API de GitHub, aplica `SITE_CONFIG` y escribe los datos
  dentro del HTML de `_site/index.html` como `<script type="application/json" id="portfolio-data">`.
- `cv/` contiene la plantilla del CV (no se publica). Al público solo llegan los PDF.
- Front: HTML + CSS + JavaScript sin frameworks, sin build de JS, módulos ES nativos.
- Scripts en Python 3.12, solo con dependencias de `requirements.txt`.

## Configuración (nunca en archivos del repo)
- `SITE_CONFIG` (variable de Actions, JSON): `hiddenRepos`, `sections`, `cv.mode`
  (`off` | `manual` | `auto`). Se valida al inicio del build; si es inválida, el build falla.
- `WEB3FORMS_KEY` (variable de Actions): se inyecta en el build.
- `GITHUB_TOKEN` del workflow para la API; si no alcanza, `PORTFOLIO_TOKEN` (secret,
  token de solo lectura).
- Un repo oculto no puede aparecer en NINGÚN dato publicado.

## Seguridad y compatibilidad con bloqueadores (obligatorio)
- Cero recursos de terceros: sin analítica, CDNs, embeds, iframes ni captchas.
  La única petición externa del navegador es el POST del formulario a `api.web3forms.com`.
- IBM Plex Sans y Mono autoalojadas en `site/assets/fonts/` (woff2 + OFL.txt).
- CSP endurecida sin `'unsafe-inline'`: CSS y JS en archivos propios, sin atributos `style=""`.
- Clases e IDs nunca contienen: ad, ads, advert, banner, sponsor, promo, social, share,
  popup, modal, cookie, newsletter, subscribe, linkedin, twitter, facebook, track.
  Se comprueba **por palabra**: el nombre se parte en segmentos separados por `-` o `_` y
  ningún segmento puede ser una de esas palabras (`ad-slot` no; `section__head` sí).
- Todo texto que venga de la API se escapa antes de insertarse en el HTML.

## Calidad
- `build_data.py` tiene pruebas con pytest usando respuestas de la API guardadas en
  `tests/fixtures/`; las pruebas nunca usan red.
- Accesibilidad AA, foco visible, `prefers-reduced-motion` respetado, HTML semántico.
- Sin JavaScript la página se lee completa en inglés (contenido estático en el HTML).
- Comprueba a 1440, 768 y 390 px, en EN y ES.

## Idiomas
- Inglés por defecto, español opcional (`?lang=es`, recordado en localStorage).
- Textos de interfaz en `site/i18n/`. Descripción ES = descripción del repo en GitHub;
  descripción EN = `description_en` de `.github/portfolio.json` en cada repo (si falta,
  se usa la ES). No se traducen nombres de proyectos, tecnologías ni mensajes de commit.
