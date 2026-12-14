from agentflow.sweeper import sweep


def test_missed_merge_is_picked_up(world):
    world.started()
    world.github.merge(1, by="qa-lead")
    assert sweep(world.store, world.runner) == 1
    assert world.status() == "approved"


def test_one_failure_does_not_stop_the_sweep(store):
    for n in (1, 2):
        store.create_workflow(f"qa:QA-{n}", "qa", f"QA-{n}")
        store.update_workflow(f"qa:QA-{n}", repo="o/r", pr_number=n, status="waiting_g1")

    class FailingFirst:
        seen: list[int] = []

        def resume_pr(self, repo, number):
            self.seen.append(number)
            if number == 1:
                raise RuntimeError("boom")

    assert sweep(store, FailingFirst()) == 2
    assert FailingFirst.seen == [1, 2]
