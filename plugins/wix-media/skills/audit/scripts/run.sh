#!/usr/bin/env bash
set -euo pipefail
scripts=$(cd "$(dirname "$0")" && pwd)
runtime=${WIX_AUDIT_RUNTIME:-"$PWD/.wix-audit-tools"}
mkdir -p "$runtime"
runtime=$(cd "$runtime" && pwd)
export NODE_PATH="$runtime/node_modules"
if [[ -z "${CHROME_PATH:-}" && -x '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' ]]; then
  export CHROME_PATH='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
fi
action=${1:-help}
shift || true
case "$action" in
  setup)
    node -e 'if (Number(process.versions.node.split(".")[0]) < 22) throw Error("Install Node.js 22 or newer")'
    command -v curl >/dev/null
    if command -v uv >/dev/null; then
      uv venv --allow-existing --python 3.11 "$runtime/venv"
      uv pip install --python "$runtime/venv/bin/python" 'pillow>=10' 'openpyxl>=3.1,<4'
    else
      "${PYTHON:-python3}" -m venv "$runtime/venv"
      "$runtime/venv/bin/python" -m pip install 'pillow>=10' 'openpyxl>=3.1,<4'
    fi
    registry=${WIX_AUDIT_NPM_REGISTRY:-}
    if [[ -z "$registry" ]]; then
      # Wix laptops block the public registry and other machines cannot reach the Wix one, so use the first that answers.
      for candidate in https://registry.npmjs.org "$(npm config get registry 2>/dev/null || true)" https://npm.dev.wixpress.com; do
        candidate=${candidate%/}
        if [[ "$candidate" == http* ]] && curl -fsS --max-time 15 -o /dev/null "$candidate/playwright/1.62.1" 2>/dev/null; then registry=$candidate; break; fi
      done
      if [[ -z "$registry" ]]; then
        echo 'No npm registry answered (tried registry.npmjs.org, your npm default and npm.dev.wixpress.com). Check your internet or VPN, or set WIX_AUDIT_NPM_REGISTRY.' >&2
        exit 1
      fi
    fi
    echo "npm registry: $registry"
    npm install --registry "$registry" --prefix "$runtime" --no-audit --no-fund playwright@1.62.1 sharp@0.35.5
    if [[ -z "${CHROME_PATH:-}" ]]; then "$runtime/node_modules/.bin/playwright" install chromium; fi
    ;;
  collect) exec node "$scripts/collect.cjs" "$@" ;;
  select) exec "$runtime/venv/bin/python" "$scripts/select_workbook.py" "$@" ;;
  preview_fixes)
    # FSRCNN needs OpenCV, which the project runtime does not carry. uv supplies it for this one run.
    if command -v uv >/dev/null; then
      exec uv run --isolated --with opencv-contrib-python-headless==4.12.0.88 --with pillow python "$scripts/preview_fixes.py" "$@"
    fi
    echo 'No uv: the project Python has no OpenCV, so pass --upscaler lanczos to preview_fixes (the export then reuses those previews).' >&2
    exec "$runtime/venv/bin/python" "$scripts/preview_fixes.py" "$@" ;;
  audit|report|export_fixes|approve_page|decisions|sheet|add_fix) exec "$runtime/venv/bin/python" "$scripts/$action.py" "$@" ;;
  wix_check) exec "$runtime/venv/bin/python" "$scripts/wix_sanity.py" "$@" ;;
  *) echo 'Usage: bash run.sh setup|collect|select|audit|sheet|report|preview_fixes|approve_page|add_fix|decisions|export_fixes|wix_check [arguments]' >&2; exit 2 ;;
esac
