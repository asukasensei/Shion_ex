class ShionError(Exception):
    """Base exception for Shion_ex runtime errors."""


class ValidationError(ShionError):
    """Raised when a public contract object fails validation."""


class QueueStateError(ShionError):
    """Raised when ack/fail is requested for an unknown in-flight item."""


class DispatchError(ShionError):
    """Raised when a message cannot be dispatched by runtime rules."""
