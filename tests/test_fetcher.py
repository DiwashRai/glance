"""Taking a finished job's result, with no threads, signals or event loop."""

from concurrent.futures import Future

from app.core.collector import Counted, Failed
from app.ui.fetcher import Fetcher


def test_a_finished_job_gives_its_result_or_failed_and_its_error() -> None:
    fetcher = Fetcher(())
    done: Future[Counted | Failed] = Future()
    done.set_result(Counted(3))
    fetcher.futures[0] = done
    assert fetcher.take(0) == (Counted(3), None)
    assert fetcher.futures == {}

    bug = KeyError("total")
    raised: Future[Counted | Failed] = Future()
    raised.set_exception(bug)
    fetcher.futures[1] = raised
    assert fetcher.take(1) == (Failed("glance error: KeyError('total')"), bug)
