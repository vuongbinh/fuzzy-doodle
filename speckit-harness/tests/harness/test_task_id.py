from datetime import datetime

from harness.task_id import generate_task_id, generate_unique_task_id


def test_generate_task_id_uses_ticket_key_from_task_text():
    task_id = generate_task_id(
        "Implement STC-4752 login coverage",
        now=datetime(2026, 10, 5, 13, 30, 45),
    )
    assert task_id == "STC-4752-20261005-133045"


def test_generate_task_id_uses_generic_prefix_without_ticket_key():
    task_id = generate_task_id(
        "Improve login coverage",
        now=datetime(2026, 10, 5, 13, 30, 45),
    )
    assert task_id == "TASK-20261005-133045"


def test_generate_unique_task_id_adds_suffix_on_collision():
    existing = {"STC-4752-20261005-133045", "STC-4752-20261005-133045-2"}
    task_id = generate_unique_task_id(
        "Implement STC-4752",
        exists=existing.__contains__,
        now=datetime(2026, 10, 5, 13, 30, 45),
    )
    assert task_id == "STC-4752-20261005-133045-3"
