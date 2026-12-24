import os

__version__ = "2026.11.20"


def where():
    path = os.environ.get("SSL_CERT_FILE")
    if path and os.path.isfile(path):
        return path
    import ssl
    return ssl.get_default_verify_paths().cafile or ""


def contents():
    with open(where(), encoding="ascii") as file:
        return file.read()
