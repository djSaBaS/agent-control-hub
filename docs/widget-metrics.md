# Alertas y métricas del widget

En **⚙ Aplicaciones y avisos** puedes ocultar agentes y desactivar los dos pulsos
del logo. Los agentes cuyo proceso está cerrado quedan en pequeño y sin barras.
Los avisos de cuota agotada permanecen visibles aunque la aplicación se cierre,
mientras la fuente siga devolviendo una lectura vigente.

- **Rojo:** una ventana de cuota publicada por el proveedor ha llegado a cero.
  Si informa una hora de reinicio, aparece junto al aviso.
- **Amarillo:** solo Hermes sugiere `/compress` o `/new` al llegar al 80 % de
  contexto cuando no hay un porcentaje de cuota vigente. Si no hay tampoco
  una cifra de contexto reciente, no hay aviso. Compactar no recupera cuota.
  Los demás agentes pueden mostrar contexto en el detalle, sin sugerir comandos.
- **Sin dato:** no se completa con estimaciones de coste ni con tokens acumulados.
  El porcentaje de contexto de Codex, donde esté disponible, se etiqueta como estimado.

## Claude Code y Qwen Code (opcional)

Marcar la casilla solo muestra la tarjeta: no activa la recogida de datos.
Mientras no haya una lectura reciente aparece «Sin lectura local».
Para recibir métricas, conecta la línea de estado oficial del CLI una vez.
El widget recibe el JSON que el propio CLI envía a su línea de estado. No modifica
otros programas, no lee archivos de sesión o credenciales y solo guarda las cifras
necesarias en una carpeta local. La integración es voluntaria y **reemplaza el
comando de línea de estado elegido**: haz una copia si ya tienes uno. Usar una ruta
absoluta al Python del widget evita depender del PATH personal.

En Windows, instala el widget según [la guía de instalación](widget.md#windows).
Sustituye `C:/dev/widget agent` por la carpeta donde instalaste el widget.
Estos ejemplos ya incluyen las comillas que necesita una ruta con espacios.
Añade solo el bloque correspondiente, sin sustituir el resto del archivo.

Para [Claude Code](https://code.claude.com/docs/en/statusline), incorpora en
`~/.claude/settings.json`:

```json
{
  "statusLine": {
    "type": "command",
    "command": "\"C:/dev/widget agent/service/.venv-widget/Scripts/python.exe\" -m agent_control_hub.widget_statusline claude"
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
      "command": "\"C:/dev/widget agent/service/.venv-widget/Scripts/python.exe\" -m agent_control_hub.widget_statusline qwen-code"
    }
  }
}
```

En macOS, usa la ruta absoluta equivalente a
`service/.venv-widget/bin/python`. Reinicia el CLI que hayas configurado y usa
una sesión normal. El widget no abre el CLI ni envía consultas al modelo. El
puente acepta como máximo 256 KiB por actualización y caduca a los tres minutos;
las ventanas de cuota caducan también al llegar a su propio reinicio. Si la
tarjeta sigue sin datos, comprueba que la propia línea de estado muestre
«Agent Control Hub» y que aparezca `claude.json` o `qwen-code.json` en la carpeta
`widget-metrics` bajo `%LOCALAPPDATA%/AgentControlHub` (Windows) o
`~/Library/Application Support/AgentControlHub` (macOS). No hace falta compartir
el JSON ni el historial para verificar que existe.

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

- **Cursor** detecta `cursor.exe` en Windows. No hay una fuente de cuota
  personal local verificada; en macOS tampoco se comprueba presencia.
- **Runway** no tiene una fuente de créditos locales verificada. La tarjeta
  informa de ello y no muestra un saldo. Si configuraste
  `RUNWAYML_API_SECRET` solo para el widget, ya no hace falta mantenerla.

No se abren paneles web ni se leen cookies, perfiles de navegador,
credenciales o claves API. El modo demo no lee métricas ni preferencias reales.
