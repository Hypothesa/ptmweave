"""ptmweave: PTM and regulatory networks from public databases, restricted to the entities in your data."""
__version__ = "0.1.0"

__all__ = ["FORMAT", "Network", "__version__", "build", "check", "read"]

# Imported on first use (PEP 562), so that `import ptmweave` and the light CLI commands do not load pandas.
_LAZY = {"build": ".build", "FORMAT": ".network", "Network": ".network", "check": ".network", "read": ".network"}


def __getattr__(name):
    if name in _LAZY:
        import importlib

        value = getattr(importlib.import_module(_LAZY[name], __name__), name)
        globals()[name] = value
        return value
    raise AttributeError(f"module 'ptmweave' has no attribute {name!r}")


def __dir__():
    return sorted([*globals(), *_LAZY])
