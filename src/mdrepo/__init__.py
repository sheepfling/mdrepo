"""Repository-aware Markdown policy CLI and stable package metadata."""

from importlib.metadata import PackageNotFoundError, version

from mdrepo._metadata import DISTRIBUTION_NAME

__all__ = ["__version__"]

try:
    __version__: str = version(DISTRIBUTION_NAME)
except PackageNotFoundError:
    __version__ = "0+unknown"
