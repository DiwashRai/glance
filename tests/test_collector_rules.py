import pytest

from app.core.collector import Thresholds, counted, severity
from app.core.counts import Count

THRESHOLDS = Thresholds(low=1, medium=5, high=10)


@pytest.mark.parametrize(("count", "level"), [(0, 0), (1, 1), (4, 1), (5, 2), (9, 2), (10, 3)])
def test_the_level_is_the_last_threshold_reached(count: int, level: int) -> None:
    assert severity(count, THRESHOLDS) == level
    assert counted("mail", "M", count, THRESHOLDS) == Count("mail", "M", count, level)
