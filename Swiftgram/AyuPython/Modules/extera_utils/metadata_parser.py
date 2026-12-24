import ast

MAX_SOURCE_BYTES = 8 * 1024 * 1024
MAX_STATEMENT_CHARS = 64 * 1024
ALLOWED_KEYS = frozenset(("__id__", "__name__", "__description__", "__author__", "__version__", "__icon__", "__min_version__", "__app_version__", "__sdk_version__", "__requirements__", "__requires__", "__dependencies__"))


def get_metadata(file_path):
    import _ayu_inspect
    with open(file_path, "rb") as file:
        data = file.read(MAX_SOURCE_BYTES + 1)
    if len(data) > MAX_SOURCE_BYTES:
        raise ValueError("the plugin file is too big")
    found = _ayu_inspect.metadata(ast.parse(data, str(file_path)))
    return {"__" + key + "__": value for key, value in found.items() if "__" + key + "__" in ALLOWED_KEYS and len(str(value)) <= MAX_STATEMENT_CHARS}
