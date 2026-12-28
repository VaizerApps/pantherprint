"""Decide whether an update may start while application work is in progress."""

READ_ONLY_MODES = frozenset(("discover", "probe", "levels"))


def update_activity(active, mode, process_running, document_busy, scanner_busy):
    """Return ready, wait, or blocked. Never interrupt a running operation."""
    if document_busy or scanner_busy:
        return "blocked"
    if active or process_running:
        return "wait" if mode in READ_ONLY_MODES else "blocked"
    return "ready"


def wait_outcome(activity, elapsed_seconds, timeout_seconds=120):
    """Readiness wins at the deadline. Waiting never authorizes installation."""
    if activity == "ready":
        return "ready"
    if activity != "wait":
        return "blocked"
    return "timeout" if elapsed_seconds >= timeout_seconds else "wait"
