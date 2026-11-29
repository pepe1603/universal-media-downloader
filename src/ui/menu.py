"""Menús numerados con el mismo aspecto en toda la CLI.

Cada menú muestra opciones con número, nombre y una descripción corta. La opción
``0`` siempre es "Regresar" (o "Salir" en el menú principal) y se añade sola.
"""

from dataclasses import dataclass
from typing import Optional, Sequence

from rich import box
from rich.console import Console
from rich.prompt import Confirm, Prompt
from rich.table import Table

BACK_KEY = "0"
BREADCRUMB_SEPARATOR = " › "
MENU_PROMPT = "\nEscribe el número y pulsa [bold]Enter[/bold]"


@dataclass(frozen=True)
class MenuOption:
    """Una opción de menú.

    Attributes:
        key: Número que escribe el usuario (no usar ``BACK_KEY``).
        label: Nombre corto de la opción (puede incluir un emoji).
        description: Explicación en lenguaje sencillo (opcional).
    """
    key: str
    label: str
    description: str = ""


class MenuPrompt(Prompt):
    """Prompt con mensajes en español (Rich los trae en inglés)."""

    illegal_choice_message = (
        "[prompt.invalid.choice]Esa opción no existe: escribe uno de los números de la lista"
    )


class ConfirmPrompt(Confirm):
    """Pregunta sí/no en español: se responde ``s`` o ``n``."""

    validate_error_message = "[prompt.invalid]Responde s (sí) o n (no)"
    choices = ["s", "n"]


def show_header(console: Console, *breadcrumb: str) -> None:
    """Muestra el título de la pantalla como ruta, p. ej. ``Inicio › Descargar``."""
    console.print()
    console.rule(f"[bold cyan]{BREADCRUMB_SEPARATOR.join(breadcrumb)}[/bold cyan]", align="left")


def render_menu(console: Console, options: Sequence[MenuOption], back_label: str) -> None:
    """Dibuja la tabla de opciones, con ``0`` (regresar/salir) al final."""
    table = Table(box=box.SIMPLE, show_header=False, padding=(0, 1))
    table.add_column("N.º", style="bold cyan", justify="right")
    table.add_column("Opción")
    for option in options:
        text = f"[bold]{option.label}[/bold]"
        if option.description:
            text += f"\n[dim]{option.description}[/dim]"
        table.add_row(option.key, text)
    table.add_row(BACK_KEY, f"[dim]{back_label}[/dim]")
    console.print(table)


def ask_menu(
    console: Console,
    options: Sequence[MenuOption],
    default: Optional[str] = None,
    back_label: str = "↩  Regresar",
) -> str:
    """Muestra un menú y devuelve la tecla elegida.

    Args:
        console: Consola Rich.
        options: Opciones a mostrar (sin la de regresar).
        default: Opción elegida al pulsar Enter; por defecto, la primera.
        back_label: Texto de la opción ``0``.

    Returns:
        La ``key`` elegida, o ``BACK_KEY`` si el usuario quiere regresar.

    Raises:
        ValueError: Si una opción usa ``BACK_KEY`` o hay teclas repetidas.
    """
    keys = [option.key for option in options]
    if BACK_KEY in keys or len(set(keys)) != len(keys):
        raise ValueError("Las opciones deben tener teclas únicas distintas de '0'")

    render_menu(console, options, back_label)
    if default is None:
        default = keys[0] if keys else BACK_KEY
    return MenuPrompt.ask(
        MENU_PROMPT,
        console=console,
        choices=[*keys, BACK_KEY],
        default=default,
        show_choices=False,
    )


def pause(console: Console) -> None:
    """Espera a que el usuario pulse Enter antes de continuar."""
    Prompt.ask("\n[dim]Pulsa Enter para continuar[/dim]", console=console, default="", show_default=False)
