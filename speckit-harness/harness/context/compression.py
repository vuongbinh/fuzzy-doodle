from __future__ import annotations


def compress_diagnostics(text: str, *, max_lines: int) -> str:
    lines = text.splitlines()
    if max_lines <= 0:
        return ""
    if len(lines) <= max_lines:
        return text
    if max_lines == 1:
        return lines[-1]
    head_count = max(1, max_lines // 3)
    tail_count = max_lines - head_count - 1
    return "\n".join(lines[:head_count] + ["... truncated ..."] + lines[-tail_count:])
