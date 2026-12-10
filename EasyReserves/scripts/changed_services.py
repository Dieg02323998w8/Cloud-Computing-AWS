#!/usr/bin/env python3
"""Detecta que servicios Lambda cambiaron entre dos commits. Si cambia shared/ o las dependencias, cambian todos."""
from __future__ import annotations

import json
import subprocess
import sys

SERVICES = ["core", "client", "events", "lodging", "transport"]
ALL_TRIGGERS = ("backend/shared/", "backend/requirements.txt", "scripts/package_lambda.sh")


def services_for(paths: list[str]) -> list[str]:
    if any(p.startswith(ALL_TRIGGERS) or p in ALL_TRIGGERS for p in paths):
        return list(SERVICES)
    return [s for s in SERVICES if any(p.startswith(f"backend/{s}/") for p in paths)]


def changed_paths(base: str, head: str) -> list[str]:
    zero = base.strip("0") == ""  # primer push o rama nueva: se despliega todo
    if zero:
        return ["backend/shared/"]
    out = subprocess.run(["git", "diff", "--name-only", base, head], check=True, capture_output=True, text=True).stdout
    return [line for line in out.splitlines() if line]


if __name__ == "__main__":
    base, head = (sys.argv[1:3] + ["HEAD"])[:2] if len(sys.argv) > 2 else ("0" * 40, "HEAD")
    print(json.dumps(services_for(changed_paths(base, head))))
