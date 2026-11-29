import os, runpy, traceback, sys, types

PORT = 5077

def start(data_dir):
    os.makedirs(data_dir, exist_ok=True)
    os.chdir(data_dir)

    # وحدة telegram وهمية عشان app.py ما يحاولش يعمل pip install
    fake = types.ModuleType("telegram")
    fake.Update = object
    fake.ext = types.ModuleType("telegram.ext")
    fake.ext.Application = object
    fake.ext.CommandHandler = object
    fake.ext.ContextTypes = object
    sys.modules["telegram"] = fake
    sys.modules["telegram.ext"] = fake.ext

    import flask
    _orig = flask.Flask.run

    def _run(self, *a, **kw):
        kw.pop("host", None)
        kw.pop("port", None)
        kw.update(host="127.0.0.1", port=PORT, debug=False,
                  use_reloader=False, threaded=True)
        return _orig(self, **kw)

    flask.Flask.run = _run

    try:
        here = os.path.dirname(os.path.abspath(__file__))
        runpy.run_path(os.path.join(here, "app.py"), run_name="__main__")
    except Exception:
        traceback.print_exc()
