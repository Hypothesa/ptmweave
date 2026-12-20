import ptmweave


def test_version():
    assert ptmweave.__version__ == "0.1.0"


def test_submodules_and_exports_load_on_first_use():
    """A fresh interpreter: `import ptmweave` loads no pandas, and submodules and exports still resolve by attribute
    (the release smoke test calls ptmweave.network.schema())."""
    import subprocess
    import sys

    code = ("import sys, json, ptmweave; assert 'pandas' not in sys.modules; "
            "json.dumps(ptmweave.network.schema()); assert callable(ptmweave.build); "
            "assert ptmweave.graph.FORMAT and ptmweave.Network; print('ok')")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "ok"
