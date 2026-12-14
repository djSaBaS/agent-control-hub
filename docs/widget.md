# Widget de Windows

Ventana pequeña, siempre visible, que muestra el estado de los agentes.

## Abrir solo el widget

Desde la raíz del repositorio, prepara un entorno aislado con Python 3.11 o posterior y Tkinter. Basta con hacerlo la primera vez:

```powershell
python -m venv service\.venv-widget
.\service\.venv-widget\Scripts\python.exe -m pip install -e .\service
```

Para abrirlo, usa este comando o crea un acceso directo a `pythonw.exe` con `scripts\run-widget.pyw` como argumento:

```powershell
.\service\.venv-widget\Scripts\pythonw.exe .\scripts\run-widget.pyw
```

El servicio de Codex, Hermes, Gemini y Copilot arranca en segundo plano, sin terminal ni visor web. Al cerrar el widget con clic derecho, se detiene el servicio de esa instancia y se elimina su archivo temporal. No hace falta activar el entorno ni cambiar la política de PowerShell.

La bolita indica si el widget detecta el ejecutable de la aplicación en Windows:
**verde** si está abierto, **gris** si no se detecta y **hueca** si no se pudo
comprobar. No usa el historial para determinarlo ni cuenta los procesos que
el propio widget abre. Copilot como extensión del IDE, Hermes en WSL y otras
versiones sin ejecutable reconocible no se pueden detectar así. El color de
la línea de cuota es independiente.

Clic: ampliar o contraer. Arrastrar: mover. Clic derecho: cerrar.

## Conservar tu configuración entre ZIP

Los cuatro paneles están habilitados en el archivo de la vista previa. Si quieres
conservar una ruta personal de la CLI o del informe, copia el archivo de
configuración a tu perfil una sola vez (sin sobrescribir una copia existente):

```powershell
$dir = Join-Path $env:LOCALAPPDATA 'AgentControlHub'
New-Item -ItemType Directory -Force $dir | Out-Null
$cfg = Join-Path $dir 'widget.local.json'
if (-not (Test-Path $cfg)) { Copy-Item .\service\config.codex-preview.json $cfg }
notepad $cfg
```

El widget usa ese archivo si existe. No guardes credenciales ni informes en GitHub.

## Diagnóstico o servicio existente

Si el servicio se detiene, el widget mantiene la última captura, marca las
cuotas como no actualizadas y muestra el código de salida. Para diagnosticarlo
desde la raíz con el mismo archivo de configuración y sin imprimir sesiones:

```powershell
$cfg = Join-Path $env:LOCALAPPDATA 'AgentControlHub/widget.local.json'
if (-not (Test-Path $cfg)) { $cfg = '.\service\config.codex-preview.json' }
.\service\.venv-widget\Scripts\python.exe -m agent_control_hub.main --config $cfg --once --quiet
```

Si ya tienes un servicio generando una captura, abre solo el widget, sin crear otro servicio, indicando el archivo:

```powershell
.\service\.venv-widget\Scripts\python.exe -m agent_control_hub.widget --snapshot 'C:\ruta\snapshot.json'
```

| Síntoma | Revisar |
| --- | --- |
| Sin datos | Espera la primera captura o comprueba la ruta con `--snapshot`. |
| Datos antiguos | Comprueba que el servicio sigue actualizando el archivo. |
