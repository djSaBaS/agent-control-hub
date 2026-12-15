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

## Cuota, resultado y log

- La cuota disponible y el contexto ocupado son barras independientes. El reinicio
  se muestra junto a su ventana; la hora de actualización está en su tooltip.
- En **Ver detalles**, una tarea activa muestra el primer párrafo del último avance
  comunicado (hasta 118 caracteres), o «En curso» si todavía no lo hay. Una parada muestra
  resumen y pendiente. Las filas se adaptan al ancho de cada tarjeta sin recortar
  las líneas del resumen. **Ver resultado** abre la última respuesta final de Codex
  que la fuente haya publicado, con Markdown básico y copia por acción explícita.
  El texto local se sanea y se limita a 16.000 caracteres. Si solo hay un resumen,
  el lector lo indica en vez de llamarlo respuesta completa.
- **Último log** separa la actividad cronológica de las herramientas del resultado.
  Incluye código de salida, modelo, ruta local y tokens de la última petición
  solo cuando se conocen. No guarda argumentos en bruto, razonamiento ni stderr.
  No confunde tokens de la última petición con el total de todo el turno.
- La captura ampliada se escribe en la carpeta temporal privada del widget y
  se borra al salir normalmente. No se envía al visor web ni al dispositivo USB.
  **Ajustes** indica la versión que se está ejecutando. Cierra instancias antiguas
  antes de probar otro ZIP; el lanzador usa el código de su propia carpeta.
  Desde la raíz, también puedes comprobarla en PowerShell:
  `& .\service\.venv-widget\Scripts\python.exe .\scripts\run-widget.pyw --version`.
  La casilla de Claude o Qwen no instala su CLI ni activa su línea de estado.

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

## Cursor

En **⚙ → Proveedores opcionales**, activa Cursor si lo utilizas.
El widget detecta `cursor.exe` en Windows, pero no puede leer la cuota personal
desde una fuente local verificada. En macOS la presencia queda sin comprobar.

No se abren paneles web ni se leen cookies, perfiles de navegador,
credenciales o claves API. El modo demo no lee métricas ni preferencias reales.
