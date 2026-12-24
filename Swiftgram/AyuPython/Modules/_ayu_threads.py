import concurrent.futures
import itertools
import threading
import time
import types
import weakref
import _ayu
import _ayu_java
import _ayu_jlang
from _ayu_java import JavaObject, ArrayList, notify, run_callable, is_phantom, register, implements

_names = itertools.count(0)
_threads = threading.local()


def same(left, right):
    return left is right or (isinstance(left, types.MethodType) and left == right)


def block(condition, ready, seconds=None):
    space = _ayu.current()
    end = None if seconds is None else time.monotonic() + max(0.0, seconds)
    while not ready():
        left = 1.0 if end is None else end - time.monotonic()
        if left <= 0:
            return False
        condition.wait(min(left, 1.0))
        if space.closed:
            raise SystemExit("the plugin is stopped")
    return True


class _Unit(JavaObject):
    _path = "java.util.concurrent.TimeUnit"

    def __init__(self, name, milliseconds):
        self.title = name
        self.scale = milliseconds

    def _to(self, value, scale):
        return int(value * self.scale / scale)

    def toNanos(self, value):
        return self._to(value, 0.000001)

    def toMicros(self, value):
        return self._to(value, 0.001)

    def toMillis(self, value):
        return self._to(value, 1)

    def toSeconds(self, value):
        return self._to(value, 1000)

    def toMinutes(self, value):
        return self._to(value, 60000)

    def toHours(self, value):
        return self._to(value, 3600000)

    def toDays(self, value):
        return self._to(value, 86400000)

    def convert(self, value, unit):
        return int(value * unit.scale / self.scale)

    def sleep(self, value):
        Thread.sleep(value * self.scale)

    def name(self):
        return self.title

    def toString(self):
        return self.title


class TimeUnit(JavaObject):
    _path = "java.util.concurrent.TimeUnit"
    NANOSECONDS = _Unit("NANOSECONDS", 0.000001)
    MICROSECONDS = _Unit("MICROSECONDS", 0.001)
    MILLISECONDS = _Unit("MILLISECONDS", 1)
    SECONDS = _Unit("SECONDS", 1000)
    MINUTES = _Unit("MINUTES", 60000)
    HOURS = _Unit("HOURS", 3600000)
    DAYS = _Unit("DAYS", 86400000)

    @staticmethod
    def values():
        return ArrayList([TimeUnit.NANOSECONDS, TimeUnit.MICROSECONDS, TimeUnit.MILLISECONDS, TimeUnit.SECONDS, TimeUnit.MINUTES, TimeUnit.HOURS, TimeUnit.DAYS])

    @staticmethod
    def valueOf(name):
        return getattr(TimeUnit, str(name))


def seconds(value=None, unit=None):
    if value is None:
        return None
    return float(value) * getattr(unit, "scale", 1) / 1000


