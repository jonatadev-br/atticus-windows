#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""atticus_brain.py — o cérebro do Atticus no Windows.

Sem dependências externas obrigatórias (só a biblioteca padrão; Pillow é
opcional para captura de tela). Recebe o texto do overlay, decide se é um
comando do Windows ou uma pergunta, executa/consulta e devolve a resposta.

Protocolo:
    python atticus_brain.py --ask "texto"     -> imprime a resposta (texto)
    python atticus_brain.py --json            -> lê {"text": "..."} do stdin
                                                 e imprime {"ok":..,"answer":..}
    python atticus_brain.py --selftest        -> checagens offline

Configuração (opcional): %LOCALAPPDATA%\\Atticus\\settings.json
    {
      "llm": {"baseUrl": "https://api.openai.com/v1", "apiKey": "...", "model": "gpt-4o-mini"},
      "user": {"name": "Jonatã"},
      "voice": {"speak": true},
      "freeFallback": true,
      "autoStart": false
    }
"""

import ast
import ctypes
import ctypes.wintypes as wt
import datetime as dt
import json
import logging
import math
import os
import re
import subprocess
import sys
import threading

import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

# Alguns provedores do Windows resolvem IPv6 primeiro e o IPv6 do provedor
# fica preto: cada requisição HTTP espera o timeout antes de cair para IPv4.
# Forçar IPv4 aqui deixa as respostas ~50x mais rápidas nesta rede. Desligável
# com ATTICUS_KEEP_IPV6=1.
if os.name == "nt" and not os.environ.get("ATTICUS_KEEP_IPV6"):
    try:
        import socket as _socket

        _getaddrinfo = _socket.getaddrinfo

        def _ipv4_only(host, port, family=0, type=0, proto=0, flags=0):
            return _getaddrinfo(host, port, _socket.AF_INET, type, proto, flags)

        _socket.getaddrinfo = _ipv4_only
    except Exception:  # nunca impede o app de abrir
        pass

VERSION = "1.0.0"

APPDATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local"), "Atticus")
SETTINGS_FILE = os.path.join(APPDATA_DIR, "settings.json")
HISTORY_FILE = os.path.join(APPDATA_DIR, "history.json")
MEMORY_FILE = os.path.join(APPDATA_DIR, "memory.json")
NOTES_FILE = os.path.join(APPDATA_DIR, "notes.md")
LOG_FILE = os.path.join(APPDATA_DIR, "brain.log")

DEFAULT_SETTINGS = {
    "llm": {"baseUrl": "", "apiKey": "", "model": ""},
    "user": {"name": ""},
    "voice": {"speak": True},
    "freeFallback": True,
}

USER_AGENT = f"Atticus-Windows/{VERSION}"

os.makedirs(APPDATA_DIR, exist_ok=True)
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    encoding="utf-8",
)
log = logging.getLogger("atticus")


# --------------------------------------------------------------------------
# Texto e configuração
# --------------------------------------------------------------------------

def strip_accents(text):
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def norm(text):
    """Minúsculas, sem acentos, espaços normalizados e pontuação de borda removida."""
    text = strip_accents(str(text or "")).lower()
    text = re.sub(r"\s+", " ", text).strip()
    return text.strip(" .,!?;:")


def clean(text):
    """Normaliza espaços por linha, preservando quebras de linha úteis na resposta."""
    text = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


def save_json(path, data):
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except OSError as exc:
        log.warning("save_json %s: %s", path, exc)


def settings():
    loaded = load_json(SETTINGS_FILE, {})
    merged = {}
    for key, value in DEFAULT_SETTINGS.items():
        if isinstance(value, dict):
            merged[key] = {**value, **(loaded.get(key) if isinstance(loaded.get(key), dict) else {})}
        else:
            merged[key] = loaded.get(key, value)
    return merged


def save_settings(data):
    save_json(SETTINGS_FILE, data)


def history():
    data = load_json(HISTORY_FILE, [])
    return data if isinstance(data, list) else []


def remember_turn(question, answer_text):
    rows = history()[-40:]
    rows.append({"q": clean(question)[:2000], "a": clean(answer_text)[:4000], "t": int(time.time())})
    save_json(HISTORY_FILE, rows[-40:])


def memory():
    data = load_json(MEMORY_FILE, {})
    return data if isinstance(data, dict) else {}


def save_memory(data):
    save_json(MEMORY_FILE, data)


# --------------------------------------------------------------------------
# API do Windows (ctypes) — sem PowerShell no caminho crítico
# --------------------------------------------------------------------------

try:
    user32 = ctypes.windll.user32
    shell32 = ctypes.windll.shell32
    kernel32 = ctypes.windll.kernel32
except AttributeError:  # não-Windows: mantém importável para testes
    user32 = shell32 = kernel32 = None


VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF
VK_MEDIA_NEXT = 0xB0
VK_MEDIA_PREV = 0xB1
VK_MEDIA_STOP = 0xB2
VK_MEDIA_PLAY_PAUSE = 0xB3

SW_MINIMIZE = 6
SW_MAXIMIZE = 3
SW_RESTORE = 9
WM_CLOSE = 0x0010


def key(vk, times=1):
    if not user32:
        return
    for _ in range(max(1, min(times, 50))):
        user32.keybd_event(vk, 0, 0, 0)
        user32.keybd_event(vk, 0, 2, 0)
        time.sleep(0.03)


def list_windows():
    """(hwnd, título) das janelas visíveis com título."""
    if not user32:
        return []
    rows = []
    proto = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def _cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value.strip()
                if title:
                    rows.append((hwnd, title))
        return True

    user32.EnumWindows(proto(_cb), 0)
    return rows


def find_windows(query):
    q = norm(query)
    if not q:
        return []
    hits = []
    for hwnd, title in list_windows():
        t = norm(title)
        if q in t or t in q:
            hits.append((hwnd, title))
    return hits


def window_action(query, action):
    hits = find_windows(query)
    if not hits:
        return None
    # prefere a primeira janela cujo título realmente contém o termo
    q = norm(query)
    hits.sort(key=lambda row: 0 if q in norm(row[1]) else 1)
    hwnd, title = hits[0]
    if action == "minimize":
        user32.ShowWindow(hwnd, SW_MINIMIZE)
        return f"Minimizei “{title}”."
    if action == "maximize":
        user32.ShowWindow(hwnd, SW_MAXIMIZE)
        return f"Maximizei “{title}”."
    if action == "restore":
        user32.ShowWindow(hwnd, SW_RESTORE)
        return f"Restaurei “{title}”."
    if action == "focus":
        user32.ShowWindow(hwnd, SW_RESTORE)
        user32.SetForegroundWindow(hwnd)
        return f"Trouxe “{title}” para frente."
    if action == "close":
        user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        return f"Fechei “{title}”."
    return None


def minimize_all():
    """Mostra a área de trabalho (equivalente a Win+D, sem atalho de teclado)."""
    if not shell32:
        return False
    try:
        shell32.ShellExecuteW(None, "open", "shell:::{3080F90D-D7AD-11D9-BD98-0000947B0257}", None, None, 1)
        return True
    except OSError:
        return False


def open_target(target):
    """Abre URL, arquivo, pasta ou app registrado no Windows."""
    target = str(target).strip().strip('"')
    if not target:
        raise ValueError("alvo vazio")
    if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) and not re.match(r"^[a-z]:[\\/]", target, re.I):
        os.startfile(target)  # protocolo: https:, ms-settings:, spotify:, etc.
        return
    if os.path.exists(target):
        os.startfile(target)
        return
    try:
        os.startfile(target)  # nome registrado (notepad, calc, explorer...)
    except OSError:
        subprocess.Popen(target, shell=False)


def clipboard_set(text):
    if not user32 or not kernel32:
        return False
    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002
    data = str(text)

    kernel32.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    user32.OpenClipboard.argtypes = [wt.HWND]
    user32.SetClipboardData.argtypes = [wt.UINT, ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p

    if not user32.OpenClipboard(None):
        return False
    handle = None
    try:
        user32.EmptyClipboard()
        size = (len(data) + 1) * ctypes.sizeof(ctypes.c_wchar)
        handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, size)
        if not handle:
            return False
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            return False
        source = ctypes.create_unicode_buffer(data)
        ctypes.memmove(pointer, ctypes.addressof(source), size)
        kernel32.GlobalUnlock(handle)
        if user32.SetClipboardData(CF_UNICODETEXT, handle):
            handle = None  # agora pertence ao Windows
            return True
        return False
    finally:
        if handle:
            kernel32.GlobalFree(handle)
        user32.CloseClipboard()


def screenshot():
    """Salva um PNG em Pictures\\Atticus e abre. Pillow se existir; senão PowerShell."""
    folder = os.path.join(os.path.expanduser("~"), "Pictures", "Atticus")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, dt.datetime.now().strftime("captura-%Y%m%d-%H%M%S.png"))
    try:
        from PIL import ImageGrab  # type: ignore

        ImageGrab.grab(all_screens=True).save(path, "PNG")
    except Exception:
        script = (
            "Add-Type -AssemblyName System.Windows.Forms,System.Drawing;"
            "$b=[System.Windows.Forms.SystemInformation]::VirtualScreen;"
            "$bmp=New-Object System.Drawing.Bitmap $b.Width,$b.Height;"
            "$g=[System.Drawing.Graphics]::FromImage($bmp);"
            "$g.CopyFromScreen($b.Left,$b.Top,0,0,$bmp.Size);"
            f"$bmp.Save('{path}',[System.Drawing.Imaging.ImageFormat]::Png)"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", script],
                       capture_output=True, timeout=25, creationflags=0x08000000)
    if os.path.exists(path):
        try:
            os.startfile(path)
        except OSError:
            pass
        return path
    return None


# --------------------------------------------------------------------------
# Automação de mouse (Windows API via ctypes) — nova funcionalidade
# --------------------------------------------------------------------------

if user32:
    # Flags de SendInput / mouse_event
    MOUSEEVENTF_MOVE = 0x0001
    MOUSEEVENTF_LEFTDOWN = 0x0002
    MOUSEEVENTF_LEFTUP = 0x0004
    MOUSEEVENTF_RIGHTDOWN = 0x0008
    MOUSEEVENTF_RIGHTUP = 0x0010
    MOUSEEVENTF_MIDDLEDOWN = 0x0020
    MOUSEEVENTF_MIDDLEUP = 0x0040
    MOUSEEVENTF_ABSOLUTE = 0x8000
    MOUSEEVENTF_WHEEL = 0x0800

    # Structs para SendInput
    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", ctypes.c_long),
            ("dy", ctypes.c_long),
            ("mouseData", ctypes.c_ulong),
            ("dwFlags", ctypes.c_ulong),
            ("time", ctypes.c_ulong),
            ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
        ]

    class _INPUT(ctypes.Structure):
        class _UNION(ctypes.Union):
            _fields_ = [("mi", _MOUSEINPUT)]

        _anonymous_ = ("_union",)
        _fields_ = [("type", ctypes.c_ulong), ("_union", _UNION)]

    def _send_input(*inputs):
        """Envia uma lista de estruturas INPUT para a API do Windows."""
        n_inputs = len(inputs)
        array = (_INPUT * n_inputs)(*inputs)
        size = ctypes.sizeof(_INPUT)
        user32.SendInput(n_inputs, ctypes.byref(array), size)

    def _abs_coord(x, y):
        """Converte coordenadas de tela para coordenadas absolutas (0-65535)."""
        sx = user32.GetSystemMetrics(0)  # largura da tela
        sy = user32.GetSystemMetrics(1)  # altura da tela
        ax = int(x * 65535 / sx) if sx else 0
        ay = int(y * 65535 / sy) if sy else 0
        return ax, ay

    def get_cursor_pos():
        """Retorna (x, y) da posição atual do cursor do mouse."""
        pt = ctypes.wintypes.POINT()
        if user32.GetCursorPos(ctypes.byref(pt)):
            return pt.x, pt.y
        return None

    def mouse_move(x, y):
        """Move o cursor para a posição absoluta (x, y) em pixels da tela."""
        ax, ay = _abs_coord(x, y)
        inp = _INPUT()
        inp.type = 0  # INPUT_MOUSE
        inp._union.mi.dx = ax
        inp._union.mi.dy = ay
        inp._union.mi.mouseData = 0
        inp._union.mi.dwFlags = MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE
        inp._union.mi.time = 0
        inp._union.mi.dwExtraInfo = None
        _send_input(inp)
        return f"Mouse movido para ({x}, {y})."

    def mouse_click(x=None, y=None, button="left", clicks=1):
        """Clica (ou move+clica) na posição (x, y). button: left|right|middle."""
        if x is not None and y is not None:
            mouse_move(x, y)
            time.sleep(0.05)
        down_flag = {"left": MOUSEEVENTF_LEFTDOWN,
                     "right": MOUSEEVENTF_RIGHTDOWN,
                     "middle": MOUSEEVENTF_MIDDLEDOWN}[button]
        up_flag = {"left": MOUSEEVENTF_LEFTUP,
                   "right": MOUSEEVENTF_RIGHTUP,
                   "middle": MOUSEEVENTF_MIDDLEUP}[button]
        for _ in range(max(1, min(clicks, 10))):
            inp_down = _INPUT()
            inp_down.type = 0
            inp_down._union.mi.dx = 0
            inp_down._union.mi.dy = 0
            inp_down._union.mi.mouseData = 0
            inp_down._union.mi.dwFlags = down_flag
            inp_down._union.mi.time = 0
            inp_down._union.mi.dwExtraInfo = None
            inp_up = _INPUT()
            inp_up.type = 0
            inp_up._union.mi.dx = 0
            inp_up._union.mi.dy = 0
            inp_up._union.mi.mouseData = 0
            inp_up._union.mi.dwFlags = up_flag
            inp_up._union.mi.time = 0
            inp_up._union.mi.dwExtraInfo = None
            _send_input(inp_down, inp_up)
            time.sleep(0.06)
        pos = get_cursor_pos() or (x, y)
        return f"Clique({button} x{clicks}) em {pos} executado."

    def mouse_drag(x1, y1, x2, y2, button="left"):
        """Arrasta o mouse de (x1, y1) para (x2, y2) com o botão pressionado."""
        mouse_move(x1, y1)
        time.sleep(0.05)
        down_flag = {"left": MOUSEEVENTF_LEFTDOWN,
                     "right": MOUSEEVENTF_RIGHTDOWN,
                     "middle": MOUSEEVENTF_MIDDLEDOWN}[button]
        up_flag = {"left": MOUSEEVENTF_LEFTUP,
                   "right": MOUSEEVENTF_RIGHTUP,
                   "middle": MOUSEEVENTF_MIDDLEUP}[button]
        inp_down = _INPUT()
        inp_down.type = 0
        inp_down._union.mi.dwFlags = down_flag
        inp_down._union.mi.dwExtraInfo = None
        inp_move = _INPUT()
        inp_move.type = 0
        ax, ay = _abs_coord(x2, y2)
        inp_move._union.mi.dx = ax
        inp_move._union.mi.dy = ay
        inp_move._union.mi.dwFlags = MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE
        inp_move._union.mi.dwExtraInfo = None
        inp_up = _INPUT()
        inp_up.type = 0
        inp_up._union.mi.dwFlags = up_flag
        inp_up._union.mi.dwExtraInfo = None
        _send_input(inp_down, inp_move, inp_up)
        time.sleep(0.05)
        return f"Arrastou de ({x1},{y1}) para ({x2},{y2}) com botão {button}."

    def mouse_scroll(clicks):
        """Roda a roda do mouse (positivo = cima, negativo = baixo)."""
        inp = _INPUT()
        inp.type = 0
        inp._union.mi.dx = 0
        inp._union.mi.dy = 0
        inp._union.mi.mouseData = clicks
        inp._union.mi.dwFlags = MOUSEEVENTF_WHEEL
        inp._union.mi.time = 0
        inp._union.mi.dwExtraInfo = None
        _send_input(inp)
        return f"Roda do mouse movida {clicks}."

else:
    get_cursor_pos = mouse_move = mouse_click = mouse_drag = mouse_scroll = None


def draw_ball_in_paint():
    """Abre o Paint e tenta desenhar uma bola (círculo) usando automação de mouse.

    As coordenadas são aproximadas para uma tela 1366x768 ou similar. Se a tela
    for diferente, a bola pode ficar fora do lugar — use 'mova o mouse' + 'clique'
    + 'arraste' para ajustar manualmente.
    """
    if not user32:
        return "Automação de mouse não disponível neste sistema."

    # Abre o Paint
    open_target("mspaint")
    time.sleep(2.5)

    sx = user32.GetSystemMetrics(0)
    sy = user32.GetSystemMetrics(1)

    # Posições aproximadas da interface do Paint (Windows 10/11, tela padrão)
    # Ferramenta Elipse: geralmente na faixa de pincéis/forms, perto da esquerda
    ellipse_x = int(sx * 0.10)
    ellipse_y = int(sy * 0.16)

    # Centro da área de desenho e raio da bola
    center_x = int(sx * 0.45)
    center_y = int(sy * 0.55)
    radius = int(min(sx, sy) * 0.12)

    try:
        # Clica na ferramenta Elipse
        mouse_click(ellipse_x, ellipse_y, "left", 1)
        time.sleep(0.4)

        # Arraste com SHIFT pressionado para desenhar círculo perfeito
        # Segura SHIFT
        inp_shift_down = _INPUT()
        inp_shift_down.type = 1  # INPUT_KEYBOARD
        inp_shift_down._union.ki = _KEYBDINPUT(0xA0, 0, 0, 0, None)  # VK_LSHIFT
        _send_input(inp_shift_down)
        time.sleep(0.1)

        # Arrasta do canto superior esquerdo para o inferior direito do círculo
        mouse_drag(
            center_x - radius, center_y - radius,
            center_x + radius, center_y + radius,
            "left",
        )

        # Solta SHIFT
        inp_shift_up = _INPUT()
        inp_shift_up.type = 1
        inp_shift_up._union.ki = _KEYBDINPUT(0xA0, 0, 0x0002, 0, None)  # KEYEVENTF_KEYUP
        _send_input(inp_shift_up)
        time.sleep(0.2)

        return (
            "Abra o Paint e tentei desenhar uma bola com a ferramenta Elipse. "
            "Se não apareceu, use os comandos 'mova o mouse', 'clique' e 'arraste' "
            "para ajustar as coordenadas da sua tela."
        )
    except Exception as exc:
        log.warning("draw_ball_in_paint falhou: %s", exc)
        return "Não consegui desenhar a bola automaticamente. Use 'mova o mouse', 'clique' e 'arraste'."


# Struct de teclado para SHIFT (usado por draw_ball_in_paint)
class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_ushort),
        ("wScan", ctypes.c_ushort),
        ("dwFlags", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
        ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
    ]


# --------------------------------------------------------------------------
# Inteligência do mouse — nomes de posições, macros, desenho avançado,
# contexto de janela ativa e reconhecimento de tela (OCR)
# --------------------------------------------------------------------------

MOUSE_POSITIONS_FILE = os.path.join(APPDATA_DIR, "mouse_positions.json")
MOUSE_MACROS_FILE = os.path.join(APPDATA_DIR, "mouse_macros.json")


# -------------------- 1. Nomes de posições de tela ------------------------

def load_mouse_positions():
    return load_json(MOUSE_POSITIONS_FILE, {})


def save_mouse_positions(data):
    save_json(MOUSE_POSITIONS_FILE, data)


def save_mouse_position(name, x, y):
    """Guarda uma posição da tela com um nome amigável."""
    data = load_mouse_positions()
    data[str(name).strip()] = {"x": int(x), "y": int(y)}
    save_mouse_positions(data)
    return f"Posição “{name}” salva em ({x}, {y})."


def get_mouse_position(name):
    data = load_mouse_positions()
    pos = data.get(str(name).strip())
    if not pos:
        return None
    return pos["x"], pos["y"]


def list_mouse_positions():
    data = load_mouse_positions()
    if not data:
        return "Você ainda não salvou nenhuma posição de tela."
    lines = [f"• {k}: ({v['x']}, {v['y']})" for k, v in data.items()]
    return "Posições salvas:\n" + "\n".join(lines)


def remove_mouse_position(name):
    data = load_mouse_positions()
    key = str(name).strip()
    if key not in data:
        return f"Não achei a posição “{name}”."
    del data[key]
    save_mouse_positions(data)
    return f"Posição “{name}” removida."


def click_position(name, button="left", clicks=1):
    """Clica em uma posição salva pelo nome."""
    if not mouse_click:
        return "Automação de mouse não disponível neste sistema."
    pos = get_mouse_position(name)
    if not pos:
        return f"Não achei a posição “{name}”. Salve com “salve esta posição como {name}”."
    return mouse_click(pos[0], pos[1], button, clicks)


def move_position(name):
    """Move o mouse para uma posição salva pelo nome."""
    if not mouse_move:
        return "Automação de mouse não disponível neste sistema."
    pos = get_mouse_position(name)
    if not pos:
        return f"Não achei a posição “{name}”."
    return mouse_move(pos[0], pos[1])


# -------------------- 2. Macros / sequências ------------------------------

def load_mouse_macros():
    return load_json(MOUSE_MACROS_FILE, {})


def save_mouse_macros(data):
    save_json(MOUSE_MACROS_FILE, data)


def record_macro(name, actions):
    """Grava uma sequência de ações do mouse.
    actions: lista de dicts com campos tipo ("move","click","drag","scroll","wait"),
             x, y, x2, y2, button, clicks, delay_segundos.
    """
    data = load_mouse_macros()
    data[str(name).strip()] = {"actions": actions, "created": dt.datetime.now().isoformat()}
    save_mouse_macros(data)
    return f"Macro “{name}” gravada com {len(actions)} ação(ões)."


def list_mouse_macros():
    data = load_mouse_macros()
    if not data:
        return "Você ainda não gravou nenhuma macro de mouse."
    lines = [f"• {k}: {len(v['actions'])} ação(ões) (gravado em {v.get('created','?')[:10]})"
             for k, v in data.items()]
    return "Macros salvas:\n" + "\n".join(lines)


def play_macro(name):
    """Reproduz uma macro gravada."""
    if not mouse_move or not mouse_click:
        return "Automação de mouse não disponível neste sistema."
    data = load_mouse_macros()
    macro = data.get(str(name).strip())
    if not macro:
        return f"Não achei a macro “{name}”."
    results = []
    for action in macro["actions"]:
        tipo = action.get("tipo", "").lower()
        delay = float(action.get("delay_segundos", 0.5))
        if tipo == "move":
            results.append(mouse_move(int(action["x"]), int(action["y"])))
        elif tipo == "click":
            results.append(mouse_click(int(action.get("x", 0)), int(action.get("y", 0)),
                                       action.get("button", "left"), int(action.get("clicks", 1))))
        elif tipo == "drag":
            results.append(mouse_drag(int(action["x1"]), int(action["y1"]),
                                      int(action["x2"]), int(action["y2"]),
                                      action.get("button", "left")))
        elif tipo == "scroll":
            results.append(mouse_scroll(int(action.get("clicks", 3))))
        elif tipo == "wait":
            time.sleep(delay)
            results.append(f"Esperou {delay}s.")
        else:
            results.append(f"Ação ignorada: {tipo}")
        if delay > 0 and tipo != "wait":
            time.sleep(delay)
    return f"Macro “{name}” reproduzida:\n" + "\n".join(results)


def remove_macro(name):
    data = load_mouse_macros()
    key = str(name).strip()
    if key not in data:
        return f"Não achei a macro “{name}”."
    del data[key]
    save_mouse_macros(data)
    return f"Macro “{name}” removida."


# -------------------- 3. Desenho avançado no Paint ------------------------

# Posições aproximadas da fita de ferramentas do Paint (Windows 10/11).
# Calibre com 'mova o mouse para X,Y' e 'posição do mouse' se necessário.
PAINT_TOOLS = {
    "lápis": (0.075, 0.16),
    "pincel": (0.105, 0.16),
    "borracha": (0.135, 0.16),
    "balde": (0.165, 0.16),
    "caneta": (0.195, 0.16),
    "marcador": (0.225, 0.16),
    "elipse": (0.075, 0.20),
    "retângulo": (0.105, 0.20),
    "linha": (0.135, 0.20),
    "polígono": (0.165, 0.20),
    "preenchimento": (0.165, 0.16),
}
PAINT_COLORS = {
    "vermelho": (0.045, 0.255),
    "azul": (0.075, 0.255),
    "verde": (0.105, 0.255),
    "amarelo": (0.135, 0.255),
    "preto": (0.015, 0.255),
    "branco": (0.015, 0.275),
}

# Versões com chaves normalizadas (sem acento) para lookup robusto
PAINT_TOOLS_NORM = {norm(k): v for k, v in PAINT_TOOLS.items()}
PAINT_COLORS_NORM = {norm(k): v for k, v in PAINT_COLORS.items()}


def _paint_tool_pos(name):
    sx = user32.GetSystemMetrics(0) if user32 else 1366
    sy = user32.GetSystemMetrics(1) if user32 else 768
    key = norm(name).lower()
    rel = PAINT_TOOLS_NORM.get(key)
    if not rel:
        return None
    return int(sx * rel[0]), int(sy * rel[1])


def _paint_color_pos(name):
    sx = user32.GetSystemMetrics(0) if user32 else 1366
    sy = user32.GetSystemMetrics(1) if user32 else 768
    key = norm(name).lower()
    rel = PAINT_COLORS_NORM.get(key)
    if not rel:
        return None
    return int(sx * rel[0]), int(sy * rel[1])


def select_paint_tool(tool_name):
    """Seleciona uma ferramenta do Paint pelo nome."""
    if not mouse_click:
        return "Automação de mouse não disponível neste sistema."
    pos = _paint_tool_pos(tool_name)
    if not pos:
        disponiveis = ", ".join(PAINT_TOOLS.keys())
        return f"Ferramenta “{tool_name}” não reconhecida. Disponíveis: {disponiveis}"
    open_target("mspaint")
    time.sleep(2.0)
    return mouse_click(pos[0], pos[1], "left", 1)


def select_paint_color(color_name):
    """Seleciona uma cor do Paint pelo nome."""
    if not mouse_click:
        return "Automação de mouse não disponível neste sistema."
    pos = _paint_color_pos(color_name)
    if not pos:
        disponiveis = ", ".join(PAINT_COLORS.keys())
        return f"Cor “{color_name}” não reconhecida. Disponíveis: {disponiveis}"
    open_target("mspaint")
    time.sleep(2.0)
    return mouse_click(pos[0], pos[1], "left", 1)


def draw_line_in_paint(x1, y1, x2, y2):
    """Desenha uma linha no Paint de (x1,y1) para (x2,y2)."""
    if not mouse_drag:
        return "Automação de mouse não disponível neste sistema."
    open_target("mspaint")
    time.sleep(2.0)
    # Assume que a ferramenta Linha já está selecionada
    return mouse_drag(x1, y1, x2, y2, "left")


def draw_rectangle_in_paint(x1, y1, x2, y2):
    """Desenha um retângulo no Paint."""
    if not mouse_drag:
        return "Automação de mouse não disponível neste sistema."
    open_target("mspaint")
    time.sleep(2.0)
    return mouse_drag(x1, y1, x2, y2, "left")


def draw_circle_in_paint(cx, cy, radius):
    """Desenha um círculo no Paint centrado em (cx, cy) com o raio dado."""
    if not mouse_drag:
        return "Automação de mouse não disponível neste sistema."
    open_target("mspaint")
    time.sleep(2.0)
    # Segura SHIFT para fazer círculo perfeito
    inp_shift_down = _INPUT()
    inp_shift_down.type = 1
    inp_shift_down._union.ki = _KEYBDINPUT(0xA0, 0, 0, 0, None)
    _send_input(inp_shift_down)
    time.sleep(0.1)
    res = mouse_drag(cx - radius, cy - radius, cx + radius, cy + radius, "left")
    inp_shift_up = _INPUT()
    inp_shift_up.type = 1
    inp_shift_up._union.ki = _KEYBDINPUT(0xA0, 0, 0x0002, 0, None)
    _send_input(inp_shift_up)
    return res + " (círculo com SHIFT segurado)."


def draw_freeform_in_paint(points):
    """Desenho livre-forma: lista de pontos [(x1,y1), (x2,y2), ...]."""
    if not mouse_drag:
        return "Automação de mouse não disponível neste sistema."
    open_target("mspaint")
    time.sleep(2.0)
    if not points:
        return "Nenhum ponto fornecido para desenho livre."
    x0, y0 = points[0]
    mouse_move(x0, y0)
    time.sleep(0.1)
    # Segura botão esquerdo e passa por todos os pontos
    down_flag = MOUSEEVENTF_LEFTDOWN
    up_flag = MOUSEEVENTF_LEFTUP
    inp_down = _INPUT()
    inp_down.type = 0
    inp_down._union.mi.dwFlags = down_flag
    inp_down._union.mi.dwExtraInfo = None
    _send_input(inp_down)
    time.sleep(0.1)
    for (x, y) in points[1:]:
        ax, ay = _abs_coord(x, y)
        inp_move = _INPUT()
        inp_move.type = 0
        inp_move._union.mi.dx = ax
        inp_move._union.mi.dy = ay
        inp_move._union.mi.dwFlags = MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE
        inp_move._union.mi.dwExtraInfo = None
        _send_input(inp_move)
        time.sleep(0.05)
    inp_up = _INPUT()
    inp_up.type = 0
    inp_up._union.mi.dwFlags = up_flag
    inp_up._union.mi.dwExtraInfo = None
    _send_input(inp_up)
    return f"Desenho livre concluído com {len(points)} ponto(s)."


# -------------------- 4. Contexto da janela ativa -------------------------

def get_active_window():
    """Retorna o título da janela atualmente em foco."""
    if not user32:
        return None
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    length = user32.GetWindowTextLengthW(hwnd)
    if length == 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def is_window_active(title_substring):
    """Verifica se a janela ativa contém o trecho de título informado."""
    active = get_active_window()
    if not active:
        return False
    return title_substring.lower() in active.lower()


def active_window_info():
    """Retorna informação legível sobre a janela ativa."""
    active = get_active_window()
    if not active:
        return "Não consegui detectar a janela ativa."
    return f"Janela ativa: “{active}”"


# -------------------- 5. OCR / reconhecimento de tela ---------------------

def capture_screen():
    """Captura a tela e salva em Pictures\\Atticus. Retorna o caminho."""
    folder = os.path.join(os.path.expanduser("~"), "Pictures", "Atticus")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, dt.datetime.now().strftime("tela-%Y%m%d-%H%M%S.png"))
    try:
        from PIL import ImageGrab
        ImageGrab.grab(all_screens=True).save(path, "PNG")
        return path
    except Exception:
        pass
    # Fallback PowerShell
    script = (
        "Add-Type -AssemblyName System.Windows.Forms,System.Drawing;"
        "$b=[System.Windows.Forms.SystemInformation]::VirtualScreen;"
        "$bmp=New-Object System.Drawing.Bitmap $b.Width,$b.Height;"
        "$g=[System.Drawing.Graphics]::FromImage($bmp);"
        "$g.CopyFromScreen($b.Left,$b.Top,0,0,$bmp.Size);"
        f"$bmp.Save('{path}',[System.Drawing.Imaging.ImageFormat]::Png)"
    )
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", script],
                       capture_output=True, timeout=25, creationflags=0x08000000)
    except Exception:
        pass
    if os.path.exists(path):
        return path
    return None


def try_ocr(image_path):
    """Tenta extrair texto de uma imagem via OCR (tesseract se disponível)."""
    try:
        import pytesseract
        from PIL import Image
        text = pytesseract.image_to_string(Image.open(image_path), lang="por")
        if text.strip():
            return text.strip()
    except Exception:
        pass
    # Tenta chamar o tesseract diretamente pelo PATH
    try:
        out = subprocess.run(["tesseract", image_path, "stdout", "-l", "por"],
                             capture_output=True, text=True, timeout=30,
                             creationflags=0x08000000)
        if out.stdout.strip():
            return out.stdout.strip()
    except Exception:
        pass
    return None


def read_screen():
    """Captura a tela e tenta ler o texto visível (OCR)."""
    path = capture_screen()
    if not path:
        return "Não consegui capturar a tela."
    texto = try_ocr(path)
    if texto:
        return f"Texto na tela:\n{texto[:1500]}"
    return (
        "Não consegui ler o texto da tela automaticamente (OCR não disponível). "
        "Instale o Tesseract OCR e o pytesseract para ativar esse recurso."
    )


# --------------------------------------------------------------------------
# Automação web por voz — abrir site no Chrome e clicar em elementos
# --------------------------------------------------------------------------

def open_site_in_chrome(url):
    """Abre o Chrome (ou navegador padrão) em uma URL específica."""
    if not url:
        return "Informe o site que quero abrir."
    url = url.strip()
    if not url.startswith(("http://", "https://")):
        if "." not in url:
            url = url + ".com"
        url = "https://" + url
    try:
        webbrowser.open(url)
        return f"Abrindo {url} no navegador."
    except Exception as exc:
        log.warning("open_site_in_chrome falhou: %s", exc)
        return "Não consegui abrir o navegador com esse site."


def search_google(query):
    """Pesquisa qualquer coisa direto no Google via navegador."""
    if not query:
        return "Informe o que quero pesquisar."
    query = query.strip()
    url = "https://www.google.com/search?q=" + urllib.parse.quote(query)
    try:
        webbrowser.open(url)
        return f"Pesquisando “{query}” no Google."
    except Exception as exc:
        log.warning("search_google falhou: %s", exc)
        return "Não consegui fazer a pesquisa no Google."


def _ocr_tsv(image_path):
    """Executa OCR com bounding boxes via tesseract CLI (formato TSV).
    Retorna lista de dicts com texto, confiança e coordenadas."""
    try:
        out = subprocess.run(
            ["tesseract", image_path, "stdout", "-l", "por", "tsv"],
            capture_output=True, text=True, timeout=30,
            creationflags=0x08000000)
        if out.returncode != 0 or not out.stdout.strip():
            return None
        lines = out.stdout.strip().split("\n")
        if len(lines) < 2:
            return None
        header = lines[0].split("\t")
        results = []
        for line in lines[1:]:
            fields = line.split("\t")
            if len(fields) < 12:
                continue
            try:
                text = fields[11]
                conf = float(fields[10])
                left = int(fields[6])
                top = int(fields[7])
                width = int(fields[8])
                height = int(fields[9])
                if text.strip() and conf > 30:
                    results.append({
                        "text": text,
                        "conf": conf,
                        "left": left,
                        "top": top,
                        "width": width,
                        "height": height,
                        "center_x": left + width // 2,
                        "center_y": top + height // 2,
                    })
            except (ValueError, IndexError):
                continue
        return results
    except Exception:
        return None


def _ocr_pytesseract(image_path):
    """OCR com pytesseract (Python) se estiver instalado."""
    try:
        import pytesseract
        from PIL import Image
        data = pytesseract.image_to_data(
            Image.open(image_path), lang="por",
            config="--psm 11", output_type=pytesseract.Output.DICT)
        results = []
        for i in range(len(data["text"])):
            text = data["text"][i]
            conf = float(data["conf"][i])
            if text.strip() and conf > 30:
                results.append({
                    "text": text,
                    "conf": conf,
                    "left": int(data["left"][i]),
                    "top": int(data["top"][i]),
                    "width": int(data["width"][i]),
                    "height": int(data["height"][i]),
                    "center_x": int(data["left"][i]) + int(data["width"][i]) // 2,
                    "center_y": int(data["top"][i]) + int(data["height"][i]) // 2,
                })
        return results
    except Exception:
        return None


def find_text_on_screen(text):
    """Procura um texto na tela via OCR e retorna (center_x, center_y, texto_encontrado, confianca)."""
    path = capture_screen()
    if not path:
        return None
    results = _ocr_tsv(path) or _ocr_pytesseract(path)
    if not results:
        return None
    text_lower = text.lower()
    best = None
    for r in results:
        if text_lower in r["text"].lower():
            if best is None or r["conf"] > best["conf"]:
                best = r
    if best:
        return (best["center_x"], best["center_y"], best["text"], best["conf"])
    return None


def click_text_on_screen(text, button="left"):
    """Encontra um texto na tela via OCR e clica nele."""
    if not mouse_click:
        return "Automação de mouse não disponível neste sistema."
    result = find_text_on_screen(text)
    if not result:
        return (f"Não encontrei “{text}” na tela automaticamente (OCR). "
                f"Ensine a posição com “salve esta posição como {text}” e depois “clique no {text}”.")
    x, y, found_text, conf = result
    return mouse_click(x, y, button, 1) + f" (encontrei “{found_text}”, confiança {conf:.0f}%)."


def type_text(text):
    """Digita texto no campo atualmente com foco (usa pyautogui se disponível, senão SendInput)."""
    if not text:
        return "Informe o texto que quero digitar."
    try:
        import pyautogui
        pyautogui.write(text)
        return f"Digitei: “{text}”."
    except Exception:
        pass
    # Fallback: enviar caractere por caractere via SendInput (sem suporte a acentos complexos)
    if not user32:
        return "Não consegui digitar (sem pyautogui nem API de teclado)."
    MAP = {
        "a": 0x41, "b": 0x42, "c": 0x43, "d": 0x44, "e": 0x45, "f": 0x46,
        "g": 0x47, "h": 0x48, "i": 0x49, "j": 0x4A, "k": 0x4B, "l": 0x4C,
        "m": 0x4D, "n": 0x4E, "o": 0x4F, "p": 0x50, "q": 0x51, "r": 0x52,
        "s": 0x53, "t": 0x54, "u": 0x55, "v": 0x56, "w": 0x57, "x": 0x58,
        "y": 0x59, "z": 0x5A, "0": 0x30, "1": 0x31, "2": 0x32, "3": 0x33,
        "4": 0x34, "5": 0x35, "6": 0x36, "7": 0x37, "8": 0x38, "9": 0x39,
        " ": 0x20, "\n": 0x0D, "\t": 0x09, ".": 0xBE, ",": 0xBC,
    }
    inputs = []
    for ch in text.lower():
        vk = MAP.get(ch)
        if vk is None:
            continue
        inp_down = _INPUT()
        inp_down.type = 1  # INPUT_KEYBOARD
        inp_down._union.ki = _KEYBDINPUT(vk, 0, 0, 0, None)
        inp_up = _INPUT()
        inp_up.type = 1
        inp_up._union.ki = _KEYBDINPUT(vk, 0, 0x0002, 0, None)  # KEYEVENTF_KEYUP
        inputs.append(inp_down)
        inputs.append(inp_up)
    if inputs:
        _send_input(*inputs)
        return f"Digitei: “{text}”."
    return "Não consegui digitar esse texto."


# --------------------------------------------------------------------------
# Aplicativos
# --------------------------------------------------------------------------

SHELL_ALIASES = {
    "chrome": ["chrome", "google chrome", "navegador"],
    "msedge": ["edge", "microsoft edge"],
    "firefox": ["firefox"],
    "brave": ["brave"],
    "opera": ["opera"],
    "notepad": ["notepad", "bloco de notas", "notas"],
    "calc": ["calculadora", "calc"],
    "explorer": ["explorer", "explorador", "arquivos", "pasta"],
    "mspaint": ["paint", "pintar"],
    "word": ["word"],
    "excel": ["excel"],
    "powerpnt": ["powerpoint"],
    "outlook": ["outlook"],
    "winword": ["winword"],
    "code": ["vscode", "vs code", "visual studio code", "code"],
    "spotify": ["spotify"],
    "discord": ["discord"],
    "telegram": ["telegram"],
    "whatsapp": ["whatsapp"],
    "steam": ["steam"],
    "cmd": ["cmd", "prompt", "terminal"],
    "powershell": ["powershell"],
    "wt": ["windows terminal", "terminal windows"],
    "taskmgr": ["gerenciador de tarefas", "task manager"],
    "control": ["painel de controle"],
}

ALIAS_TO_TARGET = {alias: exe for exe, names in SHELL_ALIASES.items() for alias in names}

URI_ALIASES = {
    "configuracoes": "ms-settings:",
    "configuracao": "ms-settings:",
    "settings": "ms-settings:",
    "loja": "ms-windows-store:",
    "store": "ms-windows-store:",
}

SITE_ALIASES = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "github": "https://github.com",
    "whatsapp web": "https://web.whatsapp.com",
    "instagram": "https://www.instagram.com",
    "facebook": "https://www.facebook.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "netflix": "https://www.netflix.com",
    "chatgpt": "https://chatgpt.com",
    "gemini": "https://gemini.google.com",
    "maps": "https://maps.google.com",
    "drive": "https://drive.google.com",
    "mercado livre": "https://www.mercadolivre.com.br",
    "mercado libre": "https://www.mercadolivre.com.br",
}


def app_paths_lookup(exe):
    """Procura o executável em HKLM/HKCU App Paths."""
    try:
        import winreg

        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for sub in (r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths",
                        r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths"):
                try:
                    key = winreg.OpenKey(root, rf"{sub}\{exe}.exe")
                except OSError:
                    continue
                try:
                    value, _ = winreg.QueryValueEx(key, "")
                    if value and os.path.exists(value):
                        return value
                finally:
                    winreg.CloseKey(key)
    except (ImportError, OSError):
        pass
    return None


def launch_app(name):
    key_name = norm(name)
    key_name = re.sub(r"^(o|a|os|as|um|uma)\s+", "", key_name)
    key_name = re.sub(r"\s+(por favor|pfv|agora)$", "", key_name)

    if key_name in URI_ALIASES:
        open_target(URI_ALIASES[key_name])
        return f"Abri {key_name}."

    if key_name in SITE_ALIASES:
        webbrowser.open(SITE_ALIASES[key_name])
        return f"Abri {key_name} no navegador."

    if re.match(r"^[a-z0-9.-]+\.[a-z]{2,}$", key_name):
        webbrowser.open("https://" + key_name)
        return f"Abri {key_name}."

    exe = ALIAS_TO_TARGET.get(key_name)
    if not exe:
        # qualquer palavra pode ser um app instalado: tenta o nome direto
        exe = key_name

    resolved = app_paths_lookup(exe) or None
    if resolved:
        subprocess.Popen([resolved], close_fds=True)
        return f"Abri {name}."

    try:
        os.startfile(exe)
        return f"Abri {name}."
    except OSError:
        pass

    if exe == "calc":
        try:
            os.startfile("ms-calculator:")
            return "Abri a calculadora."
        except OSError:
            pass

    return f"Não encontrei o app “{name}” neste PC."


def close_app(name):
    key_name = norm(name)
    exe = ALIAS_TO_TARGET.get(key_name, key_name)
    hits = find_windows(key_name) or find_windows(exe)
    if hits:
        for hwnd, _ in hits:
            user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        return f"Fechei {name}."
    try:
        subprocess.run(["taskkill", "/IM", f"{exe}.exe", "/F"], capture_output=True, timeout=10,
                       creationflags=0x08000000)
        return f"Tentei fechar {name}."
    except (OSError, subprocess.TimeoutExpired):
        return f"Não achei {name} aberto."


# --------------------------------------------------------------------------
# Busca / conhecimento
# --------------------------------------------------------------------------

def http_json(url, timeout=12, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def http_text(url, timeout=30, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def wiki_summary(question):
    """Resumo da Wikipédia em português para 'quem foi X' / 'o que é X'."""
    q = re.sub(r"^(o que (e|foi)|quem (foi|e)|me (fale|conte) sobre|define|defina)\s+", "", norm(question))
    q = re.sub(r"[?.!]+$", "", q).strip()
    if not q or len(q) > 90:
        return None
    try:
        search = http_json(
            "https://pt.wikipedia.org/w/api.php?action=query&list=search&format=json&utf8=1&srlimit=1&srsearch="
            + urllib.parse.quote(q))
        hits = search.get("query", {}).get("search", [])
        if not hits:
            return None
        title = hits[0]["title"]
        page = http_json("https://pt.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(title.replace(" ", "_")))
        extract = clean(page.get("extract", ""))
        if len(extract) < 40:
            return None
        return extract[:700] + ("…" if len(extract) > 700 else "")
    except (OSError, ValueError, KeyError, urllib.error.URLError):
        return None


def ddg_answer(question):
    try:
        data = http_json(
            "https://api.duckduckgo.com/?format=json&no_html=1&skip_disambig=1&q="
            + urllib.parse.quote(question))
        abstract = clean(data.get("AbstractText", ""))
        if abstract:
            source = clean(data.get("AbstractSource", ""))
            return abstract[:700] + (f"\n\n— {source}" if source else "")
        for topic in data.get("RelatedTopics", [])[:2]:
            text = clean(topic.get("Text", ""))
            if text:
                return text[:500]
    except (OSError, ValueError, urllib.error.URLError):
        pass
    return None


_DPPI_PREFIX = "DPPI:"


def _dpapi_decrypt(encrypted_text):
    """Descriptografa uma string protegida por DPAPI (mesma proteção usada pelo C#)."""
    if not encrypted_text or not encrypted_text.startswith(_DPPI_PREFIX):
        return encrypted_text
    import ctypes.wintypes as _wt

    crypt32 = ctypes.windll.crypt32
    blob_in = _wt.DATA_BLOB()
    blob_out = _wt.DATA_BLOB()
    try:
        data = base64.b64decode(encrypted_text[len(_DPPI_PREFIX):])
        blob_in.pbData = ctypes.c_char_p(data)
        blob_in.cbData = len(data)
        if crypt32.CryptUnprotectData(ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)):
            result = ctypes.string_at(blob_out.pbData, blob_out.cbData).decode("utf-8", "replace")
            crypt32.LocalFree(blob_out.pbData)
            return result
    except Exception:
        pass
    return ""


