import hashlib

import dev_server


class ElyxDevServer:
    original_method = None
    hash_cache = {}

    @classmethod
    def get_file_hash(cls, filepath):
        with open(filepath, "rb") as file:
            found = hashlib.sha256(file.read()).hexdigest()
        cls.hash_cache[str(filepath)] = found
        return found

    @classmethod
    def setup(cls):
        cls.original_method = getattr(dev_server.DevServer, "start", None)

    @classmethod
    def teardown(cls):
        cls.hash_cache.clear()

    @staticmethod
    def cmpss(rs):
        return rs
