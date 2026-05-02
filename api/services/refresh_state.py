"""In-memory tracking of which repos are currently being refreshed.

Process-local on purpose: the API + worker run in one uvicorn process, so a
shared set is enough. If we ever move backfill to a separate worker, swap this
for a row in `repos` or a Redis key.
"""
_running: set[int] = set()


def mark_started(repo_id: int) -> None:
    _running.add(repo_id)


def mark_finished(repo_id: int) -> None:
    _running.discard(repo_id)


def is_running(repo_id: int) -> bool:
    return repo_id in _running
