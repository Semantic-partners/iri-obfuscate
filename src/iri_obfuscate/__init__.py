"""Generate copies of Turtle ontologies with opaque, hashed IRIs."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("iri-obfuscate")
except PackageNotFoundError:  # running from a source checkout without install
    __version__ = "0.0.0"
