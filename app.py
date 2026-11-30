"""Run the Setlist Forge web app.

    python3 app.py

then open http://127.0.0.1:5055
"""

import os

from setlistforge.web import create_app

app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5055"))
    debug = bool(os.environ.get("DEBUG"))
    print("Setlist Forge running on http://127.0.0.1:%d" % port)
    app.run(host="127.0.0.1", port=port, debug=debug)
