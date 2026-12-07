
import threading
import webbrowser

from waitress import serve
from app import app

URL = "http://127.0.0.1:5050"


def open_browser():
    webbrowser.open(URL)


def main():
    print("Starting ApplyLog...")
    print(f"Opening {URL}")

    threading.Timer(1.0, open_browser).start()

    serve(
        app,
        host="127.0.0.1",
        port=5050
    )


if __name__ == "__main__":
    main()
