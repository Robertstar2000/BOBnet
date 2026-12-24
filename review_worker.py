"""Run due, explicitly enabled local projects only."""
import argparse
import logging
import sqlite3
import time
from contextlib import closing
from utils import cognition, memory_store


def main(watch):
    delay = 60
    while True:
        try:
            with closing(memory_store.connect()) as db:
                failures = cognition.tick(db)
            if not watch:
                return int(bool(failures))
            delay = 60
        except (sqlite3.Error, OSError) as exc:
            logging.error("Journal unavailable (%s)", type(exc).__name__)
            if not watch:
                return 1
            time.sleep(delay)
            delay = min(3600, delay * 2)
            continue
        time.sleep(60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--watch", action="store_true", help="Poll every minute until interrupted")
    raise SystemExit(main(parser.parse_args().watch))
