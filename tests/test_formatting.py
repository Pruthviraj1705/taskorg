from taskorg.formatting import format_header, format_row, format_task_table, truncate


def test_empty_task_list_shows_message():
    assert format_task_table([]) == "No tasks found."

def test_long_title_truncated_to_40():
    cell = truncate("x" * 60, 40)
    assert len(cell) == 40
    assert cell.endswith("...")

def test_short_text_unchanged():
    assert truncate("Renew passport", 40) == "Renew passport"

def test_exactly_40_chars_unchanged():
    text = "x" * 40
    assert truncate(text, 40) == text


def test_41_chars_truncated():
    result = truncate("x" * 41, 40)
    assert result == "x" * 37 + "..."

def test_header_has_fixed_widths():
    assert format_header() == "ID   Status   Title"

def test_row_for_active_task():
    assert format_row(1, "active", "Renew passport") == "1    active   Renew passport"

def test_empty_task_list_shows_message():
    assert format_task_table([]) == "No tasks found."