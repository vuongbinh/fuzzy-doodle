"""Re-check waiting workflows, so a missed webhook cannot stall a ticket."""

import logging
import time

log = logging.getLogger(__name__)

INTERVAL_S = 300


def sweep(store, runner) -> int:
    try:
        runner.pause_cut_off()
    except Exception:
        log.exception("could not check for cut-off runs")
    waiting = store.waiting()
    for workflow in waiting:
        try:
            runner.resume_pr(workflow.repo, workflow.pr_number)
        except Exception:
            log.exception("sweep failed for %s", workflow.workflow_id)
    return len(waiting)


def main() -> None:
    import os

    from agentflow.__main__ import build

    logging.basicConfig(level=logging.INFO)
    _, runner, deps = build(os.environ)
    while True:
        log.info("checked %d waiting workflows", sweep(deps.store, runner))
        time.sleep(INTERVAL_S)


if __name__ == "__main__":
    main()
