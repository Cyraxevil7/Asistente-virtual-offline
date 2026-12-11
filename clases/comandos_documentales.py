"""Enrutamiento por voz de solicitudes explícitas de lectura documental."""

from typing import Protocol

from rapidfuzz import fuzz

from clases.lectura_documental import (
    DOCUMENT_READ_COMMAND_ID,
    DOCUMENT_READ_TOOL_ID,
    DocumentReadingService,
    DocumentServiceError,
)
from clases.enrutador_comandos import (
    RapidFuzzCommandMatcher,
    normalize_command_text,
)
from clases.registro_herramientas import ToolRegistry


DOCUMENT_MATCH_THRESHOLD = 80
DOCUMENT_AMBIGUITY_MARGIN = 5


class DocumentSpeechOutput(Protocol):
    def speak(self, text: str) -> None:
        """Reproduce una respuesta del asistente."""


class DocumentCommandHandler:
    """Resuelve un nombre de archivo y ejecuta la herramienta documental."""

    def __init__(
        self,
        matcher: RapidFuzzCommandMatcher,
        document_service: DocumentReadingService,
        registry: ToolRegistry,
        speech_output: DocumentSpeechOutput,
    ) -> None:
        self._matcher = matcher
        self._document_service = document_service
        self._registry = registry
        self._speech_output = speech_output

    def handle(self, transcript: str) -> bool:
        match = self._matcher.match_prefix(
            transcript,
            allowed_command_ids=frozenset({DOCUMENT_READ_COMMAND_ID}),
        )
        if not match.candidates:
            return False

        candidate = match.candidates[0]
        _, stop_words = self._matcher.command_target_settings(
            DOCUMENT_READ_COMMAND_ID
        )
        words = normalize_command_text(transcript).split()
        target = " ".join(
            word
            for word in words[len(candidate.matched_phrase.split()):]
            if word not in stop_words
        )
        if not target:
            self._speech_output.speak(
                "Di «lee» seguido del nombre de un archivo .txt o .md."
            )
            return True

        try:
            documents = self._document_service.list_documents()
        except DocumentServiceError:
            self._speech_output.speak(
                "No puedo acceder a la carpeta de documentos autorizada."
            )
            return True

        ranked = sorted(
            (
                (
                    max(
                        fuzz.WRatio(
                            target,
                            normalize_command_text(document.name.rsplit(".", 1)[0]),
                        ),
                        fuzz.WRatio(
                            target,
                            normalize_command_text(document.name),
                        ),
                    ),
                    document,
                )
                for document in documents
            ),
            key=lambda item: (-item[0], item[1].name.casefold()),
        )
        qualified = tuple(
            item
            for item in ranked
            if item[0] >= DOCUMENT_MATCH_THRESHOLD
        )
        if not qualified:
            self._speech_output.speak(
                "No encontré ese documento .txt o .md en la carpeta Documentos."
            )
            return True

        best_score = qualified[0][0]
        close_matches = tuple(
            document
            for score, document in qualified
            if best_score - score <= DOCUMENT_AMBIGUITY_MARGIN
        )
        if len(close_matches) != 1:
            names = ", ".join(document.name for document in close_matches)
            self._speech_output.speak(
                f"Encontré varios documentos: {names}. "
                "Repite la orden con el nombre completo."
            )
            return True

        document = close_matches[0]
        try:
            content = self._registry.execute(
                DOCUMENT_READ_TOOL_ID,
                {"document_id": document.document_id},
            )
        except DocumentServiceError as error:
            self._speech_output.speak(str(error))
            return True
        if not isinstance(content, str):
            raise RuntimeError("La herramienta de lectura no devolvió texto.")
        self._speech_output.speak(f"{document.name}: {content}")
        return True
