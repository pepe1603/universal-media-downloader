import io

import pytest
from rich.console import Console
from src.ui.menu import BACK_KEY, ConfirmPrompt, MenuOption, ask_menu, show_header

OPTIONS = [MenuOption("1", "Descargar", "Video o música"), MenuOption("2", "Ajustes")]


def _console():
    return Console(file=io.StringIO(), width=100, force_terminal=False, color_system=None)


def _ask(monkeypatch, answers, **kwargs):
    answers = iter(answers)
    console = _console()
    # Rich lee la respuesta con console.input; se sustituye por respuestas programadas.
    monkeypatch.setattr(console, "input", lambda *_a, **_k: next(answers))
    return ask_menu(console, OPTIONS, **kwargs), console.file.getvalue()


def test_returns_chosen_key(monkeypatch):
    key, _ = _ask(monkeypatch, ["2"])
    assert key == "2"


def test_enter_picks_first_option_by_default(monkeypatch):
    key, _ = _ask(monkeypatch, [""])
    assert key == "1"


def test_custom_default_and_back(monkeypatch):
    assert _ask(monkeypatch, [""], default=BACK_KEY)[0] == BACK_KEY
    assert _ask(monkeypatch, ["0"])[0] == BACK_KEY


def test_invalid_choice_asks_again_in_spanish(monkeypatch):
    key, out = _ask(monkeypatch, ["9", "1"])
    assert key == "1"
    assert "Esa opción no existe" in out


def test_renders_labels_descriptions_and_back(monkeypatch):
    _, out = _ask(monkeypatch, ["1"], back_label="Salir")
    for text in ("Descargar", "Video o música", "Ajustes", "Salir"):
        assert text in out


@pytest.mark.parametrize("options", [
    [MenuOption("0", "choca con regresar")],
    [MenuOption("1", "a"), MenuOption("1", "b")],
])
def test_rejects_bad_keys(options):
    with pytest.raises(ValueError):
        ask_menu(_console(), options)


def test_show_header_breadcrumb():
    console = _console()
    show_header(console, "Inicio", "Descargar")
    assert "Inicio › Descargar" in console.file.getvalue()


@pytest.mark.parametrize("answers,expected", [(["s"], True), (["N"], False), (["y", "s"], True), ([""], True)])
def test_confirm_prompt_in_spanish(monkeypatch, answers, expected):
    answers = iter(answers)
    prompts = []
    console = _console()

    def fake_input(prompt, **_k):
        prompts.append(str(prompt))
        return next(answers)

    monkeypatch.setattr(console, "input", fake_input)
    assert ConfirmPrompt.ask("¿Seguro?", console=console, default=True) is expected
    assert "[s/n]" in prompts[0]
