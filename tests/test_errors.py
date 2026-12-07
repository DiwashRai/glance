from app.core.errors import error_text


def test_an_error_shows_its_message_or_else_its_type() -> None:
    assert error_text(ValueError("tasks.md changed")) == "tasks.md changed"
    assert error_text(KeyError()) == "KeyError"
