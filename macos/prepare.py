"""准备 x86_64 构建依赖。下载和解压都留在项目内，先核对归档的 SHA-256。"""
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import zipfile
from importlib import metadata

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'build/macos'
GO = '1.27.5'
FFMPEG = '9.1'
DENO = '2.9.9'
# Go 官方下载清单、Deno GitHub Releases。Evermeet 两个 zip 已用其发行密钥
# 20F6 EA3E 0CFD 6B4C 5344 7A73 476C 4B61 1A66 0874 验证分离签名。
HASHES = {
    'go': '830cfc7aa9cac957f03908131bee2a0e0e5d5b22f1596e2b5dcdd8740e1ee597',
    'ffmpeg': '9962f7b3c01af9ac89673c91df9ef998343a280ac0857c295e2d2a301820598a',
    'ffprobe': 'fe81b028c213d6387a5c6b315692b3ceddcd31eb6dae55bbcae257a862573918',
    'deno': 'a9b39ef1fb1839eb3a5c37573f3967ce43be4ea0cc0592cacec7a924b2f9e6cb',
}


def download(name, url, filename):
    path = WORK / filename

    def valid(p):
        with p.open('rb') as f:
            return hashlib.file_digest(f, 'sha256').hexdigest() == HASHES[name]

    if not path.is_file() or not valid(path):
        tmp = path.with_suffix('.part')
        subprocess.run(['/usr/bin/curl', '--fail', '--location', '--retry', '3', '--retry-all-errors',
                        '--proto', '=https', '--max-time', '600', '-o', tmp, url], check=True)
        if not valid(tmp):
            raise RuntimeError(f'{name} 文件校验失败')
        tmp.replace(path)
    return path


def programs():
    for name in ('ffmpeg', 'ffprobe', 'deno'):
        if name == 'deno':
            url = f'https://github.com/denoland/deno/releases/download/v{DENO}/deno-x86_64-apple-darwin.zip'
            archive = download(name, url, 'deno.zip')
            dest = ROOT / 'runtime' / name
        else:
            filename = f'{name}-{FFMPEG}.zip'
            archive = download(name, 'https://evermeet.cx/ffmpeg/' + filename, filename)
            dest = ROOT / 'ffmpeg' / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix('.new')
        with zipfile.ZipFile(archive) as z, z.open(name) as src, tmp.open('wb') as out:
            shutil.copyfileobj(src, out)
        tmp.chmod(0o755)
        tmp.replace(dest)
        subprocess.run(['lipo', dest, '-verify_arch', 'x86_64'], check=True)


def engine():
    archive = download('go', f'https://go.dev/dl/go{GO}.darwin-amd64.tar.gz', 'go.tar.gz')
    goroot = WORK / 'go'
    version = goroot / 'VERSION'
    if not version.exists() or version.read_text().splitlines()[0] != 'go' + GO:
        with tarfile.open(archive) as tar:
            tar.extractall(WORK, filter='data')
    env = dict(os.environ, GOROOT=str(goroot), GOPATH=str(WORK / 'gopath'), GOCACHE=str(WORK / 'go-cache'),
               GOTOOLCHAIN='local', GOENV='off', GOOS='darwin', GOARCH='amd64', CGO_ENABLED='0')

    def go(*args):
        subprocess.run([goroot / 'bin/go', *args], cwd=ROOT / 'pan', env=env, check=True)

    go('mod', 'download')
    go('mod', 'verify')
    go('build', '-mod=readonly', '-buildvcs=false', '-trimpath', '-tags', 'nowebtorrent,purego_utp,nosqlite',
       '-ldflags', '-s -w', '-o', 'bin/pan-engine', './cmd/pan-engine')


def icon():
    source = ROOT / '图标设计/星芒落点/图标_1024.png'
    folder = WORK / 'LinkDownloader.iconset'
    folder.mkdir(exist_ok=True)
    for size in (16, 32, 128, 256, 512):
        for factor, suffix in ((1, ''), (2, '@2x')):
            path = folder / f'icon_{size}x{size}{suffix}.png'
            px = str(size * factor)
            subprocess.run(['sips', '-z', px, px, source, '--out', path], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(['iconutil', '-c', 'icns', folder, '-o', WORK / 'LinkDownloader.icns'], check=True)


def metadata_files():
    from yt_dlp.version import __version__
    packages = ('curl-cffi', 'websockets', 'requests', 'urllib3', 'certifi', 'brotli', 'mutagen', 'pycryptodomex')
    (WORK / 'ytdlp_version.txt').write_text(__version__)
    (WORK / 'bundled_deps.json').write_text(json.dumps({k: metadata.version(k) for k in packages}))
    (WORK / 'deno_version.txt').write_text(DENO)
    texts = [(ROOT / 'notices/macos.txt').read_text(), f'CPython {platform.python_version()} · Go {GO} · '
             f'FFmpeg / ffprobe {FFMPEG} · Deno {DENO}', (ROOT / 'macos/Deno-LICENSE.md').read_text()]
    # 复用仓库已收录的 LGPL 正文及 Qt、zxing-cpp 第三方声明。
    upstream = (ROOT / 'notices/windows.txt').read_text()
    lgpl = upstream[upstream.index('━━ Qt 6.'):upstream.index('━━ pyinstaller==')]
    texts.append('━━ Qt · GNU LGPL v3 ━━' + lgpl[lgpl.index('\n'):])
    for start, end in [('zxing-cpp==3.2.2 内含 libzint', 'pycryptodomex=='),
                       ('qtbase · BLAKE2', 'Mesa 11.2.2 · docs')]:
        texts.append(upstream[upstream.index('━━ ' + start):upstream.index('━━ ' + end)])
    for line in (ROOT / 'macos/requirements.txt').read_text().splitlines():
        name = line.split('==')[0]
        dist = metadata.distribution(name)
        texts.append(f'━━ {name} {dist.version} ━━')
        for p in dist.files or ():
            if '.dist-info/' in str(p) and p.name.lower().startswith(('license', 'notice', 'copying')):
                texts.append(p.read_text(encoding='utf-8'))
    (WORK / 'macos.txt').write_text('\n\n'.join(texts), encoding='utf-8')


if __name__ == '__main__':
    if sys.platform != 'darwin' or platform.machine() != 'x86_64':
        raise SystemExit('请在 Intel Mac 上运行此构建脚本。')
    WORK.mkdir(parents=True, exist_ok=True)
    programs()
    engine()
    icon()
    metadata_files()
