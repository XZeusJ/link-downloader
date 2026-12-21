"""Intel Mac 桌面适配。仅操作 testkit 临时目录，使用一次性测试密钥。"""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
import urllib.error
from unittest.mock import patch

from testkit import sandbox

if sys.platform == 'darwin':
    BOX = Path(sandbox())
    from app import app_update, config, core, gdrive, help_guide, logsafe, macos_hotkey
    from app import macos_secrets, runtime_update, secure_store, single_instance, ui_kit


@unittest.skipUnless(sys.platform == 'darwin', 'macOS 专用')
class MacTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=BOX)))

    def test_data_home(self):
        self.assertEqual(config.DATA, str(BOX / 'VideoDownloader'))
        with patch.dict(os.environ, {'HOME': str(self.root), 'APPDATA': ''}):
            self.assertEqual(Path(config.data_root()), self.root / 'Library/Application Support/VideoDownloader')
        self.assertEqual(Path(config.DEFAULT_DOWNLOAD_DIR).parts[-2:], ('Downloads', '链接解析下载器'))

    def test_open_and_reveal(self):
        path = self.root / '视频 文件 #2 100%.mp4'
        path.touch()
        with patch.object(ui_kit.QDesktopServices, 'openUrl', return_value=True) as opened:
            self.assertTrue(ui_kit.open_path(path))
            url = opened.call_args.args[0]
            self.assertTrue(url.isLocalFile())
            self.assertEqual(url.toLocalFile(), str(path))
        with patch.object(ui_kit.subprocess, 'Popen') as run:
            ui_kit.reveal_in_explorer(str(path))
            run.assert_called_once_with(['/usr/bin/open', '-R', str(path)])

    def test_trash_failure_keeps_file(self):
        path = self.root / '保留.txt'
        path.write_text('test')
        with patch('PySide6.QtCore.QFile') as file:
            file.return_value.moveToTrash.return_value = False
            self.assertFalse(gdrive.to_recycle_bin(str(path)))
            file.assert_called_once_with(str(path))
            file.return_value.moveToTrash.assert_called_once_with()
        self.assertEqual(path.read_text(), 'test')

    def test_home_redaction(self):
        self.assertEqual(logsafe.redact('保存在 /Users/macuser/Downloads/文件'), '保存在 ~/Downloads/文件')
        self.assertEqual(logsafe.redact('https://example.org/users/42'), 'https://example.org/users/42')

    def test_single_instance_wakes_once_and_releases(self):
        first = single_instance.SingleInstance()
        self.addCleanup(first.close)
        self.assertTrue(first.primary)
        self.assertFalse(first.activation_requested())
        other = single_instance.SingleInstance()
        self.addCleanup(other.close)
        self.assertFalse(other.primary)
        self.assertTrue(first.activation_requested())
        self.assertFalse(first.activation_requested())
        other.close()
        first.close()
        new = single_instance.SingleInstance()
        self.addCleanup(new.close)
        self.assertTrue(new.primary)
        self.assertFalse(new.activation_requested())

    def test_hotkeys(self):
        parse = macos_hotkey.parse
        self.assertEqual(parse(config.Settings().hotkey), (4096 | 2048, 2))
        self.assertEqual(parse('Command+Shift+F12'), (256 | 512, 111))
        self.assertEqual(parse('Control+Option+A'), (4096 | 2048, 0))
        for key in ('', 'D', 'Shift+4', 'Ctrl+F13', 'Win+D', 'Option+'):
            self.assertIsNone(parse(key))

    def test_encrypted_store(self):
        path = self.root / 'session.bin'
        value = '自检数据 macOS'.encode()
        secure_store.write(path, value)
        first = path.read_bytes()
        self.assertTrue(first.startswith(secure_store.MAGIC))
        self.assertNotIn(value, first)
        self.assertEqual(secure_store.read(path), value)
        secure_store.write(path, value)
        self.assertNotEqual(path.read_bytes(), first)
        path.write_bytes(first[:-1] + bytes([first[-1] ^ 1]))
        self.assertIsNone(secure_store.read(path))

    def test_locked_keychain_preserves_originals(self):
        path = self.root / 'original.bin'
        secure_store.write(path, b'original')
        raw = path.read_bytes()
        with patch.object(config, 'CONFIG_PATH', str(self.root / 'config.json')):
            config.Settings(proxy='http://test.invalid:5432').save()
            self.assertNotIn('test.invalid', Path(config.CONFIG_PATH).read_text())
            with patch.object(macos_secrets, '_master', None), \
                    patch.object(macos_secrets, '_keychain_key', side_effect=OSError('locked')):
                with self.assertRaises(OSError):
                    secure_store.write(path, b'new')
                self.assertIsNone(secure_store.read(path))
                self.assertEqual(path.read_bytes(), raw)
                settings = config.Settings.load()
                self.assertFalse(settings.proxy)
                settings.theme = 'dark'
                settings.save()
            self.assertEqual(config.Settings.load().proxy, 'http://test.invalid:5432')
            self.assertEqual(secure_store.read(path), b'original')

    def test_pipe_key(self):
        with macos_secrets.engine_key_fd() as fd:
            key = os.read(fd, 100)
            self.assertEqual(len(key), 32)
            self.assertFalse(os.get_inheritable(fd))
            self.assertNotEqual(key, macos_secrets._derive(b'credentials-v1'))
        with self.assertRaises(OSError):
            os.fstat(fd)

    def test_runtime_selection(self):
        self.assertEqual(runtime_update._asset_name(), 'deno-x86_64-apple-darwin.zip')
        exe = self.root / 'runtime/deno'
        exe.parent.mkdir()
        exe.touch()
        (self.root / 'deno_version.txt').write_text('2.9.9')
        other = self.root / 'updated'
        meta = self.root / 'runtime.json'
        with patch.object(sys, '_MEIPASS', str(self.root), create=True), \
                patch.multiple(runtime_update, DENO=str(other), META=str(meta), _verified=None):
            self.assertEqual(runtime_update.installed_version(), '2.9.9')
            self.assertEqual(core._find_js_runtimes()['deno']['path'], str(exe))
            other.write_bytes(b'test')
            meta.write_text(json.dumps({'deno': {'version': '2.8.1'}}))
            self.assertEqual(core._find_js_runtimes()['deno']['path'], str(exe))
            meta.write_text(json.dumps({'deno': {'version': '2.10.0', 'sha256': 'invalid'}}))
            self.assertEqual(core._find_js_runtimes()['deno']['path'], str(exe))
            self.assertFalse(other.exists())
            self.assertTrue(exe.exists())

    def test_mac_release_filters(self):
        data = {'assets': [{'name': 'LinkDownloader-8.0-windows-setup.exe'},
                           {'name': 'LinkDownloader-8.1-android.apk'},
                           {'name': 'LinkDownloader-8.2-macos-arm64.zip'}]}
        self.assertEqual(app_update.DESKTOP, 'macos')
        self.assertIsNone(app_update.parse_release(data, 'macos', '1.0'))
        data['assets'].append({'name': 'LinkDownloader-3.0-macos-x86_64.zip'})
        data['body'] = '- [Windows] win\n- [macOS] mac\n- [安卓版] phone\n- all'
        release = app_update.parse_release(data, 'macos', '1.0')
        self.assertEqual(release['version'], '3.0')
        self.assertFalse(release['mirror'] or release['mirror_zip'])
        self.assertIn(app_update.MAC_REPO, release['page'])
        self.assertEqual(release['sections'][0]['items'], ['mac', 'all'])
        self.assertIsNone(app_update.parse_release(data, 'macos', '3.0'))

    def test_no_mac_release(self):
        with patch.object(app_update, '_opener') as opener:
            http = opener.return_value.open
            http.side_effect = urllib.error.HTTPError('', 404, '', {}, None)
            self.assertIsNone(app_update.check('macos'))
            self.assertIn(app_update.MAC_REPO, http.call_args.args[0].full_url)
            http.side_effect = urllib.error.HTTPError('', 503, '', {}, None)
            with self.assertRaises(urllib.error.HTTPError):
                app_update.check('macos')

    def test_mac_help(self):
        entries = help_guide.TOUR + help_guide.USAGE + help_guide.FAQ
        text = '\n'.join(' '.join(item) for item in help_guide.items(entries, 'mac'))
        self.assertNotRegex(text, r'Windows|\.exe|%APPDATA%|C:/Users|Ctrl\+Alt\+D')
        for word in ('~/Downloads', '钥匙串', 'Ctrl+Option+D', '⌘Q', 'API ID'):
            self.assertIn(word, text)


if __name__ == '__main__':
    unittest.main()
