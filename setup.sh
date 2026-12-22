#!/usr/bin/env bash
# One-time setup on your computer (macOS or Linux; on Windows use WSL).
# Usage: ./setup.sh [--agent claude-code|codex|agents] [--no-ocr] [--no-hooks] [--no-model]
set -euo pipefail
cd "$(dirname "$0")"
REPO="$(pwd)"
OCR=1; HOOKS=1; MODEL=1; AGENT=""
while [ $# -gt 0 ]; do
  arg="$1"; shift
  case "$arg" in
    --agent) AGENT="$1"; shift ;;
    --no-ocr) OCR=0 ;;
    --no-hooks) HOOKS=0 ;;
    --no-model) MODEL=0 ;;
    *) echo "unknown option: $arg"; exit 1 ;;
  esac
done

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }

say "1/5 Checking Python and ffmpeg"
PY="${PYTHON:-python3}"
"$PY" -c 'import sys; assert sys.version_info >= (3, 11), "Python 3.11 or newer is needed"' \
  || { echo "Install Python 3.11+ (macOS: brew install python)"; exit 1; }
if ! command -v ffmpeg >/dev/null; then
  echo "ffmpeg is missing. Install it first:"
  echo "  macOS:  brew install ffmpeg"
  echo "  Ubuntu: sudo apt install ffmpeg"
  exit 1
fi

say "2/5 Installing reel-to-skill into .venv (yt-dlp, faster-whisper$( [ $OCR = 1 ] && echo ', RapidOCR'))"
"$PY" -m venv .venv
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -e .
if [ $OCR = 1 ]; then
  .venv/bin/pip install --quiet -e ".[ocr]" \
    || echo "On-screen text reading (RapidOCR) didn't install. Everything else works; your agent still looks at the frames."
fi
mkdir -p "$HOME/.local/bin"
ln -sf "$REPO/.venv/bin/reel2skill" "$HOME/.local/bin/reel2skill"
case ":$PATH:" in
  *":$HOME/.local/bin:"*) ;;
  *) echo "Add ~/.local/bin to your PATH so 'reel2skill' works anywhere:"
     echo "  echo 'export PATH=\"\$HOME/.local/bin:\$PATH\"' >> ~/.zshrc" ;;
esac

if [ $MODEL = 1 ]; then
  say "3/5 Downloading the Whisper speech model once (about 500 MB, free, stays on this computer)"
  MODEL_NAME="$(.venv/bin/python -c 'from reel_to_skill.config import Config; print(Config.load().decoder("whisper_model"))')"
  .venv/bin/python -c "from faster_whisper import WhisperModel; WhisperModel('$MODEL_NAME', device='auto', compute_type='int8')" \
    && echo "Model '$MODEL_NAME' is ready." \
    || echo "The model download failed. It will try again the first time a reel is decoded."
else
  say "3/5 Skipping the model download (it happens on the first decode)"
fi

AGENT_ARG=()
[ -n "$AGENT" ] && AGENT_ARG=(--agent "$AGENT")
say "4/5 Linking skills into your agent's skills folder"
if [ $HOOKS = 1 ]; then
  say "5/5 Adding your agent's hooks (a backup of its hooks file is saved first)"
  .venv/bin/reel2skill setup "${AGENT_ARG[@]}"
else
  .venv/bin/reel2skill setup "${AGENT_ARG[@]}" --no-hooks
  say "5/5 Skipped hooks. Run 'reel2skill setup' later to add them."
fi

say "Done."
echo "Next: set up the iPhone Shortcut (shortcut/README.md), share a reel, then open your coding agent and say: check my reels"
