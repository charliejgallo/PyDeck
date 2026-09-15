"""A background worker that never ends: the kind of thing you forget in a terminal tab.

    python worker.py
"""
import itertools
import random
import time

JOBS = ["resize image", "send email", "build thumbnail", "sync inventory", "render invoice"]


def main():
    print("worker started, waiting for jobs", flush=True)
    for number in itertools.count(1):
        job = random.choice(JOBS)
        seconds = random.uniform(0.3, 1.6)
        time.sleep(seconds)
        print(f"job {number:>4} · {job:<16} done in {seconds:.1f}s", flush=True)


if __name__ == "__main__":
    main()