class Thread(JavaObject):
    _path = "java.lang.Thread"
    MIN_PRIORITY = 1
    NORM_PRIORITY = 5
    MAX_PRIORITY = 10

    def __init__(self, *args, **kwargs):
        self._setup(args)

    def _setup(self, args=()):
        self.target = next((item for item in args if item is not None and not isinstance(item, (str, int)) and not is_phantom(item)), None)
        self.title = next((item for item in args if isinstance(item, str)), None) or "Thread-" + str(next(_names))
        self.stopped = False
        self.handler = None
        self.priority = 5
        self.daemon = False
        self._native = None
        self._signal = threading.Condition()

    def __getattr__(self, name):
        if name in ("_native", "_signal", "target", "title", "stopped", "handler", "priority", "daemon"):
            self._setup()
            return self.__dict__[name]
        return super().__getattr__(name)

    def run(self):
        run_callable(self.target)

    def start(self):
        if self._native is not None:
            raise _ayu_jlang.IllegalThreadStateException("the thread is already started")
        self._native = threading.Thread(target=self._execute, name=self.title, daemon=True)
        self._native.start()

    def _execute(self):
        _threads.current = self
        try:
            self.run()
        except Exception as error:
            if self.handler is not None:
                notify(self.handler, "uncaughtException", self, error)
            else:
                _ayu.report(error, self.title)

    def interrupt(self):
        with self._signal:
            self.stopped = True
            self._signal.notify_all()

    def isInterrupted(self):
        return self.stopped

    @staticmethod
    def interrupted():
        mine = Thread.currentThread()
        value = mine.stopped
        mine.stopped = False
        return value

    def isAlive(self):
        return self._native is not None and self._native.is_alive()

    def join(self, milliseconds=None, *args):
        if self._native is None:
            return
        space = _ayu.current()
        end = None if not milliseconds else time.monotonic() + float(milliseconds) / 1000
        while self._native.is_alive() and not space.closed:
            left = 1.0 if end is None else end - time.monotonic()
            if left <= 0:
                return
            self._native.join(min(left, 1.0))

    def getName(self):
        return self.title

    def setName(self, name):
        self.title = str(name)

    def setDaemon(self, value=True):
        self.daemon = bool(value)

    def isDaemon(self):
        return self.daemon

    def setPriority(self, value=5):
        self.priority = int(value)

    def getPriority(self):
        return self.priority

    def getId(self):
        return self._native.ident if self._native is not None and self._native.ident else id(self) & 0xffff

    threadId = getId

    def getStackTrace(self):
        return ArrayList()

    def getContextClassLoader(self):
        return _ayu_java.class_loader

    def setUncaughtExceptionHandler(self, handler=None):
        self.handler = handler

    def __eq__(self, other):
        return self is other or (isinstance(other, Thread) and self._native is not None and other._native is self._native)

    def __hash__(self):
        return hash(self.getId())

    def toString(self):
        return "Thread[" + self.title + "," + str(self.priority) + ",main]"

    @staticmethod
    def currentThread():
        found = getattr(_threads, "current", None)
        if found is None:
            native = threading.current_thread()
            found = Thread(None, "main" if _ayu.current().worker().current() else native.name)
            found._native = native
            _threads.current = found
        return found

    @staticmethod
    def sleep(milliseconds, *args):
        mine = Thread.currentThread()
        with mine._signal:
            if block(mine._signal, lambda: mine.stopped, float(milliseconds) / 1000):
                mine.stopped = False
                raise _ayu_jlang.InterruptedException("sleep interrupted")

    @staticmethod
    def onSpinWait():
        time.sleep(0)

    @staticmethod
    def holdsLock(*args):
        return False

    @staticmethod
    def activeCount():
        return threading.active_count()

    @staticmethod
    def setDefaultUncaughtExceptionHandler(*args):
        pass

    @staticmethod
    def getDefaultUncaughtExceptionHandler():
        return None


setattr(Thread, "yield", staticmethod(Thread.onSpinWait))


class TimerTask(JavaObject):
    _path = "java.util.TimerTask"
    cancelled = False

    def run(self):
        pass

    def cancel(self):
        found = not self.cancelled
        self.cancelled = True
        return found

    def scheduledExecutionTime(self):
        return int(time.time() * 1000)


class Timer(JavaObject):
    _path = "java.util.Timer"

    def __init__(self, *args):
        self.worker = _ayu.Worker(_ayu.current(), next((item for item in args if isinstance(item, str)), "timer"))
        _ayu.current().workers["timer:" + str(id(self))] = self.worker

    def _fire(self, task, period):
        if getattr(task, "cancelled", False):
            return
        if period:
            self.worker.post(self._fire, (task, period), period)
        run_callable(task)

    def schedule(self, task, delay, period=None):
        if hasattr(delay, "getTime"):
            delay = delay.getTime() - time.time() * 1000
        self.worker.post(self._fire, (task, float(period) / 1000 if period else None), max(0.0, float(delay)) / 1000)

    scheduleAtFixedRate = schedule

    def cancel(self):
        self.worker.close()

    def purge(self):
        return 0


