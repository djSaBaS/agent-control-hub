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

El servicio de Codex y Hermes arranca en segundo plano, sin terminal ni visor web. Al cerrar el widget con clic derecho, se detiene el servicio de esa instancia y se elimina su archivo temporal. No hace falta activar el entorno ni cambiar la política de PowerShell.

Clic: ampliar o contraer. Arrastrar: mover. Clic derecho: cerrar.

## Diagnóstico o servicio existente

Si el servicio se detiene, se muestra un aviso sin volcar datos de sesiones. Para diagnosticarlo desde la raíz:

```powershell
.\service\.venv-widget\Scripts\python.exe -m agent_control_hub.main --config .\service\config.codex-preview.json --once | Out-Null
```

Si ya tienes un servicio generando una captura, abre solo el widget, sin crear otro servicio, indicando el archivo:

```powershell
.\service\.venv-widget\Scripts\python.exe -m agent_control_hub.widget --snapshot 'C:\ruta\snapshot.json'
```

| Síntoma | Revisar |
| --- | --- |
| Sin datos | Espera la primera captura o comprueba la ruta con `--snapshot`. |
| Datos antiguos | Comprueba que el servicio sigue actualizando el archivo. |
