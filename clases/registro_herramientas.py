"""Registro explícito y validado de acciones locales del asistente."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass


ToolArguments = Mapping[str, str]
ToolHandler = Callable[[ToolArguments], str | None]


@dataclass(frozen=True, slots=True)
class _ToolDefinition:
    required_arguments: frozenset[str]
    handler: ToolHandler


class ToolRegistry:
    """Asocia IDs estables con handlers y valida sus argumentos antes de ejecutarlos."""

    def __init__(self) -> None:
        self._tools: dict[str, _ToolDefinition] = {}

    @property
    def tool_ids(self) -> frozenset[str]:
        return frozenset(self._tools)

    def register(
        self,
        tool_id: str,
        handler: ToolHandler,
        *,
        required_arguments: frozenset[str] = frozenset(),
    ) -> None:
        if not isinstance(tool_id, str) or not tool_id.strip():
            raise ValueError("El ID de herramienta no puede estar vacío.")
        if tool_id in self._tools:
            raise ValueError(f"La herramienta '{tool_id}' ya está registrada.")
        if not callable(handler):
            raise TypeError("El handler de herramienta debe ser invocable.")
        if any(
            not isinstance(argument, str) or not argument.strip()
            for argument in required_arguments
        ):
            raise ValueError("Los nombres de argumentos no pueden estar vacíos.")
        self._tools[tool_id] = _ToolDefinition(
            required_arguments=required_arguments,
            handler=handler,
        )

    def execute(
        self,
        tool_id: str,
        arguments: Mapping[str, object] | None = None,
    ) -> str | None:
        try:
            definition = self._tools[tool_id]
        except KeyError as error:
            raise KeyError(f"No existe la herramienta '{tool_id}'.") from error

        if arguments is not None and not isinstance(arguments, Mapping):
            raise ValueError("Los argumentos de una herramienta deben ser un objeto.")
        supplied = dict(arguments) if arguments is not None else {}
        if any(not isinstance(key, str) or not key.strip() for key in supplied):
            raise ValueError("Los nombres de argumentos deben ser textos no vacíos.")
        if set(supplied) != definition.required_arguments:
            missing = definition.required_arguments - supplied.keys()
            unexpected = supplied.keys() - definition.required_arguments
            details = []
            if missing:
                details.append(f"faltan {sorted(missing)}")
            if unexpected:
                details.append(f"sobran {sorted(unexpected)}")
            raise ValueError(
                f"Argumentos inválidos para '{tool_id}': {', '.join(details)}."
            )
        if any(
            not isinstance(value, str) or not value.strip()
            for value in supplied.values()
        ):
            raise ValueError(
                f"Todos los argumentos de '{tool_id}' deben ser textos no vacíos."
            )
        return definition.handler(supplied)


class RegistrySystemActionExecutor:
    """Adaptador del contrato antiguo de acciones de sistema al registro nuevo."""

    def __init__(self, registry: ToolRegistry) -> None:
        self._registry = registry

    def open_folder(self, entity_id: str) -> None:
        self._registry.execute("system.open_folder", {"entity_id": entity_id})

    def launch_application(self, entity_id: str) -> None:
        self._registry.execute("system.launch_application", {"entity_id": entity_id})