class Future(JavaObject):
    _path = "java.util.concurrent.Future"

    def __init__(self, task=None, result=None):
        self.task = task
        self.condition = threading.Condition()
        self.done = False
        self.cancelled = False
        self.running = False
        self.result = result
        self.failure = None
        self.listeners = []

    def run(self):
        with self.condition:
            if self.done or self.running:
                return
            self.running = True
        try:
            call = getattr(self.task, "call", None) if not isinstance(self.task, types.FunctionType) else None
            value = call() if callable(call) and not is_phantom(call) and implements(self.task, "call") else run_callable(self.task)
        except Exception as error:
            _ayu.report(error, "Future")
            self._finish(None, error)
            return
        self._finish(value if value is not None else self.result, None)

    execute = run

    def _finish(self, value, failure, cancelled=False):
        with self.condition:
            if self.done:
                return False
            self.done = True
            self.cancelled = cancelled
            self.result = value
            self.failure = failure
            listeners, self.listeners = self.listeners, []
            self.condition.notify_all()
        for listener in listeners:
            _ayu.guard(listener)
        return True

    def _listen(self, listener):
        with self.condition:
            if not self.done:
                self.listeners.append(listener)
                return
        listener()

    def get(self, value=None, unit=None):
        with self.condition:
            if not block(self.condition, lambda: self.done, seconds(value, unit)):
                raise _ayu_jlang.TimeoutException("the task did not finish in time")
        if self.cancelled:
            raise _ayu_jlang.CancellationException("the task is cancelled")
        if self.failure is not None:
            raise _ayu_jlang.ExecutionException(str(self.failure)) from self.failure
        return self.result

    def join(self):
        return self.get()

    def isDone(self):
        return self.done

    def isCancelled(self):
        return self.cancelled

    def cancel(self, *args):
        return self._finish(None, None, True)


class CompletableFuture(Future):
    _path = "java.util.concurrent.CompletableFuture"

    def complete(self, value=None):
        return self._finish(value, None)

    def completeExceptionally(self, error):
        return self._finish(None, error if isinstance(error, BaseException) else RuntimeError(str(error)))

    def getNow(self, value):
        return self.get() if self.done else value

    def isCompletedExceptionally(self):
        return self.done and (self.failure is not None or self.cancelled)

    def _then(self, step, background=False):
        out = CompletableFuture()

        def fire():
            try:
                step(out)
            except Exception as error:
                out._finish(None, error)
        self._listen((lambda: _pool().submit(fire)) if background else fire)
        return out

    def _pass(self, action, background=False):
        def step(out):
            if self.failure is not None or self.cancelled:
                out._finish(None, self.failure or _ayu_jlang.CancellationException("the task is cancelled"))
            else:
                action(out)
        return self._then(step, background)

    def thenApply(self, fn, background=False):
        return self._pass(lambda out: out.complete(notify(fn, "apply", self.result)), background)

    def thenAccept(self, fn, background=False):
        return self._pass(lambda out: out.complete(notify(fn, "accept", self.result) and None), background)

    def thenRun(self, fn, background=False):
        return self._pass(lambda out: out.complete(run_callable(fn) and None), background)

    def thenCompose(self, fn, background=False):
        def action(out):
            inner = notify(fn, "apply", self.result)
            inner._listen(lambda: out._finish(inner.result, inner.failure))
        return self._pass(action, background)

    def thenCombine(self, other, fn):
        return self._pass(lambda out: other._listen(lambda: out.complete(notify(fn, "apply", self.result, other.result))))

    def thenApplyAsync(self, fn, *args):
        return self.thenApply(fn, True)

    def thenAcceptAsync(self, fn, *args):
        return self.thenAccept(fn, True)

    def thenRunAsync(self, fn, *args):
        return self.thenRun(fn, True)

    def thenComposeAsync(self, fn, *args):
        return self.thenCompose(fn, True)

    def exceptionally(self, fn):
        return self._then(lambda out: out.complete(notify(fn, "apply", self.failure)) if self.failure is not None else out.complete(self.result))

    def handle(self, fn, *args):
        return self._then(lambda out: out.complete(notify(fn, "apply", self.result, self.failure)))

    def whenComplete(self, fn, *args):
        def step(out):
            notify(fn, "accept", self.result, self.failure)
            out._finish(self.result, self.failure)
        return self._then(step)

    def orTimeout(self, value, unit=None):
        _ayu.current().worker("timer").post(lambda: self.completeExceptionally(_ayu_jlang.TimeoutException("timeout")), (), seconds(value, unit))
        return self

    @staticmethod
    def _start(task, name, args):
        future = CompletableFuture()

        def run():
            try:
                value = notify_raising(task, name) if name else run_callable(task)
            except Exception as error:
                future.completeExceptionally(error)
                return
            future.complete(value)
        executor = next((item for item in args if hasattr(item, "execute")), None)
        executor.execute(run) if executor is not None else _pool().submit(run)
        return future

    @staticmethod
    def supplyAsync(task, *args):
        return CompletableFuture._start(task, "get", args)

    @staticmethod
    def runAsync(task, *args):
        return CompletableFuture._start(task, "", args)

    @staticmethod
    def completedFuture(value):
        future = CompletableFuture()
        future.complete(value)
        return future

    @staticmethod
    def failedFuture(error):
        future = CompletableFuture()
        future.completeExceptionally(error)
        return future

    @staticmethod
    def _gather(items, enough):
        futures = [item for value in items for item in (value if isinstance(value, (list, tuple)) else (value,))]
        out = CompletableFuture()
        if not futures:
            out.complete(None)
        for future in futures:
            future._listen(lambda future=future: enough(out, futures, future))
        return out

    @staticmethod
    def allOf(*items):
        def enough(out, futures, last):
            if all(future.done for future in futures):
                failure = next((future.failure for future in futures if future.failure is not None), None)
                out._finish(None, failure)
        return CompletableFuture._gather(items, enough)

    @staticmethod
    def anyOf(*items):
        return CompletableFuture._gather(items, lambda out, futures, last: out._finish(last.result, last.failure))


