# Agent Control Hub en macOS

Esta vista previa abre el panel Tkinter y mantiene el servicio local en segundo plano
mientras el panel está abierto. Es una instalación desde código, **no un instalador
`.dmg` ni una app firmada**. No requiere M5Stack, WAMP ni servidor web. El recorrido
está preparado, pero todavía no se ha verificado en un Mac físico.

## 1. Instalar Python y localizar el proyecto

1. Descarga [Python 3.11 o posterior desde python.org](https://www.python.org/downloads/macos/).
   El instalador **macOS 64-bit universal2** está preparado para Intel y Apple Silicon
   y trae [Tcl/Tk](https://www.python.org/download/mac/tcltk/). Si ya tienes un Python
   adecuado con Tk, no necesitas instalar otro.
2. Descarga el ZIP de la misma revisión de este README o clona esa revisión y abre
   **Terminal** en la carpeta raíz. Debes ver `scripts` y `service`. Si tienes dudas
   sobre el chip del Mac, `uname -m` devuelve `arm64` para Apple Silicon o `x86_64`
   para Intel cuando Terminal se ejecuta de forma nativa.
3. Comprueba Python y Tk. El segundo comando debe abrir una pequeña ventana de prueba;
   ciérrala antes de seguir.

```bash
python3 --version
python3 -m tkinter
```

Si `python3` apunta a una versión del sistema sin Tk, abre una Terminal nueva tras
instalar Python de python.org y comprueba la ruta con `command -v python3`.

## 2. Ver el widget sin cuentas (demo)

Desde la carpeta raíz del proyecto:

```bash
python3 -m venv service/.venv-widget
service/.venv-widget/bin/python -m pip install -e ./service
service/.venv-widget/bin/python scripts/run-widget.py --demo
```

El [lanzador de Terminal](../scripts/run-widget.py) usa las dependencias de
[`service/pyproject.toml`](../service/pyproject.toml). La demo arranca con datos
simulados: no lee cuentas reales, no consulta proveedores y no abre el puerto
serie. Normalmente basta con cerrar el panel mediante **⌘W** para que se detenga
su servicio. Si no tiene el foco, haz clic en la cabecera; también puedes cerrar
con clic secundario.

## 3. Monitorizar datos reales

Los conectores se configuran en [`service/config.codex-preview.json`](../service/config.codex-preview.json).
A pesar del nombre del archivo, es el perfil de vista previa de los cuatro agentes.

```bash
service/.venv-widget/bin/python scripts/run-widget.py
```

| Plataforma | Qué instalar o comprobar |
| --- | --- |
| **Codex** | [Instala Codex CLI](https://developers.openai.com/codex/cli/) e inicia sesión si quieres verificar el conector en vivo. El lector local consulta la ubicación habitual de Codex en tu perfil. No copies credenciales al proyecto. |
| **Gemini · Antigravity** | [Instala Antigravity CLI](https://antigravity.google/docs/cli/getting-started?app=antigravity) (macOS 13 o posterior según Google; Apple Silicon e Intel). Inicia sesión con Google y comprueba `agy --version` (1.5.22 o posterior) y `agy usage --json`. Si `agy` está en `~/.local/bin` pero la Terminal no lo encuentra, usa `export PATH="$HOME/.local/bin:$PATH"` en la misma Terminal antes de lanzar el widget. |
| **GitHub Copilot** | Instala [Copilot CLI](https://docs.github.com/es/copilot/how-tos/copilot-cli/set-up-copilot-cli/install-copilot-cli), eligiendo el instalador o binario de tu arquitectura en las [versiones oficiales](https://github.com/github/copilot-cli/releases), o usa la opción Homebrew de su guía. Ejecuta `copilot login` con tu cuenta. Instala el extra del widget en ese mismo entorno: `service/.venv-widget/bin/python -m pip install -e './service[copilot]'`. Si vienes del SDK 1.x, crea un entorno virtual nuevo. La app o extensión de escritorio por sí sola no entrega cuota al widget. |
| **Hermes Agent** | Si lo usas, sigue la [instalación oficial](https://hermesagent.com/docs/getting-started/installation). El widget muestra la actividad cuando su base local es accesible. La cuota depende del proveedor y todavía no se importa para Nous; comprueba `/usage` dentro de Hermes. |

En macOS aún no hay detección nativa de aplicaciones ni notificaciones de Windows.
Por eso la presencia sale **sin comprobar** y el reposo automático de una línea
no se activa por ausencia de procesos. Puedes plegar el panel manualmente. El
ajuste entre varios monitores de Windows no sustituye una prueba con Aqua y
monitores externos en macOS.

## 4. Configuración personal y diagnóstico

Para conservar tu perfil al descargar otro ZIP, crea una copia local **sin
sobrescribir una existente**:

```bash
dir="$HOME/Library/Application Support/AgentControlHub"
mkdir -p "$dir"
test -e "$dir/widget.local.json" || cp service/config.codex-preview.json "$dir/widget.local.json"
```

Edita la copia con tu editor. No pongas claves ni tokens en el JSON. La posición,
tamaño y modo fijado se guardan por separado en `widget-ui.json` en la misma carpeta.

Si la demo funciona pero el modo real no, prueba primero cada CLI en la misma
Terminal. Después, para comprobar el servicio sin que vuelque conversaciones:

```bash
cfg="$HOME/Library/Application Support/AgentControlHub/widget.local.json"
test -f "$cfg" || cfg=service/config.codex-preview.json
service/.venv-widget/bin/python -m agent_control_hub.main --config "$cfg" --once --quiet
```

- **No aparece ventana:** vuelve a comprobar `python3 -m tkinter` y la carpeta de
  trabajo; una nueva carpeta ZIP requiere reinstalar el servicio en su entorno.
- **No aparece cuota:** primero verifica la [fuente concreta](widget-quotas.md).
  Un plan sin dato legible no significa saldo cero. No compartas la salida JSON
  completa de los proveedores.
- **Para validar en un Mac:** comprobar demo, arranque con cuentas reales,
  cierre y ausencia de un proceso hijo, fijado, arrastre y escalado. Repetir
  en Intel y Apple Silicon si se quiere declarar soporte de ambos.

## Opcional: conectar un M5Stack

El widget no necesita puerto serie. Para probar el servicio con un dispositivo
físico, conecta un cable USB de datos, identifica qué puerto aparece al conectar
la placa y utiliza su nombre en lugar del ejemplo:

```bash
ls /dev/cu.*
service/.venv-widget/bin/agent-control --config service/config.codex-preview.json --port /dev/cu.usbmodemXXXX
```

Compara los puertos con la placa conectada y desconectada. Si no aparece uno nuevo,
consulta la [compatibilidad de hardware](hardware-compatibility.md); no instales
un controlador sin identificar primero el modelo y su interfaz USB. La detección
y transferencia con M5Stack en macOS siguen pendientes de prueba física.
