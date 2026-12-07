"""The collector: asks each entry's provider for its count, then writes the counts the HUD shows
to `[updater].output_path`. An entry whose provider fails is written as -1, so the others still
show."""

import argparse
import logging
import os
import sys
import time
import tomllib
from dataclasses import dataclass
from logging.handlers import RotatingFileHandler
from pathlib import Path

import msgspec

from app.config import Table, default_config
from app.core.collector import Kind, NonEmpty, Thresholds, asked, counted, failed
from app.core.counts import Count, encode
from app.core.settings import Updater
from app.providers import COUNTS

LOG_DIR = Path("logs")

logger = logging.getLogger("update_status")


class Entry(msgspec.Struct, frozen=True):
    provider: NonEmpty  # a name under [providers]
    label: NonEmpty
    icon: str
    thresholds: Thresholds
    requests: tuple[Table, ...] = ()  # what to ask the provider, each checked by it


class Collector(msgspec.Struct, frozen=True):
    """The collector's tables in the config file. `[glance]` is glance's, so it's skipped."""

    updater: Updater = msgspec.field(default_factory=Updater)
    providers: dict[str, Table] = {}
    entries: tuple[Entry, ...] = ()


@dataclass(frozen=True)
class CliArgs:
    config: Path
    dry_run: bool


def parse_args() -> CliArgs:
    parser = argparse.ArgumentParser(
        description="Collect provider counts and build a Glance status payload."
    )
    home = Path(__file__).resolve().parent
    parser.add_argument("--config", default=default_config(home), type=Path)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the status payload instead of writing it to disk.",
    )
    ns = parser.parse_args()
    return CliArgs(config=ns.config, dry_run=ns.dry_run)


def load_config(path: Path) -> Collector:
    """A missing file means nothing to collect. msgspec does the checking, naming the key."""
    text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    return msgspec.convert(tomllib.loads(text), Collector)


def configure_logging() -> None:
    """Everything to the console and update_status.log, and errors to their own log too."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    errors = _rotating("update_status.error.log")
    errors.setLevel(logging.ERROR)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        handlers=[logging.StreamHandler(), _rotating("update_status.log"), errors],
        force=True,
    )


def _rotating(name: str) -> RotatingFileHandler:
    return RotatingFileHandler(LOG_DIR / name, maxBytes=1_000_000, backupCount=1, encoding="utf-8")


def build_status_rows(config: Collector) -> list[Count]:
    rows: list[Count] = []
    for entry in config.entries:
        provider_start = time.perf_counter()
        logger.info("Starting provider '%s' for '%s'", entry.provider, entry.label)
        try:
            requests = asked(entry.label, entry.requests)
            provider = config.providers[entry.provider]
            count = COUNTS[msgspec.convert(provider, Kind).kind]
            total = count(provider, requests)
            logger.info(
                "Finished provider '%s' for '%s' in %.3fs",
                entry.provider,
                entry.label,
                time.perf_counter() - provider_start,
            )
            rows.append(counted(entry.label, entry.icon, total, entry.thresholds))
        except Exception as exc:
            logger.exception(
                "Failed to update '%s' from provider '%s': %s",
                entry.label,
                entry.provider,
                exc,
            )
            logger.info(
                "Provider '%s' for '%s' failed after %.3fs",
                entry.provider,
                entry.label,
                time.perf_counter() - provider_start,
            )
            rows.append(failed(entry.label, entry.icon))

    return rows


def publish_status_output(content: str, output_path: Path):
    if output_path.exists() and output_path.read_text(encoding="utf-8") == content:
        return

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp = output_path.with_name(f"{output_path.name}.tmp")
    temp.write_text(content, encoding="utf-8")
    os.replace(temp, output_path)  # atomic, so the HUD never reads half a file


def _log_crash(_kind: type[BaseException], error: BaseException, _trace: object) -> None:
    """A run that stops (a bad config, say) is logged: the scheduled run has no console, and
    the HUD keeps showing the last counts."""
    logger.critical("update_status stopped", exc_info=error)


def main():
    configure_logging()
    sys.excepthook = _log_crash
    run_start = time.perf_counter()
    logger.info("Starting update_status run")
    args = parse_args()
    config = load_config(args.config)
    content = encode(build_status_rows(config))

    if args.dry_run:
        print(content, end="")
    else:
        # relative to the config file, as glance resolves it, so both find the same file
        publish_status_output(content, args.config.parent / config.updater.output_path)
    logger.info("Finished update_status run in %.3fs", time.perf_counter() - run_start)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
