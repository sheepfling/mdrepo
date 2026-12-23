"""Repository-aware Markdown policy CLI and stable package metadata."""

from importlib import metadata

from mdrepo import _metadata

__all__ = ["__version__"]

try:
    __version__: str = metadata.version(_metadata.DISTRIBUTION_NAME)
except metadata.PackageNotFoundError:
    __version__ = "0+unknown"
