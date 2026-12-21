#!/bin/bash
# Intel Mac 本机打包。不更改系统 Python，也不覆盖已安装的应用。
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "$(uname -sm)" != 'Darwin x86_64' ]]; then
    echo '需要在 Intel Mac 上构建。' >&2
    exit 1
fi
export PATH="$HOME/.local/bin:/usr/local/bin:$PATH"
export PYTHONUTF8=1 PYTHONNOUSERSITE=1
unset PYTHONHOME PYTHONPATH
work="$PWD/build/macos"
mkdir -p "$work" dist
export APPDATA="$work/analysis" PYINSTALLER_CONFIG_DIR="$work/pyi-cache"
export UV_CACHE_DIR="$work/uv-cache" UV_PYTHON_INSTALL_DIR="$work/python"
export PYINSTALLER_STRICT_BUNDLE_CODESIGN_ERROR=1
python="$PWD/.venv/bin/python"
if [[ ! -x "$python" ]]; then
    if command -v uv >/dev/null; then
        uv venv --python 3.13 --managed-python --seed .venv
    elif command -v python3.13 >/dev/null; then
        python3.13 -m venv .venv
    else
        echo '请先安装 uv 或 Intel 版 Python 3.13，详见 使用文档/macOS.md。' >&2
        exit 1
    fi
fi
"$python" -c 'import platform, sys
if sys.version_info[:2] != (3, 13) or platform.machine() != "x86_64":
    sys.exit("请为此项目单独创建 Intel 版 Python 3.13 的 .venv。")'
if command -v uv >/dev/null; then
    uv pip install --python "$python" --only-binary :all: -r macos/requirements.txt
else
    "$python" -m pip install --only-binary :all: -r macos/requirements.txt
fi
# 从源码运行时，「解析内核 → 检查并更新」需要同一虚拟环境里的 pip。
if ! "$python" -c 'import pip' 2>/dev/null; then
    "$python" -m ensurepip
fi
"$python" macos/prepare.py
"$python" -m PyInstaller --noconfirm --workpath "$work/pyinstaller" --distpath "$work/output" macos/LinkDownloader.spec
name=$("$python" -c 'from app import APP_NAME; print(APP_NAME + ".app")')
version=$("$python" -c 'from app import APP_VERSION; print(APP_VERSION)')
zip="LinkDownloader-$version-macos-x86_64.zip"
app="$work/output/$name"
"$python" macos/verify.py "$app"
if [[ "${1:-}" == '--test' ]]; then
    "$app/Contents/MacOS/LinkDownloader" --selftest-macos
fi
pack=$(mktemp -d "$work/archive.XXXXXXXX")
/usr/bin/ditto -c -k --keepParent --sequesterRsrc "$app" "$pack/$zip"
if [[ -e "dist/$name" || -L "dist/$name" ]]; then
    previous=$(mktemp -d "$work/previous.XXXXXXXX")
    mv "dist/$name" "$previous/"
    echo "上一次的应用已保留在 $previous"
fi
mv "$app" "dist/$name"
mv "$pack/$zip" "dist/$zip"
rmdir "$pack"
(cd dist && shasum -a 256 "$zip" > "$zip.sha256" && shasum -a 256 -c "$zip.sha256")
echo "完成。双击 $PWD/dist/$name 即可启动。"
