# Changelog

## Unreleased

Vista previa del servicio: **0.2.0.dev6**. Sin publicación estable.

- Widget: al arrancar se muestra «Iniciando». Actividad usa un extracto del
  avance de Codex en lenguaje natural; los comandos y recibos técnicos no
  desplazan el resumen. El detalle técnico continúa en «Último log».

- Widget: las filas de detalle ajustan su altura al texto y al ancho disponible,
  sin cortar las líneas del resultado, la actividad ni el pendiente.

- Widget: al contraer todos los detalles, el scroll vuelve arriba al instante.
  La barra lateral no cambia el ancho de las tarjetas al aparecer o desaparecer.
- Widget: la tarjeta separa cuota y contexto de la tarea. Resultado y log tienen
  lectores independientes. La respuesta final de Codex queda en una captura
  temporal privada del lanzador, nunca en el snapshot web ni en USB.
- Widget: muestra la versión en Ajustes y carga el código del ZIP desde el que
  se abre, aunque el entorno Python tenga registrada otra copia.

- Widget: porcentajes alineados, reinicio de cuota en su propia línea y detalles
  que se actualizan sin reconstruir las filas. El icono solo pulsa por avisos nuevos.

- Widget: el aviso de compactación solo se genera para Hermes (contexto ≥ 80 %,
  sin cuota vigente). Los avisos de cuota agotada siguen siendo independientes.
- Widget: Claude Code y Qwen Code permanecen visibles aunque su línea de estado
  todavía no haya publicado métricas. La demo no usa métricas ni preferencias reales.
- Widget: Cursor detecta el proceso local en Windows sin claves API. Se retira
  Runway: no se dispone de una fuente local de créditos verificable.

- Widget: icono con dos pulsos opcionales, tarjetas compactas al cerrar
  la aplicación y selección local de agentes.
- Widget: exportación voluntaria desde la línea de estado oficial de Claude Code y Qwen Code,
  e importación local de `Current context` de Hermes; sin leer credenciales ni elevar consumo a cuota.

- Widget: arrastre entre monitores de Windows, lanzador de Terminal para macOS y guía de instalación, demo, cuotas y USB.

- Cuotas: Gemini conserva temporalmente la última lectura como antigua y reintenta fallos; Hermes distingue su proveedor y remite a /usage.

- Widget: rediseño Fluent en Tkinter, modo de una sola línea, cuotas con barras, detalles por agente y preferencias persistentes. Se conserva la monitorización de los proveedores.

- Widget: migra al SDK oficial de Copilot 2.x para conectar con CLI de protocolo 4 sin volver a iniciar sesión.

- Widget: hora de reinicio en amarillo, presencia de GitHub Copilot de escritorio, detección de la ruta oficial de Antigravity CLI y cuota de Chat opcional mediante el SDK de GitHub.

- Widget: conserva los cuatro paneles en cada ZIP, separa presencia de cuota y mantiene visible el diagnóstico si el servicio se detiene.

- Widget: colores por cuota real y diagnósticos de las fuentes Gemini y Copilot.

- Widget: integración opcional de la CLI oficial de Antigravity e importación local de créditos consumidos de Copilot.

- Actualizadas las dependencias de servicio y desarrollo y las acciones de CI; sin cambios en el comportamiento de la aplicación.
- Lanzador del widget de Windows sin consolas, con servicio en segundo plano y limpieza al cerrar.
- Widget de escritorio para Windows (`agent-control-widget`). Ver `docs/widget.md`.
- Especificación funcional ampliada del producto.
- GitHub Copilot añadido como plataforma independiente.
- Configuración validada para activar, monitorizar, mostrar y limitar plataformas.
- Separación entre plataformas monitorizadas y visibles en el dispositivo.
- Primer adaptador de detección de GitHub Copilot CLI.
- Objetivo de compilación para CoreS3, CoreS3 SE y CoreS3 Lite.
- Capa de entrada portable mediante botones o pantalla táctil.
- Documentación de compatibilidad entre Core2 y familia CoreS3.
- Instrucciones de repositorio para GitHub Copilot.
- Integración continua para Python 3.11, 3.12 y 3.13 con Ruff, MyPy, Pytest y cobertura.
- Compilación automatizada y artefactos para Core2 y CoreS3.
- CodeQL, pip-audit y revisión degradable de dependencias.
- Diagnósticos MyPy, JUnit, cobertura y logs de firmware conservados como artefactos.
- Adaptador local de Codex para tokens y límites reales desde archivos de sesión.
- Exportación atómica de `snapshot.json` y visor local compatible con WAMP.
- Sesión, proyecto, tarea y actividad reciente extraídos de JSONL y sanitizados.
- Máquina de estados real con detección de herramientas, finalización, errores y cuota agotada.
- Consumo separado entre acumulado del hilo, última petición, contexto estimado y cuota oficial.
- Lectura incremental de JSONL con detección de truncado o rotación y memoria acotada.
- Visor local reorganizado para priorizar estado, proyecto, tarea, resultados y actividad.
- Fixtures y pruebas para compatibilidad, sanitización, límite agotado y lectura incremental.
- Conversación, objetivo, actividad actual, último resultado y pendiente separados en el modelo de tarea.
- Envoltorios `codex_internal_context` y plantillas internas descartados antes de generar títulos visibles.
- Objetivos reales extraídos desde `<objective>`, `thread_goal_updated` y herramientas `create_goal`.
- Adaptador local de Hermes Agent mediante `state.db` en modo estrictamente de solo lectura.
- Sesión, título, modelo, proveedor, proyecto, tokens, costes y actividad reciente de Hermes normalizados.
- Estado de gateway, sesiones, mensajes, herramientas, llamadas API y trabajos cron visibles en el panel.
- Codex y Hermes habilitados conjuntamente en la vista local sin modificar el firmware.

## 0.1.0 - 2026-07-22

- Estructura inicial del proyecto.
- Servicio Python modular con adaptador simulado.
- Protocolo NDJSON 1.0.
- Firmware inicial para M5Stack Core2.
- Pantallas de resumen, agentes, configuración y alerta.
- Pruebas unitarias y workflows de CI.
