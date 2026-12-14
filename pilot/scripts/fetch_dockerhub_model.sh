#!/usr/bin/env bash
# Pull one GGUF model blob from the Docker Hub "ai/" namespace (fallback when huggingface.co is unreachable).
# Usage: fetch_dockerhub_model.sh ai/qwen3-embedding 0.6b-q8_0 out.gguf
set -euo pipefail
r=$1; tag=$2; out=$3
tok=$(curl -s "https://auth.docker.io/token?service=registry.docker.io&scope=repository:$r:pull" | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')
m=$(curl -s -H "Authorization: Bearer $tok" -H "Accept: application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json, application/vnd.oci.image.index.v1+json" https://registry-1.docker.io/v2/$r/manifests/$tag)
echo "$m" | python3 -c 'import sys,json;d=json.load(sys.stdin);[print(l["mediaType"],l["size"],l["digest"],l.get("annotations",{})) for l in d.get("layers",d.get("manifests",[]))]'
dg=$(echo "$m" | python3 -c 'import sys,json;d=json.load(sys.stdin);print([l["digest"] for l in d["layers"] if "gguf" in l["mediaType"] or "weight" in l["mediaType"]][0])')
curl -sL -H "Authorization: Bearer $tok" -o $out https://registry-1.docker.io/v2/$r/blobs/$dg
ls -la $out; echo "$dg"; sha256sum $out
