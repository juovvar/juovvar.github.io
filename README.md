# juovvar.github.io

[![Deploy](https://github.com/juovvar/juovvar.github.io/actions/workflows/deploy.yml/badge.svg)](https://github.com/juovvar/juovvar.github.io/actions/workflows/deploy.yml)

Portafolio de Juan José Oviedo Varona: https://juovvar.github.io

Landing estática que se actualiza sola a partir de mi actividad pública en GitHub. Muestra los
repos fijados, los lenguajes más usados y los últimos commits, con un formulario de contacto.
Funciona sin JavaScript (versión en inglés), no carga nada de terceros y es compatible con
bloqueadores de anuncios.

## Cómo funciona

```
site/  ──┐
         ├─ scripts/build_data.py ──► _site/ ──► GitHub Pages
API de GitHub (GraphQL) + SITE_CONFIG
```

- `site/` es la fuente: HTML, CSS y JS sin frameworks, fuentes IBM Plex autoalojadas y textos
  en `site/i18n/`.
- `scripts/build_data.py` consulta la API, aplica `SITE_CONFIG` y arma `_site/` de forma
  atómica. Escribe los datos en `_site/index.html` como
  `<script type="application/json" id="portfolio-data">` y rellena la versión sin JS.
- `.github/workflows/deploy.yml` hace el despliegue. Se ejecuta en cada push a `main`, a diario
  a las 06:17 UTC y a mano (con la opción de diagnóstico). Pasos: pruebas → build → Pages.
- `_site/` no se sube nunca al repo.

> GitHub desactiva los workflows programados tras **60 días sin actividad** en el repo. Si el
> portafolio deja de actualizarse, reactívalo en Actions → Deploy → "Enable workflow".

## Puesta en marcha

### 1. Pages
Settings → Pages → Build and deployment → **Source: GitHub Actions**.

### 2. Variables de Actions
Settings → Secrets and variables → Actions → pestaña **Variables**:

| Variable | Obligatoria | Contenido |
|---|---|---|
| `SITE_CONFIG` | Sí | JSON con el esquema de abajo. Si es inválido, el build falla. |
| `WEB3FORMS_KEY` | Si `contact` está visible | Clave de acceso de [Web3Forms](https://web3forms.com). Es pública por diseño (va en el HTML). |

`SITE_CONFIG`:

```json
{
  "hiddenRepos": [],
  "sections": { "activity": true, "contact": true },
  "cv": { "mode": "off" },
  "activityExclude": []
}
```

| Clave | Tipo | Efecto |
|---|---|---|
| `hiddenRepos` | lista de nombres | El repo no aparece en **ningún** dato publicado: proyectos, lenguajes, commits ni número de repos. |
| `sections.activity` / `sections.contact` | `true` / `false` | Muestra u oculta la sección. Las visibles se renumeran. "Proyectos" siempre se muestra. |
| `cv.mode` | `"off"` / `"auto"` | `off`: sin botón ni PDF, y el workflow no instala Playwright. `auto`: el workflow genera los dos PDF desde el secret `CV_DATA` (ver [CV](#cv)); si falta, es inválido o no cabe en una página, el build falla y Pages conserva la versión anterior. |
| `activityExclude` | lista de nombres (opcional, `[]` por defecto) | Quita el repo solo de "commits recientes" y de los lenguajes. Sigue contando en el número de repos y puede estar fijado. |

Las claves son exactas: una clave desconocida o un tipo incorrecto hacen fallar el build.

### 3. Token (opcional): `PORTFOLIO_TOKEN`
Por defecto el workflow usa el `github.token` del propio workflow. Si existe el secret
`PORTFOLIO_TOKEN`, se usa ese en su lugar (`secrets.PORTFOLIO_TOKEN || github.token`).

**Estado actual (diagnóstico del 2026-11-30): no hace falta.** `github.token` lee sin errores
pinnedItems, `portfolio.json`, history, checkSuites y los repos públicos. Queda **sin confirmar
`workflowRun`**, porque ningún repo fijado tiene workflows todavía. Cuando
`trazabilidad-cafe-cauca` (u otro fijado) tenga CI con ejecuciones, vuelve a lanzar el
diagnóstico. Si en ese repo sigue saliendo `workflowRun no (0)`, crea `PORTFOLIO_TOKEN`. Ver
[Diagnóstico](#diagnóstico-del-token---probe).

## Cada proyecto: `.github/portfolio.json`
Los proyectos son los **repos fijados** en el perfil de GitHub, en su orden (el primero es el
destacado). Cada uno puede llevar `.github/portfolio.json` en su rama por defecto:

```json
{
  "name": "Bitácora Cafetera",
  "description_en": "Traceability system for coffee from small-scale producers…",
  "stack": ["Python", "Flask", "MongoDB Atlas", "JavaScript"]
}
```

- **Todas las claves son opcionales**, pero solo se admiten estas tres. Si el JSON está mal
  formado o trae otra clave, el build falla (no se publican datos a medias).
- Sin `name` se usa el nombre del repo. La descripción en español es la del repo en GitHub, y la
  inglesa es `description_en` (si falta, se usa la española).
- Sin `stack` se usan los topics del repo (sin `html`, `css` ni `pytest`, con los nombres de
  `scripts/stack_names.py`). Si tampoco hay topics, se usan sus lenguajes.
- La demo es el campo "Website" del repo. Si falta el esquema se antepone `https://`; solo se
  aceptan http y https.
- La licencia y el estado de CI (GitHub Actions) salen del propio repo.

## Diagnóstico del token (`--probe`)
`build_data.py --probe` hace las mismas consultas que el build e informa, por repo fijado, qué
campos pudo leer. No imprime descripciones, textos, mensajes de commit, ids ni el token. Los
repos privados y los de `hiddenRepos` salen como `pinned[n] (omitido)`. Si `SITE_CONFIG` falta o
es inválida, no muestra ningún nombre.

**En Actions:** Actions → Deploy → Run workflow → marca **diagnostico** → Run. El paso
"Diagnóstico del token" corre antes del build y nunca impide el despliegue. Su salida es
**pública**, como todo log de un repo público.

Ejemplo de salida:

```
Fuente del token: github.token
Token: GITHUB_TOKEN · usuario: juovvar · SITE_CONFIG: válido
pinnedItems: legible · 3 repos
  pinned[1] trazabilidad-cafe-cauca: portfolio.json legible · history 10 commits · checkSuites 10 · workflowRun no (0)
  …
repositorios públicos: 6 · con history del autor: 6
errores GraphQL: ninguno
```

**Cómo decidir si hace falta `PORTFOLIO_TOKEN`:**

| Lo que ves con `github.token` | Significa | Qué hacer |
|---|---|---|
| `errores GraphQL: ninguno`, `pinnedItems: legible` con todos tus fijados, `portfolio.json legible` en los que lo tienen y las mismas cifras que con tu token personal | `github.token` alcanza | Nada. No crees el token. |
| Errores como `FORBIDDEN en user.pinnedItems.nodes.defaultBranchRef…` o `NOT_FOUND en …checkSuites` | El token del workflow no puede leer algo de otros repos (típicamente el CI) | Crear `PORTFOLIO_TOKEN`. Sin él, el paso "Construir _site" falla con el mismo error. |
| `portfolio.json error`, o `history 0 commits` en repos que sí tienen commits tuyos | Falta permiso de lectura de contenido | Crear `PORTFOLIO_TOKEN`. |
| `workflowRun no (0)` en un repo que **sí** tiene ejecuciones de Actions recientes | No se puede leer el estado de CI | Crear `PORTFOLIO_TOKEN`. (Si el repo no usa Actions, `no (0)` es lo normal.) |
| `No se pudo consultar: HTTP 401` | Token inválido o vencido | Renovar o borrar `PORTFOLIO_TOKEN`. |

Para comparar, ejecuta el diagnóstico en local con tu token personal (ver
[Desarrollo local](#desarrollo-local)). Si las cifras coinciden, `github.token` alcanza.

**Pendiente:** cuando un repo fijado tenga CI, lanza de nuevo el diagnóstico y mira su línea.
`workflowRun sí (n)` confirma que `github.token` alcanza. `workflowRun no (0)` en un repo con
ejecuciones en su pestaña Actions significa que hay que crear `PORTFOLIO_TOKEN`.

### Crear `PORTFOLIO_TOKEN`
1. GitHub → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** →
   Generate new token.
2. **Token name:** `portfolio-build` · **Resource owner:** tu usuario.
3. **Expiration:** como máximo **un año** (GitHub no deja más). Anota la fecha.
4. **Repository access:** **Public repositories (read-only)**. Sin permisos adicionales: lo
   público basta y así el token nunca ve repos privados.
5. Genera y copia el token. Luego, en este repo: Settings → Secrets and variables → Actions →
   pestaña **Secrets** → New repository secret → nombre `PORTFOLIO_TOKEN`.
6. **Recordatorio de renovación:** pon un recordatorio en tu calendario una semana antes del
   vencimiento (GitHub también avisa por correo). Al vencer, el build falla con
   `HTTP 401: Bad credentials` y el sitio deja de actualizarse, pero el publicado sigue en
   línea. Para renovar: Regenerate token en la misma página y reemplaza el valor del secret.

## CV
La plantilla vive en `cv/` (`cv.html`, `cv.css`, `cv-a4.css`, `cv.js`) y **no se publica**.
Al sitio solo llegan los PDF `assets/cv/Juan-Jose-Oviedo-CV-EN.pdf` y `-ES.pdf`, que el workflow
genera en cada build con `cv.mode: "auto"`. Los datos reales **nunca están en el repo**:

| Dónde | Archivo / secret | Contenido |
|---|---|---|
| Repo | `cv/cv.example.json` | Datos **ficticios** con el mismo esquema: plantilla y pruebas. |
| Tu equipo | `cv/cv.local.json` | Tus datos reales. Está en `.gitignore`; guarda un respaldo fuera del repo. |
| GitHub | secret `CV_DATA` | El mismo JSON, **minificado en una sola línea**. |

El esquema lo define `scripts/cv_schema.py`: 1–4 proyectos con exactamente 2 viñetas por idioma,
textos `en`/`es`, años de 4 dígitos o `[TODO …]`, URLs `https`, `"paper": "Letter"` o `"A4"`.
Sus errores nombran solo la ruta del campo (`projects[1].bullets.es`), nunca el valor, porque
los logs de Actions de este repo son públicos.

### Crear o actualizar el secret `CV_DATA`
1. Valida y copia tu JSON minificado al portapapeles. El comando no contiene tus datos y la
   salida va directo al portapapeles, así que nada queda en la pantalla ni en el historial de
   PowerShell:
   ```powershell
   .venv\Scripts\python scripts\cv_schema.py cv\cv.local.json --minify | Set-Clipboard
   ```
   Si el archivo no pasa la validación, no copia nada y lista las rutas que fallan.
2. GitHub → Settings → Secrets and variables → Actions → pestaña **Secrets** →
   New repository secret (o editar `CV_DATA`) → nombre `CV_DATA` → pega (Ctrl+V) → Add secret.
   Es una sola línea: los acentos van escapados (`é` en vez de `é`), así que no hay problemas de codificación.
3. Vacía el portapapeles: `Set-Clipboard -Value ' '`. Si usas el historial del portapapeles de
   Windows (Win+V), borra también esa entrada.
4. Ejecuta el workflow (Actions → Deploy → Run workflow) o espera al build diario.

Alternativa sin portapapeles, si tienes `gh` autenticado:
`.venv\Scripts\python scripts\cv_schema.py cv\cv.local.json --minify | gh secret set CV_DATA`

### Ver y probar en local
```powershell
# Ver la plantilla (usa cv\cv.local.json; si no existe, cv\cv.example.json y lo indica en la barra)
.venv\Scripts\python -m http.server            # → http://localhost:8000/cv/cv.html  (?lang=es)

# Generar los PDF como en el workflow (requiere requirements-cv.txt + playwright install chromium)
.venv\Scripts\python scripts\render_cv.py --out .screenshots\cv
.venv\Scripts\python scripts\dev\check_cv_pdf.py .screenshots\cv    # una página, orden, fuentes, enlaces
```
`render_cv.py` valida los datos, copia la plantilla y los datos a una carpeta temporal fuera del
repo, exige una página sin errores de consola ni de CSP y solo entonces escribe los PDF. Por
defecto escribe en `_site/assets/cv/`. `site/assets/cv/` nunca se copia al sitio, así que un PDF
local no se publica por error. Lo que se escriba como `[TODO …]` se resalta en pantalla (no en el
PDF). `check_cv_pdf.py --show` imprime el texto extraído: úsalo solo en tu equipo.

## Desarrollo local
Windows, PowerShell, Python 3.12 en `.venv`:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt

# Pruebas (sin red; usan la grabación tests/fixtures/github_api.json)
.venv\Scripts\python -m pytest

# Build con la grabación y servidor local → http://localhost:8000  (?lang=es para español)
.venv\Scripts\python scripts\build_data.py --fixture tests\fixtures\github_api.json
.venv\Scripts\python -m http.server -d _site

# Diagnóstico con tu token personal (fine-grained, solo lectura)
$env:GH_RECORD_TOKEN = "<tu token>"       # no lo guardes en archivos
# site_config.local.json = copia de tu SITE_CONFIG (*.local.json está en .gitignore)
.venv\Scripts\python scripts\build_data.py --probe --config site_config.local.json

# Volver a grabar la API real (revisa el resumen antes de reemplazar el fixture)
.venv\Scripts\python scripts\build_data.py --record tests\fixtures\github_api.json
```

`--record` comprueba antes de escribir que la grabación no contenga el token ni repos privados.
Solo guarda los cuerpos de las respuestas.

Para las capturas comparadas con el mockup (opcional): instala `requirements-dev.txt` y
`python -m playwright install chromium`, construye con
`--data tests\fixtures\data.mockup.json` y ejecuta `scripts\dev\screenshots.py`.

Auditoría en navegador (opcional, mismos requisitos): `.venv\Scripts\python scripts\dev\audit.py`.
Construye tres variantes desde la grabación (normal, con CI y con HTML malicioso en los datos)
y comprueba en 1440/768/390 px y EN/ES:
- peticiones solo al mismo origen y cero violaciones de CSP;
- nombres de clase/ID del DOM final;
- contraste AA, foco visible con Tab, movimiento reducido;
- versión sin JS y escape de los datos.

`tests/test_site_static.py` (parte de `pytest`, también en CI) vigila sin navegador las reglas
de `CLAUDE.md`: CSP exacta, nada en línea, cero terceros, palabras prohibidas y traducciones
completas.

Dependabot (`.github/dependabot.yml`) propone cada lunes las actualizaciones de las GitHub
Actions.

## Documentación
- `CLAUDE.md`: reglas del proyecto.
- `docs/decisions.md`: decisiones y su porqué.
- `docs/design/`: mockups aprobados (fuente de verdad del diseño).

## Licencia
MIT: ver `LICENSE`. IBM Plex se distribuye bajo la SIL Open Font License
(`site/assets/fonts/OFL.txt`).
