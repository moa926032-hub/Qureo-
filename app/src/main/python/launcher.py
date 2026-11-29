import os, runpy, traceback

PORT = 5077

def start(data_dir):
    os.makedirs(data_dir, exist_ok=True)
    os.chdir(data_dir)  # users_db.json is created here (app private storage)
    import flask
    _orig = flask.Flask.run

    def _run(self, *a, **kw):
        kw.pop("host", None); kw.pop("port", None)
        kw.update(host="127.0.0.1", port=PORT, debug=False, use_reloader=False)
        return _orig(self, **kw)

    flask.Flask.run = _run
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        runpy.run_path(os.path.join(here, "app.py"), run_name="__main__")
    except Exception:
        traceback.print_exc()
