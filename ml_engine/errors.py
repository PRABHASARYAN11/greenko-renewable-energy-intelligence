"""Exception types for the ML engine."""


class MLEngineError(Exception):
    """Base class for all ML engine errors."""


class PayloadError(MLEngineError, ValueError):
    """The input payload does not match the contract (missing, wrong type, bad value)."""


class SensorRangeError(PayloadError):
    """A sensor value is outside the hard physical sanity limits."""


class ModelArtifactError(MLEngineError):
    """The model file is missing, corrupt, or of an unexpected type or version."""
