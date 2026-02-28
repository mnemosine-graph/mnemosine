from __future__ import annotations


class MnemosinError(Exception):
    """Eccezione base del progetto."""


class GraphNotFoundError(MnemosinError): ...


class OntologyNotFoundError(MnemosinError): ...


class ExtractionError(MnemosinError): ...


class RetrievalError(MnemosinError): ...


class FormatterError(MnemosinError): ...


class DatabaseConnectionError(MnemosinError): ...


class CypherValidationError(MnemosinError): ...
