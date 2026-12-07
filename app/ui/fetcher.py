"""Runs the jobs that ask the providers off the Qt thread, so the overlay and the HUD keep
responding. A job that finishes is announced by a signal, and its result is taken on the Qt
thread."""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor

from PySide6.QtCore import QObject, Signal

from app.core.collector import Counted, Failed, Job


class Fetcher(QObject):
    """A `QObject` only because a Qt signal must belong to one."""

    finished = Signal(int)  # the entry's index: its job is done

    def __init__(self, jobs: tuple[Job, ...]) -> None:
        # No parent, so Qt never deletes it while a job finishing during the quit can still emit
        super().__init__()
        self.jobs = jobs
        self.pool = ThreadPoolExecutor(thread_name_prefix="glance-fetch")
        self.futures: dict[int, Future[Counted | Failed]] = {}

    def fetch(self, index: int) -> None:
        """Returns at once. The callback usually runs on the worker thread."""
        future = self.pool.submit(self.jobs[index])
        self.futures[index] = future
        future.add_done_callback(lambda _future: self.finished.emit(index))

    def take(self, index: int) -> tuple[Counted | Failed, BaseException | None]:
        """The finished job's result. A job that raised (a glance bug) gives `Failed` and its
        error, for the caller to raise once the result is stored."""
        future = self.futures.pop(index)
        error = future.exception()
        if error:
            return Failed(f"glance error: {error!r}"), error
        return future.result(), None

    def stop(self) -> None:
        """Queued jobs never start. Running ones finish: Python waits for them at exit."""
        self.pool.shutdown(wait=False, cancel_futures=True)