def notify_raising(listener, method, *args):
    if implements(listener, method):
        return getattr(listener, method)(*args)
    if callable(listener):
        return listener(*args)
    return notify(listener, method, *args)


def _shut(space):
    for executor in list(space.state.get("executors") or ()):
        executor.closed = True
        executor.pool.shutdown(wait=False, cancel_futures=True)


_ayu.closers.append(_shut)


def _pool():
    state = _ayu.current().state
    found = state.get("pool")
    if found is None:
        found = Executor(32)
        state["pool"] = found
    return found


class Executor(JavaObject):
    _path = "java.util.concurrent.ExecutorService"

    def __init__(self, *args):
        numbers = [item for item in args if isinstance(item, int) and not isinstance(item, bool)]
        size = max(numbers[:2]) if numbers else 32
        self.closed = False
        self.factory = next((item for item in args if implements(item, "newThread")), None)
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(size, 64)), thread_name_prefix="pool")
        self.timer = None
        self.pending = set()
        self.lock = threading.Lock()
        _ayu.current().state.setdefault("executors", weakref.WeakSet()).add(self)

    def _launch(self, future):
        if self.closed and self.timer is None:
            raise _ayu_jlang.RejectedExecutionException("the executor is shut down")
        with self.lock:
            self.pending.add(future)
        future._listen(lambda: self.pending.discard(future))
        self.pool.submit(future.run)
        return future

    def _clock(self):
        if self.timer is None:
            self.timer = _ayu.Worker(_ayu.current(), "scheduler")
            _ayu.current().workers["scheduler:" + str(id(self))] = self.timer
        return self.timer

    def submit(self, task, result=None, *args):
        if self.closed:
            raise _ayu_jlang.RejectedExecutionException("the executor is shut down")
        return self._launch(Future(task, result))

    def execute(self, task):
        self.submit(task)

    def schedule(self, task, delay, unit=None):
        future = Future(task)

        def fire():
            if not self.closed and not future.done:
                self._launch(future)
        self._clock().post(fire, (), seconds(delay, unit))
        return future

    def _repeat(self, task, delay, period, unit, fixed):
        future = Future(task)
        pause = max(0.001, seconds(period, unit))

        def step():
            if self.closed or future.done:
                return
            began = time.monotonic()
            try:
                run_callable(task)
            except Exception as error:
                _ayu.report(error, "Executor")
                future._finish(None, error)
                return
            wait = max(0.0, pause - (time.monotonic() - began)) if fixed else pause
            self._clock().post(fire, (), wait)

        def fire():
            if not self.closed and not future.done:
                self.pool.submit(step)
        self._clock().post(fire, (), seconds(delay, unit))
        return future

    def scheduleAtFixedRate(self, task, delay, period, unit=None):
        return self._repeat(task, delay, period, unit, True)

    def scheduleWithFixedDelay(self, task, delay, period, unit=None):
        return self._repeat(task, delay, period, unit, False)

    def invokeAll(self, tasks, value=None, unit=None):
        out = ArrayList([self.submit(task) for task in tasks])
        end = None if value is None else time.monotonic() + seconds(value, unit)
        for future in out:
            with future.condition:
                block(future.condition, lambda: future.done, None if end is None else end - time.monotonic())
        return out

    def invokeAny(self, tasks, *args):
        return CompletableFuture.anyOf(self.invokeAll(tasks)).get()

    def shutdown(self):
        self.closed = True

    close = shutdown

    def shutdownNow(self):
        self.closed = True
        with self.lock:
            waiting = [future for future in self.pending if not future.running]
        for future in waiting:
            future.cancel()
        return ArrayList([future.task for future in waiting])

    def isShutdown(self):
        return self.closed

    def isTerminated(self):
        return self.closed and not self.pending

    def awaitTermination(self, value=None, unit=None):
        end = None if value is None else time.monotonic() + seconds(value, unit)
        for future in list(self.pending):
            with future.condition:
                if not block(future.condition, lambda: future.done, None if end is None else end - time.monotonic()):
                    return False
        return True

    def getActiveCount(self):
        return sum(1 for future in list(self.pending) if future.running)

    def getPoolSize(self):
        return len(self.pool._threads)

    def postRunnable(self, task, delay=0, *args):
        self.schedule(task, delay) if delay else self.submit(task)


