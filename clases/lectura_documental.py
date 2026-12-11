"""Lectura acotada de documentos de texto fuera del catálogo de carpetas."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import os
from pathlib import Path


DOCUMENT_READ_COMMAND_ID = "read_document"
DOCUMENT_READ_TOOL_ID = "documents.read"
DOCUMENT_MAX_BYTES = 16 * 1024
DOCUMENT_MAX_CHARACTERS = 4_000
DOCUMENT_EXTENSIONS = frozenset({".md", ".txt"})


class DocumentServiceError(RuntimeError):
    """Error legible al localizar o leer un documento autorizado."""


@dataclass(frozen=True, slots=True)
class DocumentReference:
    document_id: str
    name: str


@dataclass(frozen=True, slots=True)
class DocumentContent:
    document_id: str
    name: str
    text: str


class DocumentReadingService:
    """Lista y lee archivos de texto directamente dentro de raíces aprobadas."""

    def __init__(
        self,
        roots: Mapping[str, str | Path],
        *,
        max_bytes: int = DOCUMENT_MAX_BYTES,
        max_characters: int = DOCUMENT_MAX_CHARACTERS,
    ) -> None:
        if not roots or any(not root_id.strip() for root_id in roots):
            raise ValueError("Se requiere al menos una raíz documental con ID.")
        if max_bytes <= 0 or max_characters <= 0:
            raise ValueError("Los límites de lectura deben ser positivos.")
        self._roots = {
            root_id: Path(root).expanduser() for root_id, root in roots.items()
        }
        if any(not root.is_absolute() for root in self._roots.values()):
            raise ValueError("Las raíces documentales deben ser rutas absolutas.")
        self._max_bytes = max_bytes
        self._max_characters = max_characters

    def list_documents(self) -> tuple[DocumentReference, ...]:
        """Devuelve archivos permitidos del primer nivel, sin seguir enlaces."""
        documents: list[DocumentReference] = []
        for root_id, root in self._roots.items():
            resolved_root = self._validated_root(root)
            try:
                children = sorted(root.iterdir(), key=lambda path: path.name.casefold())
            except OSError as error:
                raise DocumentServiceError(
                    f"No se pudo consultar la carpeta documental '{root_id}'."
                ) from error
            for child in children:
                if (
                    child.name.startswith(".")
                    or child.is_symlink()
                    or not child.is_file()
                    or child.suffix.casefold() not in DOCUMENT_EXTENSIONS
                ):
                    continue
                try:
                    if child.resolve(strict=True).parent != resolved_root:
                        continue
                except (OSError, RuntimeError):
                    continue
                documents.append(
                    DocumentReference(
                        document_id=f"{root_id}:{child.name}",
                        name=child.name,
                    )
                )
        return tuple(documents)

    def read_document(self, document_id: str) -> DocumentContent:
        """Revalida la pertenencia y lee UTF-8 sin aceptar rutas dictadas."""
        reference = next(
            (
                document
                for document in self.list_documents()
                if document.document_id == document_id
            ),
            None,
        )
        if reference is None:
            raise DocumentServiceError("El documento ya no está disponible.")

        root_id, filename = document_id.split(":", maxsplit=1)
        root = self._roots[root_id]
        path = root / filename
        resolved_root = self._validated_root(root)
        try:
            if (
                path.is_symlink()
                or path.resolve(strict=True).parent != resolved_root
            ):
                raise DocumentServiceError(
                    "El documento dejó de estar dentro de su carpeta autorizada."
                )
            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            descriptor = os.open(path, flags)
            with os.fdopen(descriptor, "rb") as document_file:
                raw_content = document_file.read(self._max_bytes + 1)
        except DocumentServiceError:
            raise
        except OSError as error:
            raise DocumentServiceError("No se pudo abrir el documento.") from error

        if len(raw_content) > self._max_bytes:
            raise DocumentServiceError(
                f"El documento supera el límite de {self._max_bytes} bytes."
            )
        try:
            text = raw_content.decode("utf-8")
        except UnicodeDecodeError as error:
            raise DocumentServiceError(
                "El documento no está codificado en UTF-8."
            ) from error
        if "\x00" in text:
            raise DocumentServiceError("El archivo no parece ser un documento de texto.")
        if len(text) > self._max_characters:
            raise DocumentServiceError(
                f"El documento supera el límite de {self._max_characters} caracteres."
            )
        return DocumentContent(
            document_id=reference.document_id,
            name=reference.name,
            text=text.strip(),
        )

    @staticmethod
    def _validated_root(root: Path) -> Path:
        try:
            if root.is_symlink() or not root.is_dir():
                raise DocumentServiceError(
                    "La carpeta documental autorizada no está disponible."
                )
            return root.resolve(strict=True)
        except DocumentServiceError:
            raise
        except (OSError, RuntimeError) as error:
            raise DocumentServiceError(
                "No se pudo validar la carpeta documental autorizada."
            ) from error
