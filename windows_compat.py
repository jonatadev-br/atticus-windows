"""Compatibilidade Windows para atticus.py.

No macOS, Atticus guarda estado em ~/Library/... e usa fcntl para locks.
No Windows, usamos %LOCALAPPDATA%/Atticus e msvcrt para locks de arquivo.
Este module é importado por atticus.py quando detecta Windows (os.name == 'nt').
"""

import os
import sys
import platform

IS_WINDOWS = os.name == 'nt'

if IS_WINDOWS:
    import msvcrt
    import ctypes
    from ctypes import wintypes

    # === Caminhos Windows ===
    # %LOCALAPPDATA% / Atticus  (equivalente de ~/Library/Application Support)
    LOCALAPPDATA = os.environ.get('LOCALAPPDATA') or os.path.expanduser(r'~\AppData\Local')
    ATTICUS_DIR = os.path.join(LOCALAPPDATA, 'Atticus')
    # Cache de bytecode
    PYCACHE_DIR = os.path.join(ATTICUS_DIR, 'Cache')
    # Arquivo de perfil / memória
    ME_FILE = os.path.join(ATTICUS_DIR, 'me.json')
    # Settings
    PREFS = os.path.join(ATTICUS_DIR, 'settings.json')
    # Log
    LOG_DIR = ATTICUS_DIR
else:
    # macOS / Linux: comportamento original
    PYCACHE_DIR = os.path.expanduser('~/Library/Caches/Atticus')
    ATTICUS_DIR = os.path.expanduser('~/.config/atticus')
    ME_FILE = os.path.join(ATTICUS_DIR, 'me.json')
    PREFS = os.path.join(ATTICUS_DIR, 'settings.json')
    LOG_DIR = ATTICUS_DIR


def ensure_dirs():
    """Cria as pastas do Atticus com permissões restritas."""
    for d in (ATTICUS_DIR, PYCACHE_DIR, LOG_DIR):
        os.makedirs(d, exist_ok=True)


def locked_file(path, mode='a'):
    """Abre um arquivo com lock exclusivo (cross-platform).

    macOS/Linux: fcntl.flock
    Windows: msvcrt.locking (segmento de 1 byte para lock exclusivo)
    """
    if IS_WINDOWS:
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o600)
        fd_lock(fd, exclusive=True, non_blocking=False)
        return os.fdopen(fd, mode)
    else:
        import fcntl
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        return os.fdopen(fd, 'a')


def unlock_file(f):
    """Libera o lock de um arquivo aberto via locked_file."""
    if IS_WINDOWS:
        try:
            fd_unlock(f.fileno())
        except OSError:
            pass
        f.close()
    else:
        import fcntl
        try:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        f.close()


# --- Lock em nível de descritor de arquivo (fd) ----------------------------

def fd_lock(fd, exclusive=True, non_blocking=False):
    """Bloqueia um descritor de arquivo (cross-platform).

    macOS/Linux: fcntl.flock
    Windows: msvcrt.locking (1 byte)
    """
    if IS_WINDOWS:
        # msvcrt.locking opera em um segmento de 1 byte a partir da posição atual
        if non_blocking:
            flag = msvcrt.LK_NBLCK if exclusive else msvcrt.LK_NBRLCK
        else:
            flag = msvcrt.LK_LOCK if exclusive else msvcrt.LK_RLCK
        msvcrt.locking(fd, flag, 1)
    else:
        import fcntl
        flag = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
        if non_blocking:
            flag |= fcntl.LOCK_NB
        fcntl.flock(fd, flag)


def fd_unlock(fd):
    """Libera o lock de um descritor de arquivo."""
    if IS_WINDOWS:
        try:
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
    else:
        import fcntl
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            pass


def win32_shell_open(target):
    """Abre um arquivo/app no Windows (equivalente de `open` do macOS)."""
    if not IS_WINDOWS:
        return
    try:
        ctypes.windll.shell32.ShellExecuteW(None, 'open', str(target), None, None, 1)
    except Exception:
        pass


def win32_get_special_folder(csidl):
    """Retorna uma pasta especial do Windows (CSIDL)."""
    if not IS_WINDOWS:
        return None
    try:
        buf = ctypes.create_unicode_buffer(ctypes.wintypes.MAX_PATH)
        ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf)
        return buf.value
    except Exception:
        return None


# CSIDL constants
CSIDL_APPDATA = 26      # %APPDATA%
CSIDL_LOCAL_APPDATA = 28  # %LOCALAPPDATA%


# --- fchmod (não existe no Windows) ----------------------------------------

def fchmod(fd, mode):
    """muda permissões de um descritor (cross-platform). No Windows é no-op."""
    if IS_WINDOWS:
        return  # Windows não tem fchmod; permissões são manejadas pelo ACL
    os.fchmod(fd, mode)


# --- select.poll (não existe no Windows) -----------------------------------

class Poller:
    """Wrapper em torno de select.select que imita select.poll no Windows."""
    def __init__(self):
        self._fds = []

    def register(self, fd, flags):
        self._fds.append(fd)

    def poll(self, timeout=None):
        # timeout em milissegundos -> select usa segundos
        import select as _sel
        if timeout is None:
            to = None
        else:
            to = timeout / 1000.0
        readable, _, _ = _sel.select(self._fds, [], [], to)
        return [(fd, _sel.POLLIN) for fd in readable]


# --- Abrir arquivo com modo e permissão (Windows-safe) ---------------------

def open_exclusive(path, mode='r+b'):
    """Abre arquivo com lock exclusivo, criando se necessário."""
    if IS_WINDOWS:
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
        fd_lock(fd, exclusive=True, non_blocking=False)
        return os.fdopen(fd, mode)
    else:
        import fcntl
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        return os.fdopen(fd, mode)
