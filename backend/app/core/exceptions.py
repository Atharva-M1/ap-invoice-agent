class APInvoiceError(Exception):
    """Base error for the AP invoice agent."""


class ExtractionError(APInvoiceError):
    pass


class MatchError(APInvoiceError):
    pass


class NotFoundError(APInvoiceError):
    pass
