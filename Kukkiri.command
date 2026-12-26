#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="/opt/homebrew/opt/ffmpeg-full/bin:/opt/homebrew/bin:$HOME/.local/bin:$PATH"

if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then
    echo 'Install FFmpeg first with brew install ffmpeg' >&2
    exit 1
fi

if [[ ! -x .venv/bin/kukkiri-gui ]] || ! .venv/bin/python -c '
from importlib.metadata import version
from importlib.util import find_spec
import sys

required = ("PySide6", "ltx_core", "ltx_pipelines", "torch")
sys.exit(not all(map(find_spec, required)) or version("torch") != "2.15.0")
'; then
    if ! command -v uv >/dev/null; then
        echo 'Install uv first with brew install uv' >&2
        exit 1
    fi
    if [[ ! -x .venv/bin/python ]]; then
        uv venv --python 3.13 .venv
    fi
    uv pip install --python .venv/bin/python -e '.[gui,ltx]'
fi

exec .venv/bin/python -m kukkiri.gui "$@"
