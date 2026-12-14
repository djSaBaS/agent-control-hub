# Cuotas opcionales del widget

La vista previa muestra las cuatro plataformas. En [macOS](widget-macos.md) las CLI se instalan para Terminal. Abrir la aplicación
de escritorio no equivale a disponer de una CLI autenticada para consultar la cuota.

- **Gemini / Antigravity**: usa [Antigravity CLI 1.5.22 o posterior](https://antigravity.google/docs/cli/commands/usage/)
  con la misma cuenta Google. El widget busca `%LOCALAPPDATA%/agy/bin/agy.exe`
  y después el ejecutable en PATH. En macOS comprueba que Terminal encuentra `agy` (normalmente en `~/.local/bin`). Si se instaló en otro lugar, configura
  `platforms.antigravity.antigravity_cli_path` con su ruta absoluta. Verifica
  con `agy usage --json` en la CLI. Solo se leen las ventanas Gemini de 5 h
  y semanal. La instalación del IDE no incorpora necesariamente la CLI. Si una
  consulta falla, comprueba los detalles de la tarjeta. El widget reintenta tras
  45 segundos, luego 2 minutos y después cada 5 minutos. Durante un máximo de
  10 minutos desde la última lectura válida, muestra ese dato marcado como antiguo
  sin dibujar una barra vigente ni anunciar un reinicio.
- **Hermes**: este widget lee actividad, modelo y proveedor, no un saldo único.
  La cuota depende del proveedor de la sesión. Consulta `/usage` dentro de
  Hermes si ofrece límites de cuenta o créditos de Nous. La
  [CLI JSON pública](https://hermesagent.com/docs/reference/cli-commands#hermes-usage)
  no admite Nous; el soporte de solo lectura está [pendiente en Hermes](https://github.com/NousResearch/hermes-agent/issues/134613).
  El widget no se conecta a un gateway con permisos amplios solo para esta cifra
  y no lee credenciales ni convierte tokens de una conversación en cuota mensual.
- **GitHub Copilot**: la bolita reconoce la app de escritorio y la CLI.
  Para leer el saldo mensual de Chat instala el extra opcional
  (`python -m pip install -e ".[copilot]"` desde `service`)
  y abre sesión en la [CLI oficial de GitHub Copilot](https://docs.github.com/en/copilot/how-tos/copilot-cli/install-copilot-cli)
  con la misma cuenta que usa la app. El extra instala Microsoft Copilot SDK
  2.x (protocolo 4, comprobado con CLI 1.0.125). Usa un entorno virtual nuevo
  si venías del ZIP con `github-copilot-sdk`: ambos paquetes comparten el
  módulo `copilot`. El inicio de sesión de la CLI se conserva. Usa el comando `copilot` y luego `/login`
  si lo solicita. El widget solo consulta
  [`account.getQuota`](https://docs.github.com/en/copilot/how-tos/copilot-sdk/features/usage-and-billing#account-quota-and-premium-interactions)
  por stdio; no crea sesiones de agente, no envía prompts, no instala la CLI
  y no lee tokens de la aplicación de escritorio. Las consultas se limitan a una
  cada cinco minutos y se muestra «no disponible» si el SDK no devuelve una
  cuota de Chat válida. Otros planes o tipos de cuota no se mezclan con Chat.
- **Informe de Copilot (alternativo)**: `platforms.copilot.copilot_usage_file`
  puede apuntar al [informe de créditos del usuario](https://docs.github.com/en/rest/billing/usage#get-billing-ai-credit-usage-report-for-a-user)
  del mes actual. Muestra consumo, no saldo restante. No lo subas a GitHub.

La cuota en rojo añade la fecha y hora de reinicio en amarillo, sin desplegar
el widget, si la fuente la confirma. Si hay varias ventanas agotadas, muestra
la última fecha necesaria para recuperar la disponibilidad. Una hora desconocida
o caducada no se sustituye por una estimación.