def llm_settings():
    cfg = settings().get("llm", {}) or {}
    base = str(cfg.get("baseUrl") or os.environ.get("ATTICUS_LLM_BASE") or "").strip()
    key = str(cfg.get("apiKey") or os.environ.get("ATTICUS_LLM_KEY") or "").strip()
    key = _dpapi_decrypt(key) if key else key
    model = str(cfg.get("model") or os.environ.get("ATTICUS_LLM_MODEL") or "").strip()
    return base.rstrip("/"), key, model


def llm_answer(question):
    base, key, model = llm_settings()
    if not base or not model:
        return None
    cfg = settings()
    user_name = (cfg.get("user") or {}).get("name") or ""
    facts = memory().get("facts") or []
    system = ("Você é o Atticus, um assistente pessoal no Windows do usuário. "
              "Responda em português do Brasil, direto e útil, no máximo 120 palavras, "
              "sem markdown pesado e sem repetir a pergunta.")
    if user_name:
        system += f" O nome do usuário é {user_name}."
    if facts:
        system += " Fatos que ele pediu para lembrar: " + "; ".join(map(str, facts[:10])) + "."

    turns = history()[-6:]
    messages = []
    for row in turns:
        messages.append({"role": "user", "content": row.get("q", "")})
        messages.append({"role": "assistant", "content": row.get("a", "")})
    messages.append({"role": "user", "content": question})

    try:
        lowered = base.lower()
        if "generativelanguage.googleapis.com" in lowered:
            url = f"{base}/v1beta/models/{urllib.parse.quote(model)}:generateContent?key={urllib.parse.quote(key)}"
            body = json.dumps({
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": question}]}],
                "generationConfig": {"maxOutputTokens": 700, "temperature": 0.4},
            }).encode()
            req = urllib.request.Request(url, data=body, headers={
                "content-type": "application/json", "User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.load(resp)
            parts = (data.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
            return clean("".join(p.get("text", "") for p in parts)) or None

        if "anthropic" in lowered or model.lower().startswith("claude"):
            url = base + ("/messages" if not base.endswith("/messages") else "")
            body = json.dumps({"model": model, "max_tokens": 700, "system": system,
                               "messages": messages}).encode()
            req = urllib.request.Request(url, data=body, headers={
                "content-type": "application/json", "x-api-key": key,
                "anthropic-version": "2023-06-01", "User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.load(resp)
            return clean("".join(p.get("text", "") for p in data.get("content", []))) or None

        url = base + ("/chat/completions" if not base.endswith("/chat/completions") else "")
        body = json.dumps({"model": model, "messages": [{"role": "system", "content": system}] + messages,
                           "max_tokens": 700, "temperature": 0.4}).encode()
        req = urllib.request.Request(url, data=body, headers={
            "content-type": "application/json", "authorization": f"Bearer {key}", "User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
        choices = data.get("choices") or []
        if choices:
            return clean(choices[0].get("message", {}).get("content", "")) or None
    except (OSError, ValueError, KeyError, urllib.error.URLError) as exc:
        log.warning("llm falhou: %s", exc)
    return None


def free_llm_answer(question):
    """Fallback sem chave (text.pollinations.ai). Desligável em settings.freeFallback."""
    if not settings().get("freeFallback", True):
        return None
    prompt = ("Você é o Atticus, assistente pessoal no Windows. Responda em português do Brasil, "
              "em no máximo 90 palavras, direto e sem markdown: " + question)
    try:
        text = http_text("https://text.pollinations.ai/" + urllib.parse.quote(prompt, safe=""), timeout=14)
        text = clean(text)
        if not text or text.startswith("{\"error") or len(text) < 2:
            return None
        return text[:1200]
    except (OSError, ValueError, urllib.error.URLError) as exc:
        log.warning("fallback gratuito falhou: %s", exc)
    return None


def web_answer(question):
    return wiki_summary(question) or ddg_answer(question)


def call_with_timeout(fn, seconds, *args):
    """Executa fn em thread daemon e desiste após `seconds` (protege a UX)."""
    box = {}

    def target():
        try:
            box["value"] = fn(*args)
        except Exception as exc:  # nunca derruba a thread principal
            box["error"] = exc

    worker = threading.Thread(target=target, daemon=True)
    worker.start()
    worker.join(seconds)
    return box.get("value")


# --------------------------------------------------------------------------
# Calculadora segura
# --------------------------------------------------------------------------

_ALLOWED = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Add, ast.Sub,
            ast.Mult, ast.Div, ast.Pow, ast.Mod, ast.USub, ast.UAdd, ast.FloorDiv)


_MAX_MATH_CHARS = 200


def _safe_math_raw(expression):
    expression = expression.replace("×", "*").replace("÷", "/").replace(",", ".").replace("^", "**")
    if len(expression) > _MAX_MATH_CHARS:
        raise ValueError("expressão muito longa")
    tree = ast.parse(expression, mode="eval")

    def walk(node):
        if not isinstance(node, _ALLOWED):
            raise ValueError("expressão não permitida")
        for child in ast.iter_child_nodes(node):
            walk(child)

    walk(tree)
    value = eval(compile(tree, "<calc>", "eval"), {"__builtins__": {}}, {})
    if isinstance(value, float):
        if math.isfinite(value) and abs(value - round(value)) < 1e-9:
            return str(int(round(value)))
        return f"{value:.6g}"
    return str(value)


def safe_math(expression):
    return call_with_timeout(_safe_math_raw, 8, expression)


def percent_of(text):
    match = re.search(r"(\d+(?:[.,]\d+)?)\s*%\s*(?:de|do|da)\s*(\d+(?:[.,]\d+)?)", text)
    if not match:
        return None
    pct = float(match.group(1).replace(",", "."))
    total = float(match.group(2).replace(",", "."))
    value = pct * total / 100
    return f"{pct:g}% de {total:g} = {value:g}"


# --------------------------------------------------------------------------
# Intenções
# --------------------------------------------------------------------------

HELP_TEXT = ("Posso abrir apps e sites, pesquisar na web, tirar print, bloquear o PC, "
             "controlar volume e música, minimizar/maximizar/fechar janelas, anotar coisas, "
             "fazer contas e responder perguntas. Automação de mouse avançada:\n"
             "• “mova o mouse para 500, 400” · “clique” · “clique duplo” · “arraste de 100,100 para 300,300”\n"
             "• “salve esta posição como botao fechar” · “clique no botao fechar” · “posição do mouse”\n"
             "• “desenhe uma bola no paint” · “desenhe uma linha de 100,100 para 400,300 no paint”\n"
             "• “desenhe um círculo em 400,300 com raio 60 no paint” · “qual janela está ativa”\n"
             "• “leia a tela” · “roda do mouse 5”. Automação web:\n"
             "• “acessa o google no chrome” · “pesquise o clima em São Paulo” · “clica em pesquisar”\n"
             "• “digite olá mundo”. Exemplos gerais:\n"
             "• “abre o chrome” · “pesquisa clima em São Paulo” · “volume 30”")

MONTHS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
          "agosto", "setembro", "outubro", "novembro", "dezembro"]
WEEKDAYS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
            "sexta-feira", "sábado", "domingo"]


def reply(text, source="local"):
    text = clean(text)
    remember_turn(_CURRENT.get("q", ""), text)
    return {"ok": True, "answer": text, "speak": text, "source": source, "version": VERSION}


_CURRENT = {}


def handle(text, raw_original=None):
    original = raw_original if raw_original is not None else text
    raw_original = original
    n = norm(text)
    if not n:
        return reply("Pode falar: o que você precisa?")

    user_name = (settings().get("user") or {}).get("name") or ""

    # --- ajuda / identidade / saudação -----------------------------------
    if n in ("ajuda", "help", "comandos", "o que voce faz", "o que voce pode fazer",
             "o que consigo fazer", "me ajuda"):
        return reply(HELP_TEXT)

    if re.search(r"\bquem (e|foi) voce\b|\bseu nome\b|\bo que voce e\b", n):
        who = f" prazer, {user_name}" if user_name else ""
        return reply(f"Sou o Atticus{who} — seu assistente local no Windows. "
                     "Pergunte ou peça uma ação; diga “ajuda” para ver exemplos.")

    if re.fullmatch(r"(oi|ola|opa|e ai|bom dia|boa tarde|boa noite|tudo bem|hey|hi|hello)( atticus)?", n):
        when = "Bom dia" if 5 <= dt.datetime.now().hour < 12 else \
               "Boa tarde" if 12 <= dt.datetime.now().hour < 18 else "Boa noite"
        return reply(f"{when}{', ' + user_name if user_name else ''}! No que posso ajudar?")

    # --- hora e data ------------------------------------------------------
    if re.search(r"\b(que horas|hora agora|horas sao|me de a hora)\b", n):
        return reply("Agora são " + dt.datetime.now().strftime("%H:%M") + ".")
    if re.search(r"\b(que dia (e|eh) hoje|data de hoje|hoje e que dia|qual a data)\b", n):
        today = dt.date.today()
        return reply(f"Hoje é {WEEKDAYS[today.weekday()]}, {today.day} de {MONTHS[today.month - 1]} de {today.year}.")

    # --- memória do usuário ----------------------------------------------
    match = re.match(r"(?:meu nome e|pode me chamar de|me chama de)\s+(.{2,40})$", n)
    if match:
        name = raw_original[match.start(1):match.end(1)].strip().strip(".")
        cfg = settings()
        cfg.setdefault("user", {})["name"] = name
        save_settings(cfg)
        return reply(f"Combinado, {name}. Vou lembrar do seu nome.")
    match = re.match(r"(?:lembra|lembre|memoriza|anota que)\s+(?:que\s+)?(.{3,200})$", n)
    if match:
        fact = raw_original[match.start(1):match.end(1)].strip()
        mem = memory()
        facts = mem.get("facts") if isinstance(mem.get("facts"), list) else []
        facts = ([fact] + facts)[:50]
        mem["facts"] = facts
        save_memory(mem)
        return reply("Anotado. Vou lembrar disso.")

    # --- notas ------------------------------------------------------------
    match = re.match(r"(?:anota|anote|adicione a nota|cria uma nota|nova nota)\s+(?:que\s+)?(.{2,500})$", n)
    if match:
        note = raw_original[match.start(1):match.end(1)].strip()
        stamp = dt.datetime.now().strftime("%d/%m %H:%M")
        with open(NOTES_FILE, "a", encoding="utf-8") as fh:
            fh.write(f"- [{stamp}] {note}\n")
        return reply("Anotado: " + note)
    if re.search(r"\b(minhas notas|mostra as notas|ler notas|ultimas notas)\b", n):
        try:
            with open(NOTES_FILE, "r", encoding="utf-8") as fh:
                lines = [ln.strip() for ln in fh.readlines() if ln.strip()][-8:]
        except OSError:
            lines = []
        return reply("Suas últimas notas:\n" + "\n".join(lines) if lines else "Você ainda não tem notas.")

    # --- contas -----------------------------------------------------------
    pct = percent_of(n)
    if pct:
        return reply(pct)
    match = re.match(r"^(?:quanto (?:e|eh|fica|da)|calcula|calcule|resultado de)\s+(.+)$", n)
    expr = match.group(1) if match else None
    if not expr and re.fullmatch(r"[\d\s.,+\-*/^%()×÷]+", n) and re.search(r"\d\s*[+\-*/^×÷%]\s*\d", n):
        expr = n
    if expr:
        try:
            return reply("= " + safe_math(expr))
        except (SyntaxError, ValueError, ZeroDivisionError, TypeError):
            return reply("Não consegui calcular essa expressão. Tente algo como “quanto é 12 × 8”.")

    # --- captura de tela --------------------------------------------------
    if re.search(r"\b(print|screenshot|captura|capturar a tela|tirar print|tira print)\b", n):
        path = screenshot()
        return reply("Print salvo e aberto em " + path if path else "Não consegui capturar a tela.")

    # --- bloquear ---------------------------------------------------------
    if re.search(r"\b(bloqueia|bloquear|tranca|trancar)\b.*\b(pc|computador|tela|windows)\b", n):
        if user32 and user32.LockWorkStation():
            return reply("Bloqueando o PC.")
        return reply("Não consegui bloquear a estação.")

    # --- automação de mouse -------------------------------------------------
    if re.search(r"\b(posição|posicao|onde está|onde esta|cursor do)\b.*\b(mouse|cursor)\b", n):
        if get_cursor_pos:
            pos = get_cursor_pos()
            if pos:
                return reply(f"O mouse está em ({pos[0]}, {pos[1]}).")
        return reply("Não consegui ler a posição do mouse.")

    match = re.match(r"(mova|mover|posicione|posicionar)\b.*\b(mouse|cursor)\b.*(?:para|a)\s*(\d{1,4})\s*[,;]\s*(\d{1,4})", n)
    if match:
        if mouse_move:
            x, y = int(match.group(3)), int(match.group(4))
            return reply(mouse_move(x, y))
        return reply("Automação de mouse não disponível neste sistema.")

    match = re.match(r"(clique|clicar|clique duplo|clique direito|botão direito)\b(.*)", n)
    if match:
        if not mouse_click:
            return reply("Automação de mouse não disponível neste sistema.")
        rest = match.group(2).strip()
        button = "right" if re.search(r"direito|direita", rest) else "left"
        clicks = 2 if re.search(r"duplo", rest) else 1
        # tenta extrair coordenadas
        coord = re.search(r"(\d{1,4})\s*[,;]\s*(\d{1,4})", rest)
        if coord:
            x, y = int(coord.group(1)), int(coord.group(2))
            return reply(mouse_click(x, y, button, clicks))
        return reply(mouse_click(None, None, button, clicks))

    match = re.match(r"(arraste|arrastar|drag)\b.*(?:de|de )\s*(\d{1,4})\s*[,;]\s*(\d{1,4})\s*(?:para|a)\s*(\d{1,4})\s*[,;]\s*(\d{1,4})", n)
    if match:
        if not mouse_drag:
            return reply("Automação de mouse não disponível neste sistema.")
        x1, y1, x2, y2 = (int(match.group(i)) for i in range(2, 6))
        return reply(mouse_drag(x1, y1, x2, y2, "left"))

    if re.search(r"\b(roda|scroll|rolar)\b.*\b(mouse|mouse)\b", n):
        if mouse_scroll:
            match = re.search(r"(\-?\d{1,3})", n)
            clicks = int(match.group(1)) if match else 3
            return reply(mouse_scroll(clicks))
        return reply("Automação de mouse não disponível neste sistema.")

    if re.search(r"\b(desenhe|desenhar|desenhe uma|faz uma|faz uma bola)\b.*\b(bola)\b.*\b(paint)\b", n) or \
       re.search(r"\b(desenhe uma bola no paint)\b", n):
        if draw_ball_in_paint:
            return reply(draw_ball_in_paint())
        return reply("Automação de mouse não disponível neste sistema.")

    # --- nomes de posições de tela ----------------------------------------
    match = re.match(r"(?:salve|salvar|guarde|guardar)\b.*(?:esta posicao|essa posicao|a posicao)\b.*(?:como|com o nome)\s+(.{2,40})$", n)
    if match:
        pos = get_cursor_pos()
        if not pos:
            return reply("Não consegui ler a posição atual do mouse.")
        return reply(save_mouse_position(match.group(1).strip(), pos[0], pos[1]))

    match = re.match(r"(?:qual e|mostre|qual a)\s+(?:posicao|posicoes)\s+(?:de|do|da)?\s*(.+)$", n)
    if match:
        pos = get_mouse_position(match.group(1).strip())
        if not pos:
            return reply(f"Não achei a posicao “{match.group(1).strip()}”. Use “salve esta posicao como X”.")
        return reply(f"A posicao “{match.group(1).strip()}” está em ({pos[0]}, {pos[1]}).")

    match = re.match(r"(?:posicao|posicoes)\s+(?:de|do|da)?\s*(.+)$", n)
    if match:
        pos = get_mouse_position(match.group(1).strip())
        if not pos:
            return reply(f"Não achei a posicao “{match.group(1).strip()}”. Use “salve esta posicao como X”.")
        return reply(f"A posicao “{match.group(1).strip()}” está em ({pos[0]}, {pos[1]}).")

    if re.search(r"\b(liste|listar|quais são|quais sao)\b.*\b(posicoes|posicoes)\b", n):
        return reply(list_mouse_positions())

    match = re.match(r"(?:remova|remover|apague|apagar)\b.*\b(posicao|posicoes)\b\s*(.+)$", n)
    if match:
        return reply(remove_mouse_position(match.group(2).strip()))

    match = re.match(r"(?:clique|clicar)\b.*\b(?:no|na|em)\s+(.+)$", n)
    if match:
        nome = match.group(1).strip()
        nome = re.sub(r"^(o|a|os|as)\s+", "", nome)
        return reply(click_position(nome))

    match = re.match(r"(?:mova|mover)\b.*\b(?:para|a)\s+(?:o|a)\s*(.+)$", n)
    if match:
        nome = match.group(1).strip()
        nome = re.sub(r"^(o|a|os|as)\s+", "", nome)
        return reply(move_position(nome))

    # --- macros / sequências ----------------------------------------------
    match = re.match(r"(?:grave|gravar)\b.*\b(macro|sequencia)\b.*(?:como|com o nome)\s+(.{2,40})$", n)
    if match:
        nome = match.group(2).strip()
        data = load_mouse_macros()
        data[nome] = {"actions": [], "created": dt.datetime.now().isoformat()}
        save_mouse_macros(data)
        return reply(f"Macro “{nome}” criada (vazia). Adicione ações com comandos diretos do mouse.")

    match = re.match(r"(?:reproduza|reproduzir|execute|executar)\b.*\b(macro|sequencia)\s+(.+)$", n)
    if match:
        return reply(play_macro(match.group(2).strip()))

    if re.search(r"\b(liste|listar)\b.*\b(macros|sequencias)\b", n):
        return reply(list_mouse_macros())

    match = re.match(r"(?:remova|remover|apague|apagar)\b.*\b(macro|sequencia)\s+(.+)$", n)
    if match:
        return reply(remove_macro(match.group(2).strip()))

    # --- desenho avançado no Paint ----------------------------------------
    if re.search(r"\b(desenhe|desenhar|desenhe uma|faça|faca uma)\b.*\b(linha)\b.*\b(paint)\b", n):
        m = re.search(r"(\d{1,4})\s*[,;]\s*(\d{1,4})\s*(?:para|a)\s*(\d{1,4})\s*[,;]\s*(\d{1,4})", n)
        if m:
            return reply(draw_line_in_paint(int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))))
        return reply("Informe as coordenadas: “desenhe uma linha de 100,100 para 400,300 no paint”.")

    if re.search(r"\b(desenhe|desenhar|desenhe uma|faça|faca uma)\b.*\b(retangulo)\b.*\b(paint)\b", n):
        m = re.search(r"(\d{1,4})\s*[,;]\s*(\d{1,4})\s*(?:para|a)\s*(\d{1,4})\s*[,;]\s*(\d{1,4})", n)
        if m:
            return reply(draw_rectangle_in_paint(int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))))
        return reply("Informe as coordenadas: “desenhe um retangulo de 100,100 para 400,300 no paint”.")

    if re.search(r"\b(desenhe|desenhar|desenhe uma|faça|faca uma)\b.*\b(circulo|bola)\b.*\b(paint)\b", n):
        m = re.search(r"(?:centro|em)\s*(\d{1,4})\s*[,;]\s*(\d{1,4})", n)
        m2 = re.search(r"(?:raio|de\s+)?(\d{1,4})\s*(?:px|pixels)?", n)
        if m and m2:
            return reply(draw_circle_in_paint(int(m.group(1)), int(m.group(2)), int(m2.group(1))))
        if m:
            return reply(draw_circle_in_paint(int(m.group(1)), int(m.group(2)), 50))
        return reply("Informe centro e raio: “desenhe um circulo em 400,300 com raio 60 no paint”.")

    match = re.match(r"(?:selecionar|selecionar a|escolha|escolher)\b.*\b(pincel|lapis|borracha|balde|elipse|retangulo|linha|caneta|marcador|poligono)\b\s*(.+)?$", n)
    if match:
        tool = match.group(1).strip()
        if match.group(2):
            tool = match.group(2).strip()
        return reply(select_paint_tool(tool))

    match = re.match(r"(?:cor|escolha a cor|mude a cor|troque a cor)\b\s*(.+)$", n)
    if match:
        return reply(select_paint_color(match.group(1).strip()))

    # --- contexto da janela ativa -----------------------------------------
    if re.search(r"\b(qual janela|janela ativa|janela no foco|esta no|esta no)\b", n):
        return reply(active_window_info())

    if re.search(r"\b(esta no paint|no paint esta)\b", n):
        if is_window_active("Paint"):
            return reply("Sim, o Paint está ativo agora.")
        return reply("Não, o Paint não está na frente no momento.")

    # --- OCR / reconhecimento de tela -------------------------------------
    if re.search(r"\b(leia a tela|ler a tela|reconheca a tela|ocr|texto na tela)\b", n):
        return reply(read_screen())

    # --- automação web por voz --------------------------------------------
    # "pesquise X" (pesquisa direta no Google) - deve vir ANTES de "pesquise no Y"
    match = re.match(r"(?:pesquise|pesquisar|pesquisa)\b\s+(.+)$", n)
    if match:
        query = match.group(1).strip()
        # Se tem "no/na/em" seguido de algo que parece domínio, é abrir site, não pesquisa
        if not re.search(r"\b(?:no|na|em)\s+\S+\.\S+\s*$", query):
            return reply(search_google(query))

    # "acessa o google no chrome", "abra exemplo.com no navegador", etc.
    match = re.match(r"(?:acessa|abrir|abra|acessar)\b\s*(?:o\s+|a\s+|um\s+|uma\s+)?(.+?)\s+(?:no chrome|no navegador|no google chrome)\s*$", n)
    if match:
        site = match.group(1).strip()
        return reply(open_site_in_chrome(site))

    # "acessa exemplo.com" (sem "no chrome")
    match = re.match(r"(?:acessa|abrir|abra|acessar)\b\s+(.+)$", n)
    if match:
        site = match.group(1).strip()
        if re.search(r"\b(?:no chrome|no navegador|no google chrome)\b", site):
            return reply("Informe o endereço do site. Exemplo: “acessa o google no chrome”.")
        return reply(open_site_in_chrome(site))

    match = re.match(r"(?:clique|clicar|clica)\b.*\b(?:em|no|na)\s+(.+)$", n)
    if match:
        return reply(click_text_on_screen(match.group(1).strip()))

    # "pesquise X no Y" - abre o site Y
    match = re.match(r"(?:pesquise|pesquisar|pesquisa)\b.*\b(?:no|na|em)\s+(\S+\.\S+)\s*$", n)
    if match:
        site = match.group(1).strip()
        return reply(open_site_in_chrome(site))

    match = re.match(r"(?:digite|digitar|escreva|escrever)\b\s*(.+)$", n)
    if match:
        return reply(type_text(match.group(1).strip()))

    # --- volume e mídia ---------------------------------------------------
    if re.search(r"\b(muta|mutar|silencia|silenciar|sem som)\b", n):
        key(VK_VOLUME_MUTE)
        return reply("Som alternado (mudo/normal).")
    if re.search(r"\b(aumenta|aumentar|sobe|subir)\b.*\bvolume\b|\bvolume (mais )?alto\b", n):
        key(VK_VOLUME_UP, 5)
        return reply("Volume aumentado.")
    if re.search(r"\b(abaixa|abaixar|diminui|diminuir|baixa)\b.*\bvolume\b|\bvolume (mais )?baixo\b", n):
        key(VK_VOLUME_DOWN, 5)
        return reply("Volume diminuído.")
    match = re.search(r"\bvolume\s+(?:em\s+)?(\d{1,3})\s*%?", n)
    if match:
        target = max(0, min(100, int(match.group(1))))
        key(VK_VOLUME_DOWN, 50)
        key(VK_VOLUME_UP, round(target / 2))
        return reply(f"Volume ajustado para ~{target}%.")
    if re.search(r"\b(pausa|pause|play|toca|despausa|continua)\b.*\b(musica|video|som)\b|\b(pausar|tocar) musica\b", n):
        key(VK_MEDIA_PLAY_PAUSE)
        return reply("Play/pause enviado.")
    if re.search(r"\b(proxima|pula|avanca)\b.*\b(musica|faixa)\b|\bnext\b", n):
        key(VK_MEDIA_NEXT)
        return reply("Próxima faixa.")
    if re.search(r"\b(anterior|volta|voltar)\b.*\b(musica|faixa)\b|\bprevious\b", n):
        key(VK_MEDIA_PREV)
        return reply("Faixa anterior.")

    # --- janelas ----------------------------------------------------------
    if re.search(r"\b(minimiza|minimizar)\b.*\b(tudo|todas)\b|\bmostra(r)? a area de trabalho\b|\barea de trabalho\b", n):
        return reply("Mostrando a área de trabalho." if minimize_all() else "Não consegui minimizar tudo.")

    match = re.match(r"(minimiza|minimize|maximiza|maximize|fecha|feche|foca|foque|traz|restaura)\s+(?:o|a|os|as)?\s*(.+)$", n)
    if match:
        verb, target = match.group(1), match.group(2)
        target = re.sub(r"\s+(por favor|agora)$", "", target).strip()
        action = {"minimiza": "minimize", "minimize": "minimize", "maximiza": "maximize",
                  "maximize": "maximize", "fecha": "close", "feche": "close",
                  "foca": "focus", "foque": "focus", "traz": "focus", "restaura": "restore"}[verb]
        if scheduled_app(target) and action == "close":
            return reply(close_app(target))
        result = window_action(target, action)
        return reply(result or f"Não achei uma janela de “{target}” aberta.")

    # --- abrir apps, sites e pastas --------------------------------------
    match = re.match(r"(abre|abrir|abra|inicia|iniciar|executa|executar|lança|lancar)\s+(?:o|a|os|as)?\s*(.+)$", n)
    if match:
        target = re.sub(r"\s+(por favor|pfv|agora)$", "", match.group(2)).strip()
        if target in ("navegador", "internet", "web"):
            webbrowser.open("https://www.google.com")
            return reply("Abri o navegador.")
        if target.startswith(("downloads", "download", "documentos", "imagens", "fotos",
                              "area de trabalho", "desktop", "musicas", "videos")):
            folder = special_folder(target)
            if folder and os.path.isdir(folder):
                os.startfile(folder)
                return reply("Abri a pasta " + os.path.basename(folder) + ".")
        if re.search(r"\.(com|br|org|net|io|dev|gov|edu)(\b|/)", target):
            url = target if target.startswith("http") else "https://" + target.replace(" ", "")
            webbrowser.open(url)
            return reply("Abrindo " + url)
        return reply(launch_app(target))

    # --- fechar app -------------------------------------------------------
    match = re.match(r"(fecha|feche|fechar|encerra|encerrar)\s+(?:o|a|os|as)?\s*(.+)$", n)
    if match:
        target = re.sub(r"\s+(por favor|agora)$", "", match.group(2)).strip()
        return reply(close_app(target))

    # --- clima (antes da busca genérica) ---------------------------------
    match = re.match(r"(?:clima|tempo|previsao do tempo|previsao)\s+(?:em\s+|de\s+|para\s+|no\s+|na\s+)?(.+)$", n)
    if match and re.match(r"^(clima|tempo|previsao)", n):
        city = original[match.start(1):match.end(1)].strip()
        return reply(weather(city))

    # --- pesquisa / youtube ----------------------------------------------
    match = re.match(r"(?:pesquisa|pesquise|pesquisar|procura|procure|busca|busque|procurar)\s+(?:por\s+|no google\s+|na web\s+)?(.+)$", n)
    if match:
        query = raw_original[match.start(1):match.end(1)].strip()
        webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote(query))
        quick = wiki_summary(query) if not re.search(r"\b(clima|tempo|noticias?|preco|onde|como)\b", norm(query)) else None
        extra = f"\n\n{quick}" if quick else ""
        return reply(f"Pesquisando “{query}” no Google.{extra}")

    match = re.match(r"(?:youtube|no youtube)\s+(.+)$", n)
    if match:
        query = raw_original[match.start(1):match.end(1)].strip()
        webbrowser.open("https://www.youtube.com/results?search_query=" + urllib.parse.quote(query))
        return reply(f"Buscando “{query}” no YouTube.")

    if re.search(r"\b(bateria|carregando|nivel da bateria)\b", n):
        return reply(battery())

    # --- copiar -----------------------------------------------------------
    match = re.match(r"copia(r)?\s+(?:o texto\s+)?(.+)$", n)
    if match:
        value = raw_original[match.start(2):match.end(2)].strip()
        return reply("Copiado para a área de transferência." if clipboard_set(value)
                     else "Não consegui copiar para a área de transferência.")

    # --- conhecimento -----------------------------------------------------
    question = raw_original.strip()
    entity = bool(re.match(r"^(quem|quem foi|o que (e|foi)|o que significa|qual (e|foi)|define|defina)\b", n))
    answer_text = wiki_summary(question) if entity else None
    source = "wiki"
    if not answer_text:
        answer_text = call_with_timeout(llm_answer, 20, question)
        source = "llm"
    if not answer_text:
        answer_text = ddg_answer(question)
        source = "ddg"
    if not answer_text:
        answer_text = call_with_timeout(free_llm_answer, 16, question)
        source = "web"
    if answer_text:
        return reply(answer_text, source)

    if re.match(r"^(quem|o que|qual|quando|onde|por que|porque|como)\b", n):
        return reply("Não achei uma resposta confiável. Tente reformular ou configure uma chave de IA em "
                     "%LOCALAPPDATA%\\Atticus\\settings.json para respostas completas.")
    return reply("Não entendi. Diga “ajuda” para ver o que eu faço.")


