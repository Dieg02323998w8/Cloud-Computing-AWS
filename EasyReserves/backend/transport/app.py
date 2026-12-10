from shared.app_factory import create_app

from .routes.api import router


def build_app(container=None):
    return create_app("transport", [router], container)
