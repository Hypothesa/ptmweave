"""ptmweave: PTM and regulatory networks from public databases, restricted to the entities in your data."""
__version__ = "0.1.0"

from .network import FORMAT, Network, check, read

__all__ = ["FORMAT", "Network", "__version__", "check", "read"]