def scheduled_app(name):
    return norm(name) in ALIAS_TO_TARGET


def special_folder(name):
    folders = {
        "downloads": os.path.join(os.path.expanduser("~"), "Downloads"),
        "download": os.path.join(os.path.expanduser("~"), "Downloads"),
        "documentos": os.path.join(os.path.expanduser("~"), "Documents"),
        "imagens": os.path.join(os.path.expanduser("~"), "Pictures"),
        "fotos": os.path.join(os.path.expanduser("~"), "Pictures"),
        "musicas": os.path.join(os.path.expanduser("~"), "Music"),
        "videos": os.path.join(os.path.expanduser("~"), "Videos"),
        "area de trabalho": os.path.join(os.path.expanduser("~"), "Desktop"),
        "desktop": os.path.join(os.path.expanduser("~"), "Desktop"),
    }
    return folders.get(name)


def battery():
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_Battery | Select-Object -First 1 EstimateChargeRemaining,BatteryStatus | ConvertTo-Json -Compress)"],
            capture_output=True, text=True, timeout=15, creationflags=0x08000000)
        data = json.loads(out.stdout.strip() or "{}")
        level = data.get("EstimateChargeRemaining")
        status = data.get("BatteryStatus")
        if level is None:
            return "Não consegui ler a bateria."
        charging = status == 2
        return f"Bateria em {level}%" + (" e carregando." if charging else "; na bateria.")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return "Não consegui ler a bateria."


