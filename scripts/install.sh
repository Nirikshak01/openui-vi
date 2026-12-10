#!/usr/bin/env sh
# openui-vi / viframe one-line installer
# Usage: curl -fsSL https://raw.githubusercontent.com/Nirikshak01/openui-vi/main/scripts/install.sh | sh
set -eu

REPO_URL="${OPENUI_VI_REPO:-https://github.com/Nirikshak01/openui-vi.git}"
VERSION="${OPENUI_VI_VERSION:-main}"
INSTALL_DIR="${OPENUI_VI_HOME:-$HOME/.local/share/openui-vi}"
BIN_DIR="${OPENUI_VI_BIN:-$HOME/.local/bin}"

info() { printf '\033[1;34m[openui-vi]\033[0m %s\n' "$1"; }
ok()   { printf '\033[1;32m[openui-vi]\033[0m %s\n' "$1"; }
err()  { printf '\033[1;31m[openui-vi]\033[0m %s\n' "$1" >&2; exit 1; }

command -v python3 >/dev/null 2>&1 || err "python3 (>= 3.11) is required."
command -v git >/dev/null 2>&1 || err "git is required."

PY_VER="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
PY_OK="$(python3 -c 'import sys; print(int(sys.version_info >= (3, 11)))')"
[ "$PY_OK" = "1" ] || err "Python 3.11+ required (found $PY_VER)."

mkdir -p "$INSTALL_DIR" "$BIN_DIR"

if [ -d "$INSTALL_DIR/repo/.git" ]; then
  info "Updating existing installation in $INSTALL_DIR/repo..."
  git -C "$INSTALL_DIR/repo" fetch --tags --quiet
  git -C "$INSTALL_DIR/repo" checkout "$VERSION" --quiet
  if git -C "$INSTALL_DIR/repo" symbolic-ref -q HEAD >/dev/null; then
    git -C "$INSTALL_DIR/repo" pull --ff-only --quiet || true
  fi
else
  info "Cloning openui-vi ($VERSION)..."
  git clone --depth 1 --branch "$VERSION" "$REPO_URL" "$INSTALL_DIR/repo"
fi

if [ ! -d "$INSTALL_DIR/venv" ]; then
  info "Creating isolated Python environment..."
  python3 -m venv "$INSTALL_DIR/venv"
fi

info "Installing openui-vi and dependencies..."
"$INSTALL_DIR/venv/bin/pip" install --upgrade pip --quiet
"$INSTALL_DIR/venv/bin/pip" install --upgrade "$INSTALL_DIR/repo" --quiet

ln -sf "$INSTALL_DIR/venv/bin/viframe" "$BIN_DIR/viframe"
ln -sf "$INSTALL_DIR/venv/bin/openui-vi" "$BIN_DIR/openui-vi"

ok "Installed viframe & openui-vi to $BIN_DIR"
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *)
    info "Add $BIN_DIR to your PATH:"
    printf '  export PATH="%s:$PATH"\n' "$BIN_DIR"
    ;;
esac

ok "Run 'viframe' to launch (first run will guide you through Name / API Key / Base URL / Model setup)."
