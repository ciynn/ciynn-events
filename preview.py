"""Preview the built website at http://localhost:8000, the way GitHub Pages serves it.

The site's links leave off .html (/news serves news.html), which opening the files straight from disk can't do.
Run after build_site.py:   python preview.py      (Ctrl+C to stop)
"""
import functools
import http.server
from pathlib import Path

SITE = Path(__file__).resolve().parent / "site"
PORT = 8000


class Handler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        real = Path(super().translate_path(path))
        page = real.with_name(real.name + ".html")
        # like GitHub Pages: /news is news.html, even though there is also a news/ folder (/news/ is the folder)
        if not path.split("?", 1)[0].endswith("/") and not real.is_file() and page.is_file():
            return str(page)
        return str(real)


if __name__ == "__main__":
    server = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), functools.partial(Handler, directory=str(SITE)))
    print(f"Previewing {SITE} at http://localhost:{PORT}/  (Ctrl+C to stop)")
    server.serve_forever()
