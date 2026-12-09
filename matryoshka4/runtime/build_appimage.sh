#!/usr/bin/env bash
# build_appimage.sh — сборка портативного образа «МАТРЁШКА-4.0» (.AppImage).
#
# Режимы:
#   runtime/build_appimage.sh            — тонкий образ: код, конфиги, бинарники,
#                                          витрина, анкеты, модели малые (≈0.5–1 ГБ)
#   runtime/build_appimage.sh --runtime  — только код и бинарники (≈150 МБ)
#
# Живые данные (PostgreSQL, MariaDB, Redis, фото, логи) НЕ входят в образ:
# AppRun создаёт рядом с файлом каталог matryoshka4_data/.
#
# Зависимость для сборки: appimagetool (скачивается автоматически в runtime/bin).
set -euo pipefail

M4_ROOT="${M4_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
# shellcheck disable=SC1091
source "$M4_ROOT/runtime/env.sh"

MODE="${1:-full}"
BUILD="$M4_ROOT/AppImage-build/AppDir"
OUT="$M4_ROOT/dist"

echo "=== Сборка AppImage Матрёшки 4.0 (режим: $MODE) ==="
rm -rf "$M4_ROOT/AppImage-build"
mkdir -p "$BUILD/usr/bin" "$BUILD/usr/share/applications" "$BUILD/usr/share/icons/hicolor/256x256/apps" "$OUT"

copy() { # copy <источник> <назначение> [исключения rsync]
  local src="$1" dst="$2"; shift 2
  [ -e "$src" ] || { echo "  – нет $src"; return 0; }
  mkdir -p "$dst"
  if [ -d "$src" ]; then
    rsync -a --delete "$@" "$src/" "$dst/"
  else
    cp -a "$src" "$dst/"
  fi
  echo "  ✔ $(basename "$src")"
}

echo "1. Оркестратор AppRun"
if [ ! -x "$M4_ROOT/AppDir/AppRun" ] && [ -f "$M4_ROOT/AppDir/AppRun.go" ]; then
  echo "  компилирую AppRun из AppRun.go…"
  go build -o "$M4_ROOT/AppDir/AppRun" "$M4_ROOT/AppDir/AppRun.go"
fi
cp "$M4_ROOT/AppDir/AppRun" "$BUILD/AppRun"
chmod +x "$BUILD/AppRun"

echo "2. Код и скрипты"
copy "$M4_ROOT/runtime"  "$BUILD/runtime"  --exclude 'cache/' --exclude 'venv-bench/' --exclude '*.out'
copy "$M4_ROOT/config"   "$BUILD/config"
copy "$M4_ROOT/core/hub" "$BUILD/core/hub" --exclude 'depts/' --exclude '*.bak*' --exclude 'configs/'
copy "$M4_ROOT/core/lib" "$BUILD/core/lib"
copy "$M4_ROOT/erp/tb-core" "$BUILD/erp/tb-core" --exclude '*.go' --exclude '__pycache__'
copy "$M4_ROOT/erp/migrations" "$BUILD/erp/migrations" 2>/dev/null || true
copy "$M4_ROOT/organism" "$BUILD/organism" --exclude '__pycache__'
copy "$M4_ROOT/robotics" "$BUILD/robotics" --exclude '__pycache__'
copy "$M4_ROOT/observe"  "$BUILD/observe"  --exclude '__pycache__'
copy "$M4_ROOT/build_guide" "$BUILD/build_guide"
copy "$M4_ROOT/odk"      "$BUILD/odk" --exclude 'uploads/'

