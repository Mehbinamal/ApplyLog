
import ctypes
import threading
import webbrowser

from ctypes import wintypes
from waitress import serve
from app import app


URL = "http://127.0.0.1:5050"

MUTEX_NAME = "Local\\ApplyLog_SingleInstance"
ERROR_ALREADY_EXISTS = 183

# Keep this handle alive for the lifetime of the application.
_mutex_handle = None


def acquire_instance_lock():
    global _mutex_handle

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    kernel32.CreateMutexW.argtypes = [
        wintypes.LPVOID,
        wintypes.BOOL,
        wintypes.LPCWSTR
    ]
    kernel32.CreateMutexW.restype = wintypes.HANDLE

    _mutex_handle = kernel32.CreateMutexW(
        None,
        False,
        MUTEX_NAME
    )

    if not _mutex_handle:
        raise ctypes.WinError(ctypes.get_last_error())

    return ctypes.get_last_error() != ERROR_ALREADY_EXISTS


def open_browser():
    webbrowser.open(URL)


def main():
    global _mutex_handle

    try:
        is_first_instance = acquire_instance_lock()

        if not is_first_instance:
            print("ApplyLog is already running.")
            print("Opening the existing application...")
            open_browser()
            return

        print("Starting ApplyLog...")
        print(f"Opening {URL}")

        threading.Timer(1.0, open_browser).start()

        serve(
            app,
            host="127.0.0.1",
            port=5050
        )

    finally:
        if _mutex_handle:
            kernel32 = ctypes.WinDLL("kernel32")
            kernel32.CloseHandle(_mutex_handle)
            _mutex_handle = None


if __name__ == "__main__":
    main()
