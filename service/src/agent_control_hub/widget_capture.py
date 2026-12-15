"""Private local widget envelope, separate from the public and serial snapshot."""

from pydantic import BaseModel, ConfigDict

from agent_control_hub.models import DesktopTaskDetails, DeviceSnapshot


class WidgetCapture(BaseModel):
    model_config = ConfigDict(extra="forbid")
    snapshot: DeviceSnapshot
    codex: DesktopTaskDetails | None = None

    @classmethod
    def from_snapshot(cls, snapshot: DeviceSnapshot) -> "WidgetCapture":
        task = next((p._desktop_task for p in snapshot.platforms if p.platform_id == "codex"), None)
        return cls(snapshot=snapshot, codex=task)