class Executors(JavaObject):
    _path = "java.util.concurrent.Executors"

    @staticmethod
    def _make(size):
        def build(*args):
            numbers = [item for item in args if isinstance(item, int) and not isinstance(item, bool)]
            return Executor(numbers[0] if numbers and size != 1 else size)
        return build


Executors.newSingleThreadExecutor = staticmethod(Executors._make(1))
Executors.newSingleThreadScheduledExecutor = staticmethod(Executors._make(1))
Executors.newFixedThreadPool = staticmethod(Executors._make(4))
Executors.newScheduledThreadPool = staticmethod(Executors._make(4))
Executors.newWorkStealingPool = staticmethod(Executors._make(8))
Executors.newCachedThreadPool = staticmethod(lambda *args: Executor(32))
Executors.newVirtualThreadPerTaskExecutor = staticmethod(lambda *args: Executor(32))


class CountDownLatch(JavaObject):
    _path = "java.util.concurrent.CountDownLatch"

    def __init__(self, count=1):
        self.count = int(count)
        self.condition = threading.Condition()

    def countDown(self):
        with self.condition:
            self.count = max(0, self.count - 1)
            if not self.count:
                self.condition.notify_all()

    def getCount(self):
        return self.count

    def _wait(self, value=None, unit=None):
        with self.condition:
            return block(self.condition, lambda: self.count == 0, seconds(value, unit))


class Semaphore(JavaObject):
    _path = "java.util.concurrent.Semaphore"

    def __init__(self, permits=1, *args):
        self.permits = int(permits)
        self.condition = threading.Condition()

    def acquire(self, count=1):
        with self.condition:
            block(self.condition, lambda: self.permits >= count)
            self.permits -= count

    acquireUninterruptibly = acquire

    def tryAcquire(self, *args):
        count = 1
        limit = 0.0
        if len(args) == 1:
            count = int(args[0])
        elif len(args) >= 2:
            count = int(args[0]) if len(args) == 3 else 1
            limit = seconds(args[-2], args[-1])
        with self.condition:
            if not block(self.condition, lambda: self.permits >= count, limit):
                return False
            self.permits -= count
            return True

    def release(self, count=1):
        with self.condition:
            self.permits += int(count)
            self.condition.notify_all()

    def availablePermits(self):
        return self.permits

    def drainPermits(self):
        with self.condition:
            value, self.permits = self.permits, 0
            return value


class CyclicBarrier(JavaObject):
    _path = "java.util.concurrent.CyclicBarrier"

    def __init__(self, parties, action=None):
        self.barrier = threading.Barrier(int(parties), (lambda: run_callable(action)) if action is not None else None)

    def _wait(self, value=None, unit=None):
        return self.barrier.wait(seconds(value, unit))

    def reset(self):
        self.barrier.reset()

    def getParties(self):
        return self.barrier.parties


class _Condition(JavaObject):
    _path = "java.util.concurrent.locks.Condition"

    def __init__(self, lock):
        self.condition = threading.Condition(lock)

    def _wait(self, value=None, unit=None):
        return self.condition.wait(seconds(value, unit))

    def signal(self):
        self.condition.notify()

    def signalAll(self):
        self.condition.notify_all()


for _kind in (CountDownLatch, CyclicBarrier, _Condition):
    setattr(_kind, "await", _kind._wait)
    _kind.await_ = _kind._wait