echo "3. Бинарники"
[ -x "$M4_ROOT/erp/tb-core/tb-core" ] && cp "$M4_ROOT/erp/tb-core/tb-core" "$BUILD/erp/tb-core/tb-core"
[ -x "$M4_ROOT/core/hub/matryoshka_v4_hub" ] && cp "$M4_ROOT/core/hub/matryoshka_v4_hub" "$BUILD/core/hub/"
[ -x "$M4_ROOT/runtime/bin/caddy" ] && cp "$M4_ROOT/runtime/bin/caddy" "$BUILD/usr/bin/caddy"
[ -x "$M4_ROOT/bin/victoria-metrics" ] && { mkdir -p "$BUILD/bin"; cp "$M4_ROOT/bin/victoria-metrics" "$BUILD/bin/"; }
[ -x "$M4_ROOT/../bin/organism" ] && { mkdir -p "$BUILD/bin"; cp "$M4_ROOT/../bin/organism" "$BUILD/bin/"; }
[ -x "$M4_ROOT/erp/cola/cola-node" ] && { mkdir -p "$BUILD/erp/cola"; cp "$M4_ROOT/erp/cola/cola-node" "$BUILD/erp/cola/"; }
[ -x "$M4_ROOT/erp/iota/bin/iota-server" ] && { mkdir -p "$BUILD/erp/iota/bin"; cp "$M4_ROOT/erp/iota/bin/iota-server" "$BUILD/erp/iota/bin/"; }
[ -d "$M4_ROOT/erp/iota-lens-dist" ] && copy "$M4_ROOT/erp/iota-lens-dist" "$BUILD/erp/iota-lens-dist"

if [ "$MODE" = "full" ]; then
  echo "4. Витрина, анкеты, малые модели"
  copy "$M4_ROOT/shop/cscart" "$BUILD/shop/cscart" --exclude 'var/' --exclude 'images/'
  copy "$M4_ROOT/models" "$BUILD/models"
fi

echo "5. Рабочий Python (только для полного образа)"
if [ "$MODE" = "full" ] && [ -d "$M4_ROOT/.venv-m4" ]; then
  rsync -a --exclude '__pycache__' "$M4_ROOT/.venv-m4/" "$BUILD/usr/python/"
  echo "  ✔ .venv-m4"
fi

echo "6. Служебные файлы"
cat > "$BUILD/matryoshka4.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Матрёшка 4.0
Comment=Автономный индустриальный комплекс: витрина, паспорта, ERP, анкеты, хаб
Exec=AppRun
Icon=matryoshka4
Terminal=true
Categories=Development;Science;Engineering;
EOF
cp "$BUILD/matryoshka4.desktop" "$BUILD/usr/share/applications/"

# Иконка: берём готовую, иначе рисуем заглушку 256x256
ICON=""
for cand in "$M4_ROOT/core/hub/icon.png" "$M4_ROOT/core/hub/logo.png" "$M4_ROOT/shop/cscart/images/logos/1.png"; do
  [ -f "$cand" ] && ICON="$cand" && break
done
if [ -n "$ICON" ]; then
  cp "$ICON" "$BUILD/matryoshka4.png"
else
  python3 - "$BUILD/matryoshka4.png" <<'PY'
import base64, sys
png = base64.b64decode(
 "iVBORw0KGgoAAAANSUhEUgAAAQAAAAEACAYAAABccqhmAAAAV0lEQVR42u3BAQ0AAADCoPdPbQ8H"
 "FAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
 "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA4NsAKrAAAV3sA9YAAAAASUVORK5CYII=")
open(sys.argv[1], "wb").write(png)
PY
fi
cp "$BUILD/matryoshka4.png" "$BUILD/usr/share/icons/hicolor/256x256/apps/matryoshka4.png"

echo "7. appimagetool"
TOOL="$M4_ROOT/runtime/bin/appimagetool"
if [ ! -x "$TOOL" ]; then
  echo "  скачиваю appimagetool…"
  curl -L -o "$TOOL" https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
  chmod +x "$TOOL"
fi

echo "8. Сборка образа"
cd "$M4_ROOT/AppImage-build"
ARCH=x86_64 "$TOOL" --appimage-extract-and-run --comp zstd "$BUILD" \
  "$OUT/Matryoshka4-x86_64.AppImage"

echo
echo "Готово: $OUT/Matryoshka4-x86_64.AppImage"
ls -lh "$OUT"/Matryoshka4-x86_64.AppImage
