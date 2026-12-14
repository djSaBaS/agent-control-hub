# Cuotas opcionales del widget

Estas fuentes están desactivadas salvo que las habilites en la sección `platforms`
de tu configuración local. No guardes allí tokens, y no subas a GitHub informes
de facturación ni respuestas reales de las herramientas.

- **Gemini / Antigravity**: añade `"antigravity": {"enabled": true}`. Requiere
  [Antigravity CLI 1.5.22 o posterior](https://antigravity.google/docs/cli/commands/usage/)
  y una sesión Google ya iniciada. Prueba primero `agy usage --json` en tu
  terminal. El servicio consulta la cuota como máximo cada 5 minutos por
  instancia; no consulta en cada refresco del widget. Solo presenta los grupos
  Gemini 5 h y semanal reconocidos; omite ventanas deshabilitadas o desconocidas.
- **Copilot**: añade `"copilot": {"enabled": true, "copilot_usage_file":
  "RUTA_ABSOLUTA_AL_INFORME.json"}`. Solo se muestra el consumo del mes actual
  del [informe oficial de créditos del usuario](https://docs.github.com/en/rest/billing/usage#get-billing-ai-credit-usage-report-for-a-user)
  cuando el informe identifica año y mes. El servicio no solicita ni lee un
  token de GitHub: actualiza el archivo con tu cliente autorizado. Sin informe
  válido aparece «Cuota no disponible». No se inventa el saldo restante.

No se usan estos lectores para enviar avisos desde ChatGPT ni para iniciar
acciones en otras aplicaciones.