def weather(city):
    try:
        data = http_json("https://wttr.in/" + urllib.parse.quote(city) + "?format=j1", timeout=20)
        current = (data.get("current_condition") or [{}])[0]
        temp = current.get("temp_C")
        feels = current.get("FeelsLikeC")
        desc = ((current.get("lang_pt") or current.get("weatherDesc") or [{}])[0].get("value") or "").strip()
        humidity = current.get("humidity")
        if temp is None:
            return "Não consegui pegar o clima agora."
        return f"Clima em {city}: {desc}, {temp}°C (sensação {feels}°C), umidade {humidity}%."
    except (OSError, ValueError, KeyError, urllib.error.URLError):
        return "Não consegui consultar o clima agora."


# --------------------------------------------------------------------------
# Entradas
# --------------------------------------------------------------------------

def run(text):
    _CURRENT["q"] = text
    try:
        return handle(text)
    except Exception as exc:  # nunca deixa o app sem resposta
        log.exception("handle falhou")
        return {"ok": False, "answer": "Erro interno do Atticus. Veja o log em brain.log para detalhes.", "speak": None, "source": "error", "version": VERSION}


def selftest():
    checks = []
    checks.append(("norm", norm("Olá  MUNDO!") == "ola mundo"))
    checks.append(("math", safe_math("12 * 8") == "96"))
    checks.append(("percent", percent_of("15% de 320") == "15% de 320 = 48"))
    checks.append(("alias chrome", ALIAS_TO_TARGET.get("chrome") == "chrome"))
    checks.append(("folders", special_folder("downloads") is not None))
    checks.append(("settings", isinstance(settings(), dict)))
    checks.append(("windows", bool(user32) if os.name == "nt" else True))
    # Testa posições nomeadas (salva e lê de volta)
    checks.append(("mouse_pos", (lambda: (save_mouse_position("teste_pos", 100, 200) or True) and (get_mouse_position("teste_pos") == (100, 200)))()))
    # Testa lista de posições (não vazio após salvar)
    checks.append(("mouse_pos_list", list_mouse_positions().startswith("Posições salvas:")))
    # Testa info de janela ativa (só verifica que não trava)
    checks.append(("active_window", isinstance(active_window_info(), str)))
    # Testa open_site_in_chrome (não abre navegador de verdade, só verifica retorno)
    checks.append(("web_open", isinstance(open_site_in_chrome("example.com"), str)))
    checks.append(("web_search", isinstance(search_google("clima sao paulo"), str)))
    failed = [name for name, ok in checks if not ok]
    for name, ok in checks:
        print(("OK  " if ok else "FAIL") + " " + name)
    return 0 if not failed else 1


def main(argv):
    if "--selftest" in argv:
        return selftest()

    if "--json" in argv:
        try:
            payload = json.loads(sys.stdin.read() or "{}")
        except ValueError:
            payload = {}
        text = str(payload.get("text", "")).strip()
        result = run(text) if text else {"ok": False, "answer": "", "source": "empty"}
        sys.stdout.write(json.dumps(result, ensure_ascii=False))
        return 0

    if "--ask" in argv:
        idx = argv.index("--ask")
        text = " ".join(argv[idx + 1:]).strip()
        if not text and not sys.stdin.isatty():
            text = sys.stdin.read().strip()
        result = run(text) if text else {"ok": False, "answer": "Nada para responder."}
        sys.stdout.write(result["answer"])
        return 0 if result.get("ok") else 1

    if "--version" in argv:
        print(VERSION)
        return 0

    print(json.dumps({"_comment": "uso: --ask texto | --json | --selftest", "version": VERSION}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
