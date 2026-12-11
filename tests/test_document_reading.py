"""Pruebas de lectura de documentos limitada a raíces locales aprobadas."""

from pathlib import Path

from clases.comandos_documentales import DocumentCommandHandler
from clases.enrutador_comandos import RapidFuzzCommandMatcher
from clases.lectura_documental import (
    DOCUMENT_READ_TOOL_ID,
    DocumentReadingService,
    DocumentServiceError,
)
from clases.registro_herramientas import ToolRegistry


class RecordingSpeechOutput:
    def __init__(self) -> None:
        self.messages: list[str] = []

    def speak(self, text: str) -> None:
        self.messages.append(text)


def test_lists_only_supported_direct_regular_documents(tmp_path: Path) -> None:
    root = tmp_path / "Documents"
    root.mkdir()
    (root / "guide.txt").write_text("Guía", encoding="utf-8")
    (root / "notes.MD").write_text("# Notas", encoding="utf-8")
    (root / "ignored.pdf").write_text("PDF", encoding="utf-8")
    (root / ".hidden.txt").write_text("Oculto", encoding="utf-8")
    nested = root / "nested"
    nested.mkdir()
    (nested / "inside.txt").write_text("Anidado", encoding="utf-8")
    (root / "linked.txt").symlink_to(tmp_path / "outside.txt")
    (tmp_path / "outside.txt").write_text("Fuera", encoding="utf-8")
    service = DocumentReadingService({"documents": root})

    assert [document.name for document in service.list_documents()] == [
        "guide.txt",
        "notes.MD",
    ]


def test_reads_utf8_text_and_rejects_unknown_oversized_and_binary_documents(
    tmp_path: Path,
) -> None:
    root = tmp_path / "Documents"
    root.mkdir()
    (root / "guide.txt").write_text("  Contenido local  ", encoding="utf-8")
    (root / "large.txt").write_text("x" * 65, encoding="utf-8")
    (root / "long.txt").write_text("x" * 21, encoding="utf-8")
    (root / "binary.md").write_bytes(b"\xff\xfe")
    service = DocumentReadingService(
        {"documents": root},
        max_bytes=64,
        max_characters=20,
    )

    content = service.read_document("documents:guide.txt")
    assert content.name == "guide.txt"
    assert content.text == "Contenido local"
    try:
        service.read_document("documents:missing.txt")
    except DocumentServiceError as error:
        assert "ya no está disponible" in str(error)
    else:
        raise AssertionError("El servicio aceptó un ID inexistente.")
    try:
        service.read_document("documents:large.txt")
    except DocumentServiceError as error:
        assert "límite" in str(error)
    else:
        raise AssertionError("El servicio aceptó un documento demasiado grande.")
    try:
        service.read_document("documents:long.txt")
    except DocumentServiceError as error:
        assert "caracteres" in str(error)
    else:
        raise AssertionError("El servicio aceptó demasiados caracteres.")
    try:
        service.read_document("documents:binary.md")
    except DocumentServiceError as error:
        assert "UTF-8" in str(error)
    else:
        raise AssertionError("El servicio aceptó bytes que no son UTF-8.")


def test_refuses_relative_roots_and_symlinked_document_roots(tmp_path: Path) -> None:
    try:
        DocumentReadingService({"documents": Path("relative")})
    except ValueError as error:
        assert "absolutas" in str(error)
    else:
        raise AssertionError("El servicio aceptó una raíz relativa.")

    actual_root = tmp_path / "actual"
    actual_root.mkdir()
    linked_root = tmp_path / "linked"
    linked_root.symlink_to(actual_root, target_is_directory=True)
    service = DocumentReadingService({"documents": linked_root})
    try:
        service.list_documents()
    except DocumentServiceError as error:
        assert "no está disponible" in str(error)
    else:
        raise AssertionError("El servicio aceptó una raíz simbólica.")


def test_voice_command_reads_only_a_resolved_document_id(tmp_path: Path) -> None:
    root = tmp_path / "Documents"
    root.mkdir()
    (root / "manual.txt").write_text("Texto del manual", encoding="utf-8")
    service = DocumentReadingService({"documents": root})
    registry = ToolRegistry()
    registry.register(
        DOCUMENT_READ_TOOL_ID,
        lambda arguments: service.read_document(arguments["document_id"]).text,
        required_arguments=frozenset({"document_id"}),
    )
    speech = RecordingSpeechOutput()
    handler = DocumentCommandHandler(
        RapidFuzzCommandMatcher(),
        service,
        registry,
        speech,
    )

    assert handler.handle("Lee el documento manual")
    assert speech.messages == ["manual.txt: Texto del manual"]
    assert handler.handle("Lee el documento inexistente")
    assert "No encontré ese documento" in speech.messages[-1]
    assert not handler.handle("Abre Descargas")


def test_ambiguous_document_names_are_not_read_automatically(tmp_path: Path) -> None:
    root = tmp_path / "Documents"
    root.mkdir()
    (root / "manual.txt").write_text("Uno", encoding="utf-8")
    (root / "manual.md").write_text("Dos", encoding="utf-8")
    service = DocumentReadingService({"documents": root})
    registry = ToolRegistry()
    registry.register(
        DOCUMENT_READ_TOOL_ID,
        lambda arguments: service.read_document(arguments["document_id"]).text,
        required_arguments=frozenset({"document_id"}),
    )
    speech = RecordingSpeechOutput()
    handler = DocumentCommandHandler(
        RapidFuzzCommandMatcher(),
        service,
        registry,
        speech,
    )

    assert handler.handle("Lee el documento manual")
    assert "Encontré varios documentos" in speech.messages[-1]
    assert len(speech.messages) == 1

    assert handler.handle("Lee el documento manual.txt")
    assert speech.messages[-1] == "manual.txt: Uno"
