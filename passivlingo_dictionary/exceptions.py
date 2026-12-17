"""Exception hierarchy for the passivlingo_dictionary public API.

All errors raised by the ``Wordnet``/``Word``/``Sense``/``Synset`` interface
in :mod:`passivlingo_dictionary.core` derive from :class:`Error`, so a caller
can catch every library-specific failure with a single ``except
passivlingo_dictionary.Error:`` clause, the same way :class:`wn.Error` works
in the `wn <https://wn.readthedocs.io>`_ package.

The legacy :class:`~passivlingo_dictionary.Dictionary.Dictionary` /
:class:`~passivlingo_dictionary.models.SearchParam.SearchParam` interface is
unaffected and continues to raise plain :class:`ValueError` as before.
"""


class Error(Exception):
    """Base class for all errors raised by the passivlingo_dictionary API."""


class BackendError(Error):
    """A lookup failed in the underlying WordNet backend (``wn`` or NLTK).

    Typically wraps a :class:`wn.Error` or an NLTK lookup failure that
    occurred while resolving a word, synset, or sense id.
    """


class LanguageError(Error):
    """A language code could not be resolved by the selected backend.

    Raised for language codes that are recognized by neither the ``omw``
    nor the ``nltk`` backend's language tables.
    """


class InvalidQueryError(Error, ValueError):
    """An argument given to a query method is not valid.

    Raised by :meth:`Synset.relations()
    <passivlingo_dictionary.core.Synset.relations>` for an unknown relation
    name. It derives from :class:`ValueError` as well as :class:`Error`, so
    code that catches the plain :class:`ValueError` raised before version
    2.1.0 is unaffected.
    """


class UnsupportedOperationWarning(Error, UserWarning):
    """The selected backend cannot perform the requested operation.

    Issued as a *warning*, not raised, when a cross-lingual method such as
    :meth:`Synset.translate() <passivlingo_dictionary.core.Synset.translate>`
    is called on the ``nltk`` backend, which has no Interlingual Index. The
    method still returns an empty result, so code written for either backend
    keeps running; the warning is what distinguishes "this backend cannot
    answer" from "this concept has no counterpart", for which no warning is
    issued.

    To have it raised instead, use Python's standard warning filter::

        warnings.filterwarnings(
            'error', category=passivlingo_dictionary.UnsupportedOperationWarning)

    It derives from :class:`Error` as well as :class:`UserWarning`, so once
    raised it is caught by ``except passivlingo_dictionary.Error`` like every
    other failure this package reports.
    """
