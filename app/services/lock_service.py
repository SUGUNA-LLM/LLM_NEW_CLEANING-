from filelock import FileLock, Timeout
import os


class LockService:
    """Simple file-based lock service using `filelock`.

    This provides a non-blocking acquire to quickly determine if a
    processing run is already in progress. The lock file lives in the
    project workspace so it is visible across processes on the same host.
    """

    def __init__(self, lock_path: str = "processing.lock"):
        os.makedirs(os.path.dirname(lock_path) or ".", exist_ok=True)
        self.lock_path = lock_path
        self._lock = FileLock(self.lock_path)

    def acquire_non_blocking(self) -> bool:
        """Attempt to acquire lock immediately. Return True if acquired."""
        try:
            # timeout=0 makes this non-blocking
            self._lock.acquire(timeout=0)
            return True
        except Timeout:
            return False

    def release(self):
        try:
            if self._lock.is_locked:
                self._lock.release()
        except Exception:
            # best-effort release
            pass

    def __enter__(self):
        self._lock.acquire()
        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            self._lock.release()
        except Exception:
            pass
