"""Punto de entrada de Lambda para /core y para la tarea diaria de tasas (EventBridge)."""
from shared.app_factory import make_handler

from .app import build_app

app = build_app()
_http = make_handler(app)


def handler(event, context):
    if event.get("source") == "aws.events" or event.get("detail-type") == "Scheduled Event":
        item = app.state.container.fx.refresh()
        return {"refreshed": item is not None, "date": (item or {}).get("date")}
    return _http(event, context)
