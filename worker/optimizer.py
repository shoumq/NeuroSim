"""Keep SB3's process-global random generators isolated from concurrent inference."""

from multiprocessing import get_context
from queue import Empty

from learning import train


def _execute(cfg, algorithm, seed, steps, interval, updates, cancel):
    try:
        train(cfg, algorithm, seed, steps, interval, updates.put, cancel)
    except Exception as exc:
        updates.put(dict(status="failed", error=str(exc)))


def run_training(cfg, algorithm, seed, steps, interval, publish, stop):
    ctx = get_context("spawn")
    updates = ctx.Queue(maxsize=4)
    cancel = ctx.Event()
    process = ctx.Process(
        target=_execute, args=(cfg, algorithm, seed, steps, interval, updates, cancel)
    )
    process.start()
    try:
        while True:
            if stop.is_set():
                cancel.set()
            try:
                data = updates.get(timeout=0.1)
            except Empty:
                if process.is_alive():
                    continue
                raise RuntimeError(f"Optimizer exited with code {process.exitcode}")
            publish(data)
            if data["status"] != "running":
                break
    finally:
        cancel.set()
        process.join(timeout=10)
        if process.is_alive():
            process.terminate()
            process.join()
        updates.close()
