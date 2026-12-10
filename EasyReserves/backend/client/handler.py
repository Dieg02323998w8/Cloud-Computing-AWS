from shared.app_factory import make_handler

from .app import build_app

app = build_app()
handler = make_handler(app)
