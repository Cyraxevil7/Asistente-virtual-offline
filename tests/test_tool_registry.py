"""Pruebas del registro validado y su adaptador de acciones existentes."""

import pytest

from clases.registro_herramientas import (
    RegistrySystemActionExecutor,
    ToolRegistry,
)


def test_registry_validates_arguments_and_returns_handler_result() -> None:
    registry = ToolRegistry()
    received: list[dict[str, str]] = []
    registry.register(
        "example.echo",
        lambda arguments: received.append(dict(arguments)) or arguments["value"],
        required_arguments=frozenset({"value"}),
    )

    assert registry.execute("example.echo", {"value": "hola"}) == "hola"
    assert received == [{"value": "hola"}]


def test_registry_rejects_duplicate_tools_unknown_ids_and_invalid_arguments() -> None:
    registry = ToolRegistry()
    registry.register("example.action", lambda _: None)

    with pytest.raises(ValueError, match="ya está registrada"):
        registry.register("example.action", lambda _: None)
    with pytest.raises(KeyError, match="No existe"):
        registry.execute("example.missing")
    with pytest.raises(ValueError, match="Argumentos inválidos"):
        registry.execute("example.action", {"unexpected": "value"})

    registry.register(
        "example.named",
        lambda _: None,
        required_arguments=frozenset({"name"}),
    )
    with pytest.raises(ValueError, match="textos no vacíos"):
        registry.execute("example.named", {"name": ""})
    with pytest.raises(ValueError, match="textos no vacíos"):
        registry.execute("example.named", {"name": 1})


def test_legacy_system_executor_delegates_actions_to_registry() -> None:
    registry = ToolRegistry()
    executed: list[tuple[str, str]] = []
    registry.register(
        "system.open_folder",
        lambda arguments: executed.append(("folder", arguments["entity_id"])),
        required_arguments=frozenset({"entity_id"}),
    )
    registry.register(
        "system.launch_application",
        lambda arguments: executed.append(("application", arguments["entity_id"])),
        required_arguments=frozenset({"entity_id"}),
    )
    executor = RegistrySystemActionExecutor(registry)

    executor.open_folder("documents")
    executor.launch_application("browser.desktop")

    assert executed == [
        ("folder", "documents"),
        ("application", "browser.desktop"),
    ]
