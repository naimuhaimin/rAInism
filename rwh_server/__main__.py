"""python -m rwh_server [--port 5000]  -> http://127.0.0.1:5000 (single machine; see docs/USER_SYSTEM.md section 9)."""
import argparse

from . import create_app

p = argparse.ArgumentParser(prog="python -m rwh_server")
p.add_argument("--port", type=int, default=5000)
a = p.parse_args()
create_app().run(host="127.0.0.1", port=a.port, debug=False, threaded=True)
