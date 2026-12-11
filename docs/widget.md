# Widget de Windows

Ventana pequeña, siempre visible, que muestra el estado de los agentes.

## Uso

Terminal 1 (servicio, genera los datos):

```powershell
.\scripts\run-codex-preview.ps1
```

Terminal 2 (widget):

```powershell
cd service
.venv\Scripts\Activate.ps1
python -m pip install -e .
agent-control-widget
```

Clic: ampliar o contraer. Arrastrar: mover. Clic derecho: cerrar.

## Si algo falla

| Síntoma | Revisar |
|---|---|
| «Sin datos» | Que el servicio esté en marcha; si usa otra carpeta, `--snapshot RUTA` |
| «Datos antiguos» | Que el servicio no se haya detenido |
| Cambiar colores, tamaño o refresco | Bloque 1 de `service/src/agent_control_hub/widget.py` |
| Cambiar qué se muestra | Bloque 3 del mismo archivo |
