"""Documentos personales cifrados con una clave KMS propia."""
from __future__ import annotations

import base64
import json

from .errors import ValidationError
from .text import now_iso

DOC_TYPES = ("CC", "CE", "TI", "PASAPORTE", "NIT", "OTRO")


class DocumentVault:
    def __init__(self, container):
        self.c = container

    @property
    def key_id(self) -> str:
        return self.c.setting("DOCS_KMS_KEY_ID")

    def put(self, customer_id: str, doc_type: str, number: str) -> None:
        doc_type, number = (doc_type or "").upper().strip(), (number or "").strip()
        if doc_type not in DOC_TYPES:
            raise ValidationError("Tipo de documento no valido")
        if not 3 <= len(number) <= 30:
            raise ValidationError("Numero de documento no valido")
        blob = self.c.client("kms").encrypt(KeyId=self.key_id,
                                            Plaintext=json.dumps({"type": doc_type, "number": number}).encode())
        self.c.repo("customer_documents").put({
            "customer_id": customer_id, "ciphertext": base64.b64encode(blob["CiphertextBlob"]).decode(),
            "updated_at": now_iso()})

    def get(self, customer_id: str) -> dict | None:
        item = self.c.repo("customer_documents").get(customer_id)
        if not item:
            return None
        plain = self.c.client("kms").decrypt(CiphertextBlob=base64.b64decode(item["ciphertext"]))["Plaintext"]
        return json.loads(plain)
