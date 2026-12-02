"""Project error types."""


class FelineMuseError(Exception):
    """Base class for expected Feline Muse failures."""


class InputError(FelineMuseError):
    """The supplied image cannot be accepted."""


class MethodError(FelineMuseError):
    """Base class for method library failures."""


class MethodValidationError(MethodError):
    """A method entry is malformed or its identifier does not match."""


class MethodConflictError(MethodError):
    """Two method entries share an identifier but differ in payload."""


class MethodNotFoundError(MethodError):
    """The requested method identifier is not registered."""


class RecipeError(FelineMuseError):
    """A recipe is malformed or unsupported."""


class InferenceError(FelineMuseError):
    """Base class for inference failures."""


class InferenceConfigError(InferenceError):
    """Inference cannot start because local configuration is missing."""


class ClaimParseError(InferenceError):
    """The model response does not contain a valid claims payload."""


class RecordError(FelineMuseError):
    """Base class for observation record failures."""


class RecordValidationError(RecordError):
    """An observation record violates the record contract."""


class RecordConflictError(RecordError):
    """An observation identifier exists with a different payload."""


class EvaluationError(FelineMuseError):
    """Base class for L4 evaluation failures."""


class DatasetValidationError(EvaluationError):
    """A fixed image set manifest or image does not satisfy the contract."""


class EvaluationConflictError(EvaluationError):
    """A run identifier exists with a different payload."""


class ViewError(FelineMuseError):
    """Base class for L5 view derivation failures."""


class ViewNotFoundError(ViewError):
    """A referenced observation record does not exist."""
