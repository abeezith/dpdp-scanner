import os
import sys

if len(sys.argv) > 1:
    from .cli import main
    sys.exit(main())

if os.environ.get("DPDP_CLASSIC_UI") != "1":
    try:
        from .webui import main as web_main
        sys.exit(web_main())
    except Exception:
        pass
from .gui import main

sys.exit(main())
