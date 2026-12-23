import ui.app as app_module


def test_rapid_add_remove_clear_lifecycle(qtbot):
    widget = app_module.JournalWidget()
    qtbot.addWidget(widget)

    assert widget.line_count == 2
    for _ in range(5):
        widget.add_line()
    assert widget.line_count == 7
    assert widget.lines.rowCount() == 7

    for row in range(6, 1, -1):
        widget.remove_line(row)
    assert widget.line_count == 2
    assert widget.lines.rowCount() == 2

    widget.clear()
    assert widget.line_count == 2
    assert widget.lines.rowCount() == 2
    assert widget.footer_debit.text() == "Rs. 0.00"
    assert widget.footer_credit.text() == "Rs. 0.00"
