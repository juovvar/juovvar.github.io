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
