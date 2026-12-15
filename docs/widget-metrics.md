# Alertas y métricas del widget

En **⚙ Aplicaciones y avisos** puedes ocultar agentes y desactivar los dos pulsos
del logo. Los agentes cuyo proceso está cerrado quedan en pequeño y sin barras.
Los avisos de cuota agotada permanecen visibles aunque la aplicación se cierre,
mientras la fuente siga devolviendo una lectura vigente.

- **Rojo:** una ventana de cuota publicada por el proveedor ha llegado a cero.
  Si informa una hora de reinicio, aparece junto al aviso.
- **Amarillo:** el contexto de la conversación está al 80 % o más. El texto recomienda
  el comando de esa aplicación, sin ejecutarlo: Hermes `/compress` o `/new`; Claude
  Code `/compact` o `/clear`. Compactar no restablece una cuota de cuenta.
- **Sin dato:** no se completa con estimaciones de coste ni con tokens acumulados.
  El porcentaje de contexto de Codex, donde esté disponible, se etiqueta como estimado.

## Claude Code y Qwen Code (opcional)

El widget recibe el JSON que el propio CLI envía a su línea de estado. No modifica
otros programas, no lee archivos de sesión o credenciales y solo guarda las cifras
necesarias en una carpeta local. La integración es voluntaria y **reemplaza el
comando de línea de estado elegido**: haz una copia si ya tienes uno. Usar una ruta
absoluta al Python del widget evita depender del PATH personal.

En Windows, instala el widget según [la guía de instalación](widget.md#windows).
Ejemplos con una carpeta sin espacios para simplificar el comando; reemplaza la ruta
por la tuya. Si hay espacios, entrecomilla toda la ruta del ejecutable en el comando
(escapa las comillas como `\"` en el JSON). No sustituyas el resto del archivo.

Para [Claude Code](https://code.claude.com/docs/en/statusline), incorpora en
`~/.claude/settings.json`:

```json
{
  "statusLine": {
    "type": "command",
    "command": "C:/dev/agent-control-hub/service/.venv-widget/Scripts/python.exe -m agent_control_hub.widget_statusline claude"
  }
}
```

Para [Qwen Code](https://qwenlm.github.io/qwen-code-docs/en/users/features/status-line/),
incorpora en `~/.qwen/settings.json`:

```json
{
  "ui": {
    "statusLine": {
      "type": "command",
      "command": "C:/dev/agent-control-hub/service/.venv-widget/Scripts/python.exe -m agent_control_hub.widget_statusline qwen-code"
    }
  }
}
```

En macOS, usa la ruta absoluta equivalente a
`service/.venv-widget/bin/python`. Reinicia el CLI que hayas configurado y usa
una sesión normal. El widget no abre el CLI ni envía consultas al modelo. El
puente acepta como máximo 256 KiB por actualización y caduca a los tres minutos;
las ventanas de cuota caducan también al llegar a su propio reinicio.

| Superficie | Fuente | Datos |
| --- | --- | --- |
| Claude Code | Línea de estado | Contexto; coste equivalente de sesión (no factura); ventanas de 5 horas y semanal solo si aparecen en la fuente. |
| Qwen Code | Línea de estado | Contexto y tokens de sesión si la versión los publica; no cuota web. |
| Hermes | Pegado local de `/usage` | Contexto actual solo si aparece; no cuota de Nous. |
| Qwen Chat web | Sin fuente conectada | No se lee el navegador ni su sesión. Es independiente de Qwen Code. |

## Hermes

Por ahora la importación es manual, no un monitor continuo. En Windows, copia la
salida de `/usage` de Hermes y, desde la raíz del proyecto, ejecuta:

```powershell
Get-Clipboard -Raw | .\service\.venv-widget\Scripts\python.exe -m agent_control_hub.widget_statusline hermes
```

Solo se guarda la cifra de `Current context`, nunca el texto copiado. Si la línea
no está (por ejemplo justo después de compactar), se elimina la lectura previa.
Haz la importación solo con la salida que elegiste copiar. El widget no instala
complementos, no consulta saldos por endpoints privados ni usa cookies.

## Cursor y Runway

En **⚙ → Proveedores opcionales**, activa solo los que utilices.

- **Cursor** detecta `cursor.exe` en Windows. En el detalle, **Abrir panel** lleva
  al [panel oficial de Cursor](https://cursor.com/dashboard). En macOS la
  presencia queda sin comprobar mientras no haya detección nativa. No lee la
  cuota de la cuenta personal ni pide una clave de administración de equipo.
- **Runway API** consulta el saldo de la organización API, no los créditos de la
  suscripción web. Configura `RUNWAYML_API_SECRET` en el entorno local desde el
  que arrancas el widget, usando tu gestor de secretos o el entorno de tu
  terminal. No pegues la clave en el chat, en estos archivos ni en el repositorio.
  Vuelve a abrir el widget y activa **Runway API**. El modo demo no consulta la
  cuenta, y el proceso de monitorización de los demás agentes no recibe la clave.

Runway consulta únicamente [el saldo de la organización](https://docs.dev.runwayml.com/api/#get-organization-information)
aproximadamente cada cinco minutos y nunca genera vídeo ni compra créditos.
Si el saldo llega a cero, muestra un aviso rojo; si se pierde la lectura,
muestra el diagnóstico, no «0 créditos». Los créditos son un saldo absoluto,
no un porcentaje ni una ventana con reinicio. No hay entrada manual de saldo.
