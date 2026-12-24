import threading

flags = {}


def sem_unlink(name):
    return None


class SemLock:
    SEM_VALUE_MAX = 2147483647

    def __init__(self, kind, value, maxvalue, name=None, unlink=True):
        self.kind = kind
        self.maxvalue = maxvalue
        self.handle = id(self)
        self.name = None
        self._value = value
        self._owner = None
        self._depth = 0
        self._changed = threading.Condition(threading.Lock())

    @classmethod
    def _rebuild(cls, *args):
        raise OSError("iOS does not let apps start processes")

    def acquire(self, block=True, timeout=None):
        me = threading.get_ident()
        with self._changed:
            if self.kind == 0 and self._depth > 0 and self._owner == me:
                self._depth += 1
                return True
            if self._value <= 0:
                limit = None if timeout is None else max(0.0, timeout)
                if not block or not self._changed.wait_for(lambda: self._value > 0, limit):
                    return False
            self._value -= 1
            self._depth += 1
            self._owner = me
            return True

    def release(self):
        with self._changed:
            if self.kind == 0:
                if self._depth <= 0 or self._owner != threading.get_ident():
                    raise AssertionError("attempt to release recursive lock not owned by thread")
                if self._depth > 1:
                    self._depth -= 1
                    return
            elif self._value >= self.maxvalue:
                raise ValueError("semaphore or lock released too many times")
            self._value += 1
            self._depth -= 1
            self._changed.notify()

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *args):
        self.release()

    def _count(self):
        return self._depth

    def _is_mine(self):
        return self._depth > 0 and self._owner == threading.get_ident()

    def _get_value(self):
        return self._value

    def _is_zero(self):
        return self._value == 0

    def _after_fork(self):
        self._depth = 0
