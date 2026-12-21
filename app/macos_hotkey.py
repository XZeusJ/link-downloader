"""macOS 全局快捷键。向系统注册单个组合键，无需监听键盘或辅助功能权限。"""
import ctypes as ct

# HIToolbox/Events.h 中的 ANSI 物理键码和 F1～F12。
_CODES = dict(zip('ABCDEFGHIJKLMNOPQRSTUVWXYZ', (
    0, 11, 8, 2, 14, 3, 5, 4, 34, 38, 40, 37, 46, 45, 31, 35, 12, 15, 1, 17, 32, 9, 13, 7, 16, 6)))
_CODES.update(zip('0123456789', (29, 18, 19, 20, 21, 23, 22, 26, 28, 25)))
_CODES.update((f'F{n}', code) for n, code in enumerate((122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111), 1))
_MODS = {'cmd': 256, 'command': 256, 'shift': 512, 'option': 2048, 'alt': 2048, 'ctrl': 4096, 'control': 4096}
_SIGNATURE = int.from_bytes(b'Lnkr', 'big')
_u32, _ptr = ct.c_uint32, ct.c_void_p
_Callback = ct.CFUNCTYPE(ct.c_int32, _ptr, _ptr, _ptr)


class _HotKeyID(ct.Structure):
    _fields_ = [('signature', _u32), ('id', _u32)]


def parse(seq):
    parts = [p.strip().lower() for p in (seq or '').split('+')]
    code = _CODES.get(parts[-1].upper())
    mods = 0
    for name in parts[:-1]:
        if name not in _MODS:
            return None
        mods |= _MODS[name]
    return (mods, code) if code is not None and mods & ~_MODS['shift'] else None


class MacHotkey:
    def __init__(self, activated):
        api = ct.CDLL('/System/Library/Frameworks/Carbon.framework/Carbon')
        api.GetApplicationEventTarget.restype = _ptr
        api.GetEventParameter.argtypes = [_ptr, _u32, _u32, _ptr, _u32, _ptr, _ptr]
        api.RegisterEventHotKey.argtypes = [_u32, _u32, _HotKeyID, _ptr, _u32, ct.POINTER(_ptr)]
        api.UnregisterEventHotKey.argtypes = [_ptr]
        api.InstallEventHandler.argtypes = [_ptr, _Callback, _u32, _ptr, _ptr, ct.POINTER(_ptr)]
        api.RemoveEventHandler.argtypes = [_ptr]
        self.api = api
        self.target = api.GetApplicationEventTarget()
        self.handler, self.key = _ptr(), _ptr()

        @_Callback
        def pressed(_next, event, _data):
            key = _HotKeyID()
            err = api.GetEventParameter(event, int.from_bytes(b'----', 'big'), int.from_bytes(b'hkid', 'big'),
                                        None, ct.sizeof(key), None, ct.byref(key))
            if err or key.signature != _SIGNATURE or key.id != 1:
                return -9874  # eventNotHandledErr
            activated.emit()
            return 0
        self._callback = pressed  # 保持回调存活直到注销

    def register(self, mods, code):
        event = (_u32 * 2)(int.from_bytes(b'keyb', 'big'), 5)  # kEventHotKeyPressed
        if self.api.InstallEventHandler(self.target, self._callback, 1, event, None, ct.byref(self.handler)):
            return False
        if self.api.RegisterEventHotKey(code, mods, _HotKeyID(_SIGNATURE, 1), self.target, 0, ct.byref(self.key)):
            self.unregister()
            return False
        return True

    def unregister(self):
        if self.key:
            self.api.UnregisterEventHotKey(self.key)
            self.key = _ptr()
        if self.handler:
            self.api.RemoveEventHandler(self.handler)
            self.handler = _ptr()
