"""真机验收。生成两秒钟的音视频，走 Cocoa 窗口、解析、下载和封装流程。"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

if not getattr(sys, 'frozen', False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def copyfile(self, source, outputfile):
        try:
            super().copyfile(source, outputfile)
        except (BrokenPipeError, ConnectionResetError):
            pass  # 解析器探测文件类型后会提前断开，下载时另发请求。


def samples(folder):
    from app import config
    ffmpeg = Path(config.ffmpeg_dir()) / 'ffmpeg'
    cmd = [ffmpeg, '-nostdin', '-v', 'error']
    subprocess.run(cmd + ['-f', 'lavfi', '-i', 'testsrc2=size=320x180:rate=24:duration=2',
                          '-f', 'lavfi', '-i', 'sine=frequency=660:duration=2', '-c:v', 'libx264', '-g', '24',
                          '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-movflags', '+faststart', 'sample.mp4'],
                   check=True, cwd=folder, timeout=30)
    subprocess.run(cmd + ['-i', 'sample.mp4', '-c', 'copy', '-hls_time', '1', '-hls_playlist_type', 'vod',
                          'playlist.m3u8'], check=True, cwd=folder, timeout=30)


def verify(path):
    from app import config
    ffprobe = Path(config.ffmpeg_dir()) / 'ffprobe'
    data = json.loads(subprocess.check_output([ffprobe, '-v', 'error', '-show_streams', '-show_format',
                                               '-of', 'json', path], timeout=15))
    codecs = {s['codec_type']: s['codec_name'] for s in data['streams']}
    duration = float(data['format']['duration'])
    assert codecs.get('video') == 'h264' and codecs.get('audio') == 'aac', codecs
    assert 1.95 <= duration <= 2.2, duration
    print(Path(path).name, codecs, duration)


def capture(win, name):
    if os.environ.get('VD_SHOTS'):
        folder = Path(os.environ['VD_SHOTS'])
        folder.mkdir(exist_ok=True, parents=True)
        assert win.grab().save(str(folder / (name + '.png')))


def exercise(app, win, base):
    from app import core
    from PySide6.QtCore import QTimer
    deadline = time.monotonic() + 90
    errors, saved = [], set()
    state = 'startup'

    def step():
        nonlocal state
        if time.monotonic() > deadline:
            raise TimeoutError((state, win.pan.error, [(r.state, r.error) for r in win.rows.values()]))
        if state == 'startup':
            if not win.pan.alive or not win.pan.tasks_loaded:
                return
            from app.macos_ui import prevent_idle_sleep
            prevent_idle_sleep()
            assert win.menuBar().isNativeMenuBar()
            assert win.pan.call_sync('ping') == win.pan.version
            share = win.pan.call_sync('detect', {'text': 'https://pan.baidu.com/s/1abcdefghijk'})
            assert len(share['shares']) == 1, share
            print('Cocoa / pan-engine', win.pan.version, 'hotkey', win.hotkey.current, 'tray', bool(win.tray))
            capture(win, 'home')
            win.composer.edit.setPlainText(f'{base}/sample.mp4\n{base}/playlist.m3u8')
            win.composer.send.click()
            state = 'parse'
        elif state == 'parse':
            for row in win.rows.values():
                if row.error:
                    raise RuntimeError((row.error, row.error_raw))
            if len(win.rows) == 2 and all(r.state == 'ok' for r in win.rows.values()):
                capture(win, 'parse')
                for row in win.rows.values():
                    assert row.dl_btn.isVisible() and row.dl_btn.isEnabled()
                    row.dl_btn.click()
                win._go('tasks')
                state = 'download'
        elif state == 'download':
            for task in win.manager.tasks:
                if task.status == core.FAILED:
                    raise RuntimeError((task.error, task.error_raw))
                if task.status == core.DONE and task.filepath not in saved:
                    verify(task.filepath)
                    saved.add(task.filepath)
            if len(saved) == 2:
                state = 'finished'
        elif state == 'finished':
            capture(win, 'tasks')
            if win.tray:
                win.close()
                assert not win.isVisible()
                win._show_from_tray()
                assert win.isVisible()
            win._open_settings('general')
            state = 'settings'
        elif state == 'settings':
            capture(win, 'settings')
            state = 'passed'
            win._quit()

    def tick():
        try:
            step()
        except Exception as e:
            errors.append(e)
            win._force_quit = True
            win._quit()
        else:
            if state != 'passed':
                QTimer.singleShot(350, tick)

    QTimer.singleShot(800, tick)
    app.exec()
    if errors:
        raise errors[0]
    assert state == 'passed' and not win.pan.alive and not win.hotkey.current, state
    print('PASS')


def _run(box):
    os.environ['APPDATA'] = str(box)
    os.environ['no_proxy'] = '127.0.0.1,localhost,::1'
    # 防止第一次启动时迁移旧数据，也不打开用户的登录钥匙串。
    data = box / 'VideoDownloader'
    data.mkdir()
    (data / 'config.json').write_text('{}')
    from app import macos_secrets
    macos_secrets._master = os.urandom(32)
    from app import config, core_update
    if Path(config.DATA) != data:
        raise RuntimeError('测试必须在独立进程里运行')
    if getattr(sys, 'frozen', False):
        core_update.install_override()
    from app import gui
    from app.single_instance import SingleInstance
    folder = box / 'fixtures'
    folder.mkdir()
    samples(folder)
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    instance = SingleInstance()
    try:
        assert instance.primary
        config.Settings(download_dir=str(box / '中文 # 目录'), tour_shown=True, tray_hint_shown=True,
                        check_core_update=False, check_app_update=False, notify_done=False, notify_sound=False,
                        auto_parse_clipboard=False, embed_cover=False).save()
        app = gui.setup_app(sys.argv[:1])
        assert app.platformName() == 'cocoa'
        app.setQuitOnLastWindowClosed(False)
        win = gui.MainWindow(instance)
        win.show()
        exercise(app, win, f'http://127.0.0.1:{server.server_port}')
    finally:
        instance.close()
        server.shutdown()
        server.server_close()


def main():
    with tempfile.TemporaryDirectory(prefix='vd-mac-') as folder:
        _run(Path(folder))


if __name__ == '__main__':
    main()
