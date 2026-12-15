# Agent Control Hub

Controlador físico y servicio local para supervisar agentes de inteligencia artificial desde dispositivos M5Stack.

## Instalar el widget

La vista previa de esta rama usa el servicio **0.2.0.dev5**. Es una versión de
desarrollo, no una release estable. Consulta los [cambios pendientes de publicar](CHANGELOG.md#unreleased).

| Sistema | Guía y arranque | Estado |
| --- | --- | --- |
| **Windows** | [Instalación](docs/widget.md#windows) · [Lanzador sin consola](scripts/run-widget.pyw) | Vista previa disponible; el arrastre usa ahora el escritorio de varios monitores. |
| **macOS** | [Guía paso a paso](docs/widget-macos.md) · [Lanzador para Terminal](scripts/run-widget.py) | Vista previa desde código con Python/Tk; validación en un Mac físico pendiente. |

Archivos y requisitos: [Python con Tk para macOS](https://www.python.org/downloads/macos/),
[dependencias del servicio](service/pyproject.toml) y
[configuración de la vista previa](service/config.codex-preview.json).

Para probar el panel no hacen falta **M5Stack, WAMP ni credenciales**: usa el modo demo. Para datos reales, instala solo los proveedores que uses según la [guía de cuotas](docs/widget-quotas.md). El hardware se configura por separado.

![Concepto de interfaz](docs/assets/interface-concept.png)

## Objetivo

Agent Control Hub reúne en una sola pantalla el estado de plataformas como Codex, GitHub Copilot, Hermes, OpenClaw, Qwen Code y otros agentes locales o remotos. El dispositivo muestra actividad, consumo, costes, límites y alertas sin obligar al usuario a mantener abierto un panel adicional.

También permitirá lanzar revisiones preconfiguradas sobre proyectos autorizados, por ejemplo:

- Revisar seguridad.
- Buscar posibles errores.
- Revisar documentación.
- Proponer mejoras futuras.
- Revisar pruebas y dependencias.
- Preparar una versión.

El proyecto se divide en dos piezas:

- **Agent Control Service**: servicio local modular que normaliza los datos de cada plataforma, aplica configuración y los envía por USB serie.
- **Firmware M5Stack**: interfaz física con resumen, consumo elevado, agentes, alertas, acciones y configuración local.

## Estado actual

La rama principal contiene el MVP técnico inicial. El desarrollo activo incorpora:

- Arquitectura desacoplada por adaptadores.
- Adaptador de demostración con datos simulados.
- Primer adaptador de detección de GitHub Copilot CLI.
- Configuración independiente por plataforma.
- Separación entre plataformas monitorizadas y visibles.
- Protocolo NDJSON versionado entre ordenador y dispositivo.
- Servicio Python ejecutable desde consola.
- Firmware mediante PlatformIO.
- Compilación prevista para M5Stack Core2 y familia CoreS3.
- Navegación portable mediante botones o pantalla táctil.
- Pruebas unitarias del protocolo, configuración y agregación.
- Flujo de integración continua para Python y firmware.

Los conectores reales se incorporarán de forma independiente. El proyecto no inventará datos cuando una plataforma no exponga cuota, coste, tokens o fecha de reinicio.

## Arquitectura

```text
Codex ───────────┐
GitHub Copilot ──┤
Hermes ──────────┤
OpenClaw ────────┤   Adaptadores       Modelo común       USB serie
Qwen/Alibaba ────┼───────────────► Agent Control Service ───────────► M5Stack
Otros ───────────┘
```

Consulta:

- [Arquitectura técnica](docs/architecture.md).
- [Especificación funcional](docs/product-spec.md).
- [Compatibilidad de hardware](docs/hardware-compatibility.md).
- [Protocolo del dispositivo](docs/protocol.md).

## Inicio rápido del servicio

El servicio funciona sin interfaz y requiere Python 3.11 o superior. Si buscas el
widget, usa la tabla de instalación de arriba.

**Windows (PowerShell, desde la raíz):**

```powershell
python -m venv service\.venv
.\service\.venv\Scripts\python.exe -m pip install -e .\service
.\service\.venv\Scripts\agent-control.exe --once --mock
```

**macOS (Terminal, desde la raíz):**

```bash
python3 -m venv service/.venv
service/.venv/bin/python -m pip install -e ./service
service/.venv/bin/agent-control --once --mock
```

Para datos reales, copia [la configuración de ejemplo](service/config.example.json)
a `service/config.local.json`, habilita tus plataformas y sustituye `--mock` por
`--config service/config.local.json`. Para la conexión USB, añade `--port COM5`
(según el puerto real en Windows) o consulta [USB en macOS](docs/widget-macos.md#opcional-conectar-un-m5stack).

## Configuración de plataformas

Cada plataforma puede controlar de forma independiente:

- Carga del conector.
- Monitorización.
- Visibilidad en el dispositivo.
- Alertas.
- Lanzamiento de acciones.

Las credenciales no se incluyen en el archivo del dispositivo ni se envían al microcontrolador.

## Compilar el firmware

Requiere Visual Studio Code con PlatformIO o PlatformIO CLI.

### M5Stack Core2

```powershell
cd firmware/core2
pio run -e m5stack-core2
pio run -e m5stack-core2 --target upload
pio device monitor --baud 115200
```

### CoreS3, CoreS3 SE o CoreS3 Lite

```powershell
cd firmware/core2
pio run -e m5stack-cores3
pio run -e m5stack-cores3 --target upload
pio device monitor --baud 115200
```

El nombre actual del directorio se conserva temporalmente por compatibilidad. La lógica de aplicación será común y las diferencias permanecerán en la capa de hardware.

## Principios del proyecto

- Los datos oficiales se diferencian siempre de las estimaciones.
- Las credenciales permanecen en el ordenador y nunca se envían al microcontrolador.
- El firmware no conoce detalles internos de cada plataforma.
- Los conectores pueden activarse, ocultarse o limitarse de forma independiente.
- El modo demostración permite desarrollar la interfaz sin cuentas reales.
- El dispositivo debe seguir siendo útil aunque una integración deje de funcionar.
- Las acciones iniciadas desde el dispositivo usan solo análisis por defecto.
- Las operaciones destructivas no se ofrecen desde el dispositivo.

## Hardware objetivo

Primera versión:

- M5Stack Core2.
- Cable USB-C.
- Equipo con el servicio local. Conexión USB documentada en Windows y pendiente de validar físicamente en macOS.

Versiones compatibles previstas:

- M5Stack CoreS3.
- M5Stack CoreS3 Lite.
- M5Stack CoreS3 SE.
- PCB propia basada en ESP32-S3.

CoreS3 SE es el candidato preferente para una pequeña serie comercial, acompañado de una base propia con botones, encoder y LED.

## Licencia

Apache License 2.0. Consulta [LICENSE](LICENSE).

Para ampliar el widget, consulta [las cuotas opcionales de Gemini y Copilot](docs/widget-quotas.md) y [los avisos y métricas de Claude Code, Qwen Code y Hermes](docs/widget-metrics.md), incluida la detección local de Cursor, sin claves API ni acceso al navegador. La guía explica cómo se separan el resultado y el log y cómo confirmar la versión activa. El extra de Copilot utiliza Microsoft Copilot SDK 2.x para CLI con protocolo 4. Si la consulta de Gemini falla, el widget distingue el último dato del actual; para los límites del proveedor de Hermes remite a `/usage`.
El color de la cuota distingue agotada, disponible y sin datos vigentes. Una bolita separada indica si se detecta la aplicación en Windows. En el resumen, los porcentajes se leen en la misma columna y el reinicio confirmado aparece en su propia línea. El refresco normal no anima el icono ni vuelve a montar los detalles abiertos.