class ReentrantLock(JavaObject):
    _path = "java.util.concurrent.locks.ReentrantLock"

    def __init__(self, *args):
        self.native = threading.RLock()

    def lock(self):
        self.native.acquire()

    lockInterruptibly = lock

    def unlock(self):
        self.native.release()

    def tryLock(self, value=None, unit=None):
        return self.native.acquire(timeout=seconds(value, unit)) if value is not None else self.native.acquire(blocking=False)

    def isHeldByCurrentThread(self):
        return self.native._is_owned()

    def isLocked(self):
        if self.native._is_owned():
            return True
        if self.native.acquire(blocking=False):
            self.native.release()
            return False
        return True

    def newCondition(self):
        return _Condition(self.native)

    def __enter__(self):
        self.native.acquire()
        return self

    def __exit__(self, *args):
        self.native.release()
        return False


class ReentrantReadWriteLock(JavaObject):
    _path = "java.util.concurrent.locks.ReentrantReadWriteLock"

    def __init__(self, *args):
        self.inner = ReentrantLock()

    def readLock(self):
        return self.inner

    writeLock = readLock


class BlockingQueue(ArrayList):
    _path = "java.util.concurrent.LinkedBlockingQueue"

    def __init__(self, values=None, *args):
        super().__init__(values)
        self.limit = int(values) if isinstance(values, int) and not isinstance(values, bool) else 0
        self.condition = threading.Condition()

    def _full(self):
        return bool(self.limit) and len(self) >= self.limit

    def put(self, value):
        with self.condition:
            block(self.condition, lambda: not self._full())
            self.append(value)
            self.condition.notify_all()

    def offer(self, value, limit=0, unit=None):
        with self.condition:
            if not block(self.condition, lambda: not self._full(), seconds(limit, unit)):
                return False
            self.append(value)
            self.condition.notify_all()
            return True

    def add(self, *args):
        with self.condition:
            ArrayList.add(self, *args)
            self.condition.notify_all()
        return True

    def take(self):
        with self.condition:
            block(self.condition, lambda: len(self) > 0)
            value = list.pop(self, 0)
            self.condition.notify_all()
            return value

    def poll(self, limit=0, unit=None):
        with self.condition:
            if not block(self.condition, lambda: len(self) > 0, seconds(limit, unit)):
                return None
            value = list.pop(self, 0)
            self.condition.notify_all()
            return value

    def drainTo(self, target, *args):
        with self.condition:
            count = min(len(self), int(args[0])) if args else len(self)
            for _ in range(count):
                target.add(list.pop(self, 0))
            self.condition.notify_all()
            return count

    def remainingCapacity(self):
        return self.limit - len(self) if self.limit else 2147483647


class ThreadLocal(JavaObject):
    _path = "java.lang.ThreadLocal"

    def __init__(self, supplier=None):
        self.values = threading.local()
        self.supplier = supplier

    @staticmethod
    def withInitial(supplier):
        return ThreadLocal(supplier)

    def initialValue(self):
        return notify(self.supplier, "get") if self.supplier is not None else None

    def get(self):
        if not hasattr(self.values, "value"):
            self.values.value = self.initialValue()
        return self.values.value

    def set(self, value):
        self.values.value = value

    def remove(self):
        self.values.__dict__.pop("value", None)


class _Atomic(JavaObject):
    _path = "java.util.concurrent.atomic.AtomicReference"
    blank = None

    def __init__(self, value=None):
        self.value = self.blank if value is None else value
        self.guard = threading.RLock()

    def get(self):
        return self.value

    getPlain = get
    getAcquire = get

    def set(self, value):
        self.value = value

    lazySet = set
    setPlain = set
    setRelease = set

    def getAndSet(self, value):
        with self.guard:
            old, self.value = self.value, value
            return old

    def compareAndSet(self, expected, value):
        with self.guard:
            if self.value is expected or self.value == expected:
                self.value = value
                return True
            return False

    weakCompareAndSet = compareAndSet

    def updateAndGet(self, fn):
        with self.guard:
            self.value = notify(fn, "apply", self.value)
            return self.value

    def getAndUpdate(self, fn):
        with self.guard:
            old = self.value
            self.value = notify(fn, "apply", old)
            return old

    def accumulateAndGet(self, value, fn):
        with self.guard:
            self.value = notify(fn, "apply", self.value, value)
            return self.value

    def toString(self):
        return _ayu_jlang.String.valueOf(self.value)


class AtomicReference(_Atomic):
    _path = "java.util.concurrent.atomic.AtomicReference"


