"""Mac 菜单栏、Dock 与下载时的空闲睡眠管理。只在 Qt Cocoa 窗口中安装。"""
import ctypes as ct

from PySide6.QtCore import QEvent, QObject, QTimer, Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QApplication

from . import APP_NAME


def prevent_idle_sleep():
    """活跃任务每 20 秒调用。25 秒后由系统释放，界面无响应也不会一直阻止自动睡眠。"""
    if QApplication.platformName() != 'cocoa':
        return
    base = '/System/Library/Frameworks/'
    cf = ct.CDLL(base + 'CoreFoundation.framework/CoreFoundation')
    io = ct.CDLL(base + 'IOKit.framework/IOKit')
    ptr = ct.c_void_p
    create = cf.CFStringCreateWithCString
    create.argtypes, create.restype = [ptr, ct.c_char_p, ct.c_uint32], ptr
    cf.CFRelease.argtypes, cf.CFRelease.restype = [ptr], None
    request = io.IOPMAssertionCreateWithDescription
    request.argtypes = [ptr, ptr, ptr, ptr, ptr, ct.c_double, ptr, ct.POINTER(ct.c_uint32)]
    strings = [create(None, s.encode(), 0x08000100) for s in
               ('PreventUserIdleSystemSleep', APP_NAME + '正在下载或处理文件', 'TimeoutActionRelease')]
    try:
        if all(strings):
            kind, reason, release = strings
            status = request(kind, reason, None, None, None, 25, release, ct.byref(ct.c_uint32()))
            if status:
                raise OSError(f'IOPMAssertion {status}')
    finally:
        for item in strings:
            if item:
                cf.CFRelease(item)


class _ApplicationEvents(QObject):
    def eventFilter(self, obj, event):
        win = self.parent()
        if obj is QApplication.instance() and not getattr(win, '_shutting_down', False):
            if event.type() == QEvent.Type.ApplicationActivate and not win.isVisible():
                QTimer.singleShot(0, win._show_from_tray)
            elif event.type() == QEvent.Type.Quit:
                # 从 Dock 退出也走主窗口的未完成任务确认。
                win._quit()
                if not getattr(win, '_shutting_down', False):
                    event.ignore()
                    return True
        return False


def install(window):
    bar = window.menuBar()
    bar.setNativeMenuBar(True)

    def action(menu, text, slot, shortcut=None, role=QAction.MenuRole.NoRole):
        item = QAction(text, menu)
        item.setMenuRole(role)
        if shortcut:
            item.setShortcut(QKeySequence(shortcut))
            item.setShortcutContext(Qt.ApplicationShortcut)
        item.triggered.connect(lambda checked=False: slot())
        menu.addAction(item)

    def show(callback):
        def run():
            if not window.isVisible() or window.isMinimized():
                window._show_from_tray()
            callback()
        return run

    file_menu = bar.addMenu('文件')
    action(file_menu, '关于' + APP_NAME, show(lambda: window._open_settings('about')), role=QAction.AboutRole)
    action(file_menu, '设置…', show(window._open_settings), 'Ctrl+,', QAction.PreferencesRole)
    action(file_menu, '退出' + APP_NAME, window._quit, 'Ctrl+Q', QAction.QuitRole)
    action(file_menu, '解析新链接', show(window._new_parse), 'Ctrl+L')
    action(file_menu, '解析剪贴板里的链接', window._hotkey_parse, 'Ctrl+Shift+V')
    file_menu.addSeparator()
    action(file_menu, '打开下载文件夹', window._open_dir, 'Ctrl+Shift+O')
    action(file_menu, '关闭窗口', window.close, 'Ctrl+W')

    view_menu = bar.addMenu('显示')
    action(view_menu, '搜索…', show(window._open_search), 'Ctrl+K')
    action(view_menu, '下载任务', show(lambda: window._go('tasks')), 'Ctrl+J')
    action(view_menu, '历史记录', show(lambda: window._go('history')), 'Ctrl+Y')
    view_menu.addSeparator()
    action(view_menu, '显示主窗口', window._show_from_tray)
    action(view_menu, '最小化', window.showMinimized, 'Ctrl+M')
    help_menu = bar.addMenu('帮助')
    action(help_menu, '新手帮助', show(lambda: window._open_settings('help')))
    action(help_menu, '查看日志', show(lambda: window._go('log')))
    events = _ApplicationEvents(window)
    QApplication.instance().installEventFilter(events)
