# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

root = Path(SPECPATH).parent
work = root / 'build/macos'
sys.path.insert(0, str(root))
from app import APP_NAME, APP_VERSION

datas = [(str(root / 'app/icon.ico'), 'app'), (str(root / 'app/fonts'), 'app/fonts'),
         (str(root / 'notices/common.txt'), 'notices'), (str(work / 'macos.txt'), 'notices')]
datas += [(str(work / name), '.') for name in ('ytdlp_version.txt', 'deno_version.txt', 'bundled_deps.json')]
datas += collect_data_files('yt_dlp_ejs')
binaries = [(str(root / 'pan/bin/pan-engine'), '.'), (str(root / 'runtime/deno'), 'runtime')]
binaries += [(str(root / 'ffmpeg' / tool), 'ffmpeg') for tool in ('ffmpeg', 'ffprobe')]
hidden = collect_submodules('yt_dlp_ejs') + ['curl_cffi', 'zxingcpp', 'PySide6.QtSvg']
excluded = ['tkinter', 'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.QtSql', 'PySide6.QtTest',
            'PySide6.QtPdf', 'PySide6.QtDBus', 'PySide6.QtConcurrent', 'PySide6.QtPrintSupport']

a = Analysis([str(root / 'main.py')], pathex=[str(root)], binaries=binaries, datas=datas,
             hiddenimports=hidden, excludes=excluded)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='LinkDownloader', target_arch='x86_64',
          console=False, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name='LinkDownloader', upx=False)
app = BUNDLE(coll, name=APP_NAME + '.app', icon=str(work / 'LinkDownloader.icns'), version=APP_VERSION,
             bundle_identifier='io.github.XZeusJ.LinkDownloader', info_plist={
                 'CFBundleName': APP_NAME,
                 'CFBundleDisplayName': APP_NAME,
                 'CFBundleVersion': APP_VERSION,
                 'CFBundleDevelopmentRegion': 'zh_CN',
                 'CFBundleLocalizations': ['zh_CN'],
                 'LSMinimumSystemVersion': '15.0',
                 'LSApplicationCategoryType': 'public.app-category.utilities',
                 'NSHighResolutionCapable': True,
                 'NSDownloadsFolderUsageDescription': '将你选择下载的视频、图片和文件保存到下载文件夹。',
                 'NSDocumentsFolderUsageDescription': '读取选中的文件，或将下载结果保存到你选择的目录。',
                 'NSDesktopFolderUsageDescription': '读取选中的文件，或将下载结果保存到你选择的目录。',
                 'NSHumanReadableCopyright': 'Copyright © 2026 MoyerZhang-Claude · GPL-3.0 · macOS fork by XZeusJ',
             })
