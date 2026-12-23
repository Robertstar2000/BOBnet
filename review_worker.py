"""Run due, explicitly enabled local projects only."""
import argparse
import time
from contextlib import closing
from utils import cognition, memory_store

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--watch", action="store_true", help="Poll every minute until interrupted")
    args = parser.parse_args()
    while True:
        with closing(memory_store.connect()) as db:
            cognition.tick(db)
        if not args.watch:
            break
        time.sleep(60)
