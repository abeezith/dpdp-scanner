import os
import sys


def selftest(out_path: str) -> int:
    """Used by CI: the windowed exe cannot print, so it writes what it can load."""
    lines = []
    try:
        import webview  # noqa: F401
        lines.append("webview: yes")
    except Exception as e:  # pragma: no cover
        lines.append(f"webview: no ({e})")
    from dpdp_scanner import media
    from dpdp_scanner.webui import _ui_dir
    lines.append("ui: " + ("yes" if os.path.isfile(os.path.join(_ui_dir(), "index.html")) else "no"))
    lines.append("faces: " + ("yes" if media.faces_available() else "no"))
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 0


def main() -> int:
    if len(sys.argv) > 2 and sys.argv[1] == "--selftest":
        return selftest(sys.argv[2])
    if os.environ.get("DPDP_CLASSIC_UI") != "1":
        try:
            from dpdp_scanner.webui import main as web_main
            return web_main()
        except Exception:
            pass  # no WebView2 / pywebview: use the classic window
    from dpdp_scanner.gui import main as tk_main
    return tk_main()


if __name__ == "__main__":
    sys.exit(main())