class AtomicBoolean(_Atomic):
    _path = "java.util.concurrent.atomic.AtomicBoolean"
    blank = False


class AtomicInteger(_Atomic):
    _path = "java.util.concurrent.atomic.AtomicInteger"
    blank = 0

    def addAndGet(self, amount):
        with self.guard:
            self.value += amount
            return self.value

    def getAndAdd(self, amount):
        with self.guard:
            self.value += amount
            return self.value - amount

    add = addAndGet

    def incrementAndGet(self):
        return self.addAndGet(1)

    increment = incrementAndGet

    def decrementAndGet(self):
        return self.addAndGet(-1)

    decrement = decrementAndGet

    def getAndIncrement(self):
        return self.getAndAdd(1)

    def getAndDecrement(self):
        return self.getAndAdd(-1)

    def intValue(self):
        return self.value

    longValue = intValue
    sum = intValue

    def __int__(self):
        return int(self.value)


class AtomicLong(AtomicInteger):
    _path = "java.util.concurrent.atomic.AtomicLong"


class ConcurrentMap(_ayu_java.HashMap):
    _path = "java.util.concurrent.ConcurrentHashMap"

    def __init__(self, values=None, *args):
        super().__init__(values)
        self.guard = threading.RLock()

    def putIfAbsent(self, key, value):
        with self.guard:
            return super().putIfAbsent(key, value)

    def computeIfAbsent(self, key, factory):
        with self.guard:
            return super().computeIfAbsent(key, factory)

    @staticmethod
    def newKeySet(*args):
        return _ayu_java.HashSet()


register({
    "java.lang.Thread": Thread,
    "java.lang.ThreadLocal": ThreadLocal,
    "java.util.Timer": Timer,
    "java.util.TimerTask": TimerTask,
    "java.util.concurrent.Future": Future,
    "java.util.concurrent.FutureTask": Future,
    "java.util.concurrent.ScheduledFuture": Future,
    "java.util.concurrent.Executor": Executor,
    "java.util.concurrent.Executors": Executors,
    "java.util.concurrent.ExecutorService": Executor,
    "java.util.concurrent.ScheduledExecutorService": Executor,
    "java.util.concurrent.ThreadPoolExecutor": Executor,
    "java.util.concurrent.ScheduledThreadPoolExecutor": Executor,
    "java.util.concurrent.ForkJoinPool": Executor,
    "java.util.concurrent.TimeUnit": TimeUnit,
    "java.util.concurrent.CountDownLatch": CountDownLatch,
    "java.util.concurrent.CyclicBarrier": CyclicBarrier,
    "java.util.concurrent.Semaphore": Semaphore,
    "java.util.concurrent.CompletableFuture": CompletableFuture,
    "java.util.concurrent.locks.Lock": ReentrantLock,
    "java.util.concurrent.locks.ReentrantLock": ReentrantLock,
    "java.util.concurrent.locks.ReentrantReadWriteLock": ReentrantReadWriteLock,
    "java.util.concurrent.atomic.AtomicBoolean": AtomicBoolean,
    "java.util.concurrent.atomic.AtomicInteger": AtomicInteger,
    "java.util.concurrent.atomic.AtomicLong": AtomicLong,
    "java.util.concurrent.atomic.LongAdder": AtomicLong,
    "java.util.concurrent.atomic.AtomicReference": AtomicReference,
    "java.util.concurrent.CopyOnWriteArrayList": ArrayList,
    "java.util.concurrent.CopyOnWriteArraySet": _ayu_java.HashSet,
    "java.util.concurrent.ConcurrentHashMap": ConcurrentMap,
    "java.util.concurrent.ConcurrentMap": ConcurrentMap,
    "java.util.concurrent.ConcurrentSkipListMap": ConcurrentMap,
    "java.util.concurrent.ConcurrentLinkedQueue": BlockingQueue,
    "java.util.concurrent.ConcurrentLinkedDeque": BlockingQueue,
    "java.util.concurrent.LinkedBlockingQueue": BlockingQueue,
    "java.util.concurrent.LinkedBlockingDeque": BlockingQueue,
    "java.util.concurrent.ArrayBlockingQueue": BlockingQueue,
    "java.util.concurrent.PriorityBlockingQueue": BlockingQueue,
    "java.util.concurrent.BlockingQueue": BlockingQueue
})
