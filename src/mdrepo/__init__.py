"""Repository-aware Markdown policy CLI and stable package metadata."""

from importlib import metadata as _metadata_api

from mdrepo._metadata import DISTRIBUTION_NAME as _DISTRIBUTION_NAME

__all__ = ["__version__"]

try:
    __version__ = _metadata_api.version(_DISTRIBUTION_NAME)
except _metadata_api.PackageNotFoundError:
    __version__ = "0+unknown"
