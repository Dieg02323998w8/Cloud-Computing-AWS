from __future__ import annotations

from uuid import uuid4

from shared.auth import AuthContext
from shared.errors import ValidationError

ALLOWED = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
MAX_BYTES = 2 * 1024 * 1024


class MediaService:
    def __init__(self, container):
        self.c = container

    def upload_url(self, ctx: AuthContext, content_type: str, size: int) -> dict:
        ctype = (content_type or "").lower()
        if ctype not in ALLOWED:
            raise ValidationError("Formato de imagen no permitido (jpeg, png o webp)")
        if size > MAX_BYTES:
            raise ValidationError("Imagen demasiado grande (maximo 2 MB)")
        key = f"u/{ctx.user_id}/{uuid4().hex}.{ALLOWED[ctype]}"
        post = self.c.client("s3").generate_presigned_post(
            Bucket=self.c.setting("MEDIA_BUCKET"), Key=key, Fields={"Content-Type": ctype},
            Conditions=[{"Content-Type": ctype}, ["content-length-range", 1, MAX_BYTES]], ExpiresIn=300)
        return {"url": post["url"], "fields": post["fields"], "key": key, "public_path": f"/medios/{key}",
                "max_bytes": MAX_BYTES}
