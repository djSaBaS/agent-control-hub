# Cuotas opcionales del widget

La vista previa de Windows muestra las cuatro plataformas. En otras configuraciones,
habilita las fuentes opcionales en la sección `platforms`. No guardes allí tokens, y no subas a GitHub informes
de facturación ni respuestas reales de las herramientas.

- **Gemini / Antigravity**: añade `"antigravity": {"enabled": true}`. Requiere
  [Antigravity CLI 1.5.22 o posterior](https://antigravity.google/docs/cli/commands/usage/)
  y una sesión Google ya iniciada. Prueba primero `agy usage --json` en tu
  terminal. El servicio consulta la cuota como máximo cada 5 minutos por
  instancia; no consulta en cada refresco del widget. Solo presenta los grupos
  Gemini 5 h y semanal reconocidos; omite ventanas deshabilitadas o desconocidas.
  Instalar solo Antigravity IDE no basta: el lanzador necesita acceder a la CLI.
  Si el comando funciona en PowerShell pero el widget no encuentra la CLI,
  localiza el ejecutable nativo con `(Get-Command agy -CommandType Application).Source`
  y guarda la ruta absoluta del `agy.exe` en
  `platforms.antigravity.antigravity_cli_path` (escapa las barras inversas en JSON).
  Tras cambiar la configuración, cierra y vuelve a abrir el widget.
- **Copilot**: añade `"copilot": {"enabled": true, "copilot_usage_file":
  "RUTA_ABSOLUTA_AL_INFORME.json"}`. Solo se muestra el consumo del mes actual
  del [informe oficial de créditos del usuario](https://docs.github.com/en/rest/billing/usage#get-billing-ai-credit-usage-report-for-a-user)
  cuando el informe identifica año y mes. El servicio no solicita ni lee un
  token de GitHub: actualiza el archivo con tu cliente autorizado. Sin informe
  válido no se muestra saldo. El porcentaje de mensajes de Copilot Free que
  aparece en el IDE no se obtiene de ese informe. Mientras no haya una fuente
  oficial de saldo integrada, consúltalo desde el icono de Copilot del IDE.

El indicador de cuota es **rojo** si alguna de las ventanas conocidas está
agotada, **verde** cuando hay cuota disponible en todas las ventanas conocidas y
**gris** si no hay datos vigentes. El estado de la tarea se muestra por separado
como texto. Un saldo positivo inferior al 1 % no se confunde con un 0 %.

No se usan estos lectores para enviar avisos desde ChatGPT ni para iniciar
acciones en otras aplicaciones.
