"""macOS 登录信息。钥匙串只存随机主密钥，网站和网盘使用不同的派生密钥。"""
import ctypes as ct
import os
import threading
from contextlib import contextmanager

from Cryptodome.Cipher import AES
from Cryptodome.Hash import SHA256
from Cryptodome.Protocol.KDF import HKDF

_SERVICE = b'io.github.XZeusJ.LinkDownloader'
_ACCOUNT = b'local-data-v1'
_NOT_FOUND, _DUPLICATE = -25300, -25299
_master = None
_lock = threading.Lock()


def _keychain_key():
    # 直接调用 Security.framework，密钥不经过命令行，也不会出现在进程参数中。
    api = ct.CDLL('/System/Library/Frameworks/Security.framework/Security')
    ptr, size, text = ct.c_void_p, ct.c_uint32, ct.c_char_p
    fields = [ptr, size, text, size, text]
    args = (None, len(_SERVICE), _SERVICE, len(_ACCOUNT), _ACCOUNT)
    find = api.SecKeychainFindGenericPassword
    find.argtypes = fields + [ct.POINTER(size), ct.POINTER(ptr), ptr]
    add = api.SecKeychainAddGenericPassword
    add.argtypes = fields + [size, ptr, ptr]
    free = api.SecKeychainItemFreeContent
    free.argtypes = [ptr, ptr]
    length, data = size(), ptr()
    status = find(*args, ct.byref(length), ct.byref(data), None)
    if status == _NOT_FOUND:
        key = os.urandom(32)
        status = add(*args, len(key), key, None)
        if status == 0:
            return key
        if status == _DUPLICATE:  # 另一个进程先创建了，读回同一把密钥。
            status = find(*args, ct.byref(length), ct.byref(data), None)
    if status:
        raise OSError(f'无法访问 macOS 钥匙串（{status}），请解锁登录钥匙串并允许本应用访问')
    try:
        if length.value != 32 or not data.value:
            raise OSError('钥匙串里的本机密钥格式不正确，未覆盖原件')
        return ct.string_at(data, length.value)
    finally:
        free(None, data)


def _derive(context):
    global _master
    with _lock:
        if _master is None:
            _master = _keychain_key()
    return HKDF(_master, 32, _SERVICE, SHA256, context=context)


def encrypt(data):
    nonce = os.urandom(12)
    cipher = AES.new(_derive(b'credentials-v1'), AES.MODE_GCM, nonce=nonce)
    ciphertext, tag = cipher.encrypt_and_digest(data)
    return nonce + tag + ciphertext


def decrypt(blob):
    if len(blob) < 28:
        raise ValueError('登录信息不完整')
    cipher = AES.new(_derive(b'credentials-v1'), AES.MODE_GCM, nonce=blob[:12])
    return cipher.decrypt_and_verify(blob[28:], blob[12:28])


@contextmanager
def engine_key_fd():
    """只把网盘密钥通过匿名管道传给这个子进程，环境变量里只存描述符编号。"""
    key = _derive(b'pan-engine-v1')
    reader, writer = os.pipe()
    try:
        with os.fdopen(writer, 'wb') as f:
            f.write(key)
        yield reader
    finally:
        os.close(reader)
