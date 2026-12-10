#!/usr/bin/env bash
# Empaqueta un servicio Lambda para arm64 / Python 3.12: dependencias (ruedas manylinux aarch64) + shared + el servicio.
# Uso: scripts/package_lambda.sh core   ->  dist/core.zip
set -euo pipefail
service="${1:?uso: package_lambda.sh <core|client|events|lodging|transport>}"
root="$(cd "$(dirname "$0")/.." && pwd)"
build="$root/dist/build-$service"
rm -rf "$build" "$root/dist/$service.zip"
mkdir -p "$build"

# Compilar para arm64 aunque el runner sea x86_64: solo ruedas binarias de la plataforma destino.
python3 -m pip install --quiet --no-cache-dir \
  --platform manylinux2014_aarch64 --implementation cp --python-version 3.12 \
  --only-binary=:all: --target "$build" -r "$root/backend/requirements.txt"

cp -r "$root/backend/shared" "$build/shared"
cp -r "$root/backend/$service" "$build/$service"
find "$build" -name "__pycache__" -type d -prune -exec rm -rf {} +
rm -f "$build/shared/permissions.json.bak"

(cd "$build" && python3 - "$root/dist/$service.zip" <<'PY'
import os, sys, zipfile
out = sys.argv[1]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for folder, _, files in os.walk("."):
        for f in files:
            p = os.path.join(folder, f)
            z.write(p, os.path.relpath(p, "."))
PY
)
rm -rf "$build"
size=$(du -h "$root/dist/$service.zip" | cut -f1)
echo "dist/$service.zip ($size)"
