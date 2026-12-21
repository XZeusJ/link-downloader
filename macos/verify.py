"""核对整个 .app 的签名、架构、最低系统要求和随包工具。"""
from pathlib import Path
import plistlib
import re
import subprocess
import sys


def check(*cmd):
    return subprocess.check_output(cmd, text=True, timeout=60)


def version(value):
    return tuple((list(map(int, value.split('.'))) + [0, 0])[:3])


def verify(app):
    check('codesign', '--verify', '--deep', '--strict', app)
    contents = app / 'Contents'
    with (contents / 'Info.plist').open('rb') as f:
        info = plistlib.load(f)
    minimum = info['LSMinimumSystemVersion']
    frameworks = contents / 'Frameworks'
    count = 0
    for path in contents.rglob('*'):
        if path.is_symlink():
            if not path.exists() or not path.resolve().is_relative_to(contents.resolve()):
                raise RuntimeError(f'包内链接异常 {path}')
            continue
        if not path.is_file():
            continue
        with path.open('rb') as f:
            magic = f.read(4).hex()
        if magic not in ('cffaedfe', 'feedfacf', 'cafebabe', 'cafebabf'):
            continue
        check('lipo', path, '-verify_arch', 'x86_64')
        for line in check('otool', '-arch', 'x86_64', '-L', path).splitlines()[1:]:
            dep = line.strip()
            if dep.startswith('/') and not dep.startswith(('/System/Library/', '/usr/lib/')):
                raise RuntimeError(f'{path.name} 依赖包外动态库 {dep}')
        load = check('otool', '-arch', 'x86_64', '-l', path)
        target = re.search(r'\bminos ([\d.]+)|LC_VERSION_MIN_MACOSX\s+cmdsize \d+\s+version ([\d.]+)', load)
        if target and version(target[1] or target[2]) > version(minimum):
            raise RuntimeError(f'{path.name} 需要 macOS {target[1] or target[2]}，超过应用声明的 {minimum}')
        count += 1
    for tool in ('ffmpeg/ffmpeg', 'ffmpeg/ffprobe', 'runtime/deno', 'pan-engine'):
        check('lipo', frameworks / tool, '-verify_arch', 'x86_64')
    for name in ('ffmpeg', 'ffprobe'):
        print(check(frameworks / 'ffmpeg' / name, '-version').splitlines()[0])
    print(check(frameworks / 'runtime/deno', '--version').splitlines()[0])
    print(f'{app.name} {info["CFBundleShortVersionString"]} · macOS {minimum}+ · {count} 个 Intel Mach-O 文件，签名通过')


if __name__ == '__main__':
    verify(Path(sys.argv[1]).resolve())
