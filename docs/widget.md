# Widget de escritorio

Panel de escritorio Tkinter sin dependencias gráficas adicionales. La apariencia
Fluent usa un fondo oscuro y separa apertura, actividad y cuota restante.

Para macOS, sigue la [guía de Terminal](widget-macos.md). No uses PowerShell ni
el lanzador `.pyw` allí.

## Windows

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

## Usar el panel

- **Una línea** si no se detecta ninguna de las aplicaciones y la comprobación
  de procesos es válida. El control **+** abre el resumen sin desarrollar los
  detalles. Si vuelve a detectarse una aplicación, el panel muestra las tarjetas.
- **Resumen** con nombre, estado en español y cuota disponible. Cada barra es
  el porcentaje restante: verde >50 %, amarillo >20 %, naranja >0 % y rojo a
  0 %. Los porcentajes se alinean a la derecha y el reinicio de una cuota
  agotada tiene su propia línea. Sin una lectura vigente no se dibuja barra.
  Si el proveedor identifica la ventana de 5 horas, verás «5 h»; si no informa
  de la duración, se muestra «Ventana».
- **Detalle** con el control **+** de cada tarjeta o **Ver detalles** para todas.
  Incluye los datos disponibles, hasta tres eventos distintos y **Ver resultado**
  para leer todo el resultado conservado en el snapshot. No abre enlaces ni
  ejecuta contenido. Ese snapshot puede contener un resultado ya abreviado por
  el proveedor; el widget no recupera la conversación original.

La bolita solo muestra presencia local: **verde** si Windows detecta el proceso,
**gris** si no lo detecta y **hueca** si no pudo comprobarlo. Copilot como
extensión de un IDE, Hermes en WSL u otros procesos sin nombre identificable
pueden no detectarse. La actividad y el color de la cuota son independientes.

Pulsa o arrastra desde la cabecera para plegar o mover el panel. En Windows
puedes arrastrarlo a otro monitor; al soltarlo se encaja en el área útil de esa
pantalla. Si desconectas un monitor y el widget deja de verse, vuélvelo a abrir
para que ajuste la posición guardada. El tirador
inferior derecho ajusta el ancho y la altura máxima de la lista; usa la rueda,
Av Pág o Re Pág si hay desplazamiento. **Fijado/Fijar** cambia «Siempre visible».
Clic derecho cierra el widget. Tab y Enter permiten recorrer y activar botones,
y Esc pliega el panel. La geometría y el estado de fijación se recuerdan en
`%LOCALAPPDATA%/AgentControlHub/widget-ui.json`, sin guardar datos de agentes.

El engranaje permite elegir agentes visibles y desactivar la animación.
Un aviso nuevo cambia el color del icono y, si está activada la animación, pulsa
dos veces sin bloquear el widget. La actualización normal solo modifica las
cifras o textos que cambian; no vuelve a abrir el panel ni pliega los detalles.
La tarjeta conserva un texto específico y las
aplicaciones cerradas quedan en pequeño, sin barra. Consulta [qué métricas y
avisos admite cada integración](widget-metrics.md).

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
