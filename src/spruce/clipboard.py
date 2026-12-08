"""Clipboard access without required dependencies.

Uses pyperclip if installed, otherwise the Win32 API (Windows), pbcopy/pbpaste (macOS),
or wl-clipboard / xclip / xsel (Linux).
"""

import subprocess
import sys


def _win_api():
	import ctypes
	from ctypes import wintypes
	u32 = ctypes.WinDLL("user32", use_last_error=True)
	k32 = ctypes.WinDLL("kernel32", use_last_error=True)
	u32.OpenClipboard.argtypes = [wintypes.HWND]
	u32.OpenClipboard.restype = wintypes.BOOL
	u32.GetClipboardData.argtypes = [wintypes.UINT]
	u32.GetClipboardData.restype = wintypes.HANDLE
	u32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
	u32.SetClipboardData.restype = wintypes.HANDLE
	u32.EmptyClipboard.restype = wintypes.BOOL
	u32.CloseClipboard.restype = wintypes.BOOL
	k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
	k32.GlobalAlloc.restype = wintypes.HGLOBAL
	k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
	k32.GlobalLock.restype = wintypes.LPVOID
	k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
	return ctypes, u32, k32


def _win_open(u32):
	import time
	for _ in range(20):
		if u32.OpenClipboard(None):
			return
		time.sleep(0.05)
	raise RuntimeError("could not open the Windows clipboard")


CF_UNICODETEXT = 13


def read():
	try:
		import pyperclip
		return pyperclip.paste()
	except ImportError:
		pass
	if sys.platform == "win32":
		ctypes, u32, k32 = _win_api()
		_win_open(u32)
		try:
			h = u32.GetClipboardData(CF_UNICODETEXT)
			if not h:
				return ""
			p = k32.GlobalLock(h)
			text = ctypes.wstring_at(p)
			k32.GlobalUnlock(h)
		finally:
			u32.CloseClipboard()
		return text.replace("\r\n", "\n")
	for cmd in (["pbpaste"], ["wl-paste", "--no-newline"], ["xclip", "-selection", "clipboard", "-o"], ["xsel", "-b", "-o"]):
		try:
			return subprocess.run(cmd, capture_output=True, check=True).stdout.decode("utf-8")
		except (FileNotFoundError, subprocess.CalledProcessError):
			continue
	raise RuntimeError("no clipboard tool found (pip install pyperclip, or install wl-clipboard/xclip)")


def write(text):
	try:
		import pyperclip
		pyperclip.copy(text)
		return
	except ImportError:
		pass
	if sys.platform == "win32":
		ctypes, u32, k32 = _win_api()
		data = (text.replace("\r\n", "\n").replace("\n", "\r\n") + "\0").encode("utf-16-le")
		h = k32.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
		p = k32.GlobalLock(h)
		ctypes.memmove(p, data, len(data))
		k32.GlobalUnlock(h)
		_win_open(u32)
		try:
			u32.EmptyClipboard()
			if not u32.SetClipboardData(CF_UNICODETEXT, h):
				raise RuntimeError("SetClipboardData failed")
		finally:
			u32.CloseClipboard()
		return
	for cmd in (["pbcopy"], ["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "-b", "-i"]):
		try:
			subprocess.run(cmd, input=text.encode("utf-8"), check=True)
			return
		except (FileNotFoundError, subprocess.CalledProcessError):
			continue
	raise RuntimeError("no clipboard tool found (pip install pyperclip, or install wl-clipboard/xclip)")
