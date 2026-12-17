Changelog
===========

2.1.0
-------

Added
^^^^^^^

- :class:`~passivlingo_dictionary.exceptions.UnsupportedOperationWarning`,
  issued when
  :meth:`~passivlingo_dictionary.core.Synset.translate` or
  :meth:`~passivlingo_dictionary.core.Synset.definitions` is called on the
  ``nltk`` backend, which has no Interlingual Index. These methods return the
  same empty results as before; the warning makes it possible to tell a
  backend that cannot answer from a concept with no counterpart. Callers who
  prefer an exception can escalate it with :func:`warnings.filterwarnings`
  (:doc:`guides/interlingual`).

- :meth:`~passivlingo_dictionary.core.Sense.antonyms`, returning the senses
  that are antonyms of a sense. Antonymy links senses, not synsets, so this
  records which word is the opposite of which; ``Synset.antonyms()`` returns
  the union over member senses and loses that pairing
  (:doc:`guides/relations`).

- Taxonomy and similarity methods on
  :class:`~passivlingo_dictionary.core.Synset`: ``hypernym_paths()``,
  ``min_depth()``, ``max_depth()``, ``lowest_common_hypernyms()``,
  ``path_similarity()`` and ``wup_similarity()``. They pass through to ``wn``
  or NLTK. Paths have ``wn``'s shape on both backends, and two synsets that
  no hypernym path connects give ``None`` (:doc:`guides/relations`).

Changed
^^^^^^^^^

- :meth:`~passivlingo_dictionary.core.Synset.relations` raises
  :class:`~passivlingo_dictionary.exceptions.InvalidQueryError` for an unknown
  relation name, instead of a plain :class:`ValueError`. The class now also
  derives from :class:`ValueError`, so existing ``except ValueError`` clauses
  keep working.

Fixed
^^^^^^^

- Machine-translated words no longer raise :class:`AttributeError` from
  ``lang``, ``pos``, ``forms()``, ``senses()`` and ``translate()``. ``lang`` is
  the target language, ``pos`` is ``None``, and the methods return empty
  results. ``synsets()`` returns an empty list, where it previously returned a
  placeholder that failed when used (:doc:`guides/fallback`).

- On the ``nltk`` backend, ``Synset.antonyms()`` listed a synset twice when
  two member senses had antonyms in it (``large.a.01`` returned
  ``small.a.01`` twice). Each synset is now listed once, as on the ``omw``
  backend. The legacy ``Dictionary`` interface is unchanged.

- On the ``nltk`` backend configured with a language NLTK's multilingual
  corpus does not include, such as German, relation methods
  (``hypernyms()``, ``hyponyms()``, ...) and queries without ``pos`` raised
  NLTK's own ``WordNetError``, which ``except passivlingo_dictionary.Error``
  did not catch, and ``descriptions()`` raised
  :class:`~passivlingo_dictionary.exceptions.BackendError`. Such a language now
  has no word forms, as when the corpus is not installed: the relations and
  queries return their English results, and ``descriptions()`` gives an empty
  list for that language.

- A lookup with no direct match loaded the spaCy model again on every call,
  which took about half a second. The default lemmatizer is now created once
  per language and kept, so an inflected form such as ``houses`` is found in
  milliseconds. Results are unchanged.

2.0.1
-------

Added
^^^^^^^

- :meth:`~passivlingo_dictionary.core.Synset.definitions`, returning the gloss
  per language — the multilingual counterpart of
  :meth:`~passivlingo_dictionary.core.Synset.definition`, as
  ``descriptions()`` is to ``lemmas()``.

Changed
^^^^^^^^^

- ``translate()`` accepts multiple languages, in the same forms as
  :class:`~passivlingo_dictionary.Wordnet` and ``descriptions()``: a single
  code, a space- or comma-separated string, or a sequence. Previously only a
  single code was accepted and ``'de fr'`` raised
  :class:`~passivlingo_dictionary.exceptions.LanguageError`. Existing
  single-language calls are unaffected.

- ``descriptions()`` now includes the synset's own language, whose entry
  equals :meth:`~passivlingo_dictionary.core.Synset.lemmas`. It previously
  returned an empty list for that language, on the reasoning that restating
  the queried lemmas added nothing — but this made a result incomplete with
  respect to the languages asked for, and disagreed with ``definitions()``,
  which already included it.

- ``translate()`` with no ``lang`` argument now returns the languages the
  owning :class:`~passivlingo_dictionary.Wordnet` was configured with, rather
  than every installed lexicon. It previously disagreed with
  ``descriptions()``, which already honoured the configuration, and with its
  own documentation. Callers who configured a narrow language set and relied
  on the wider result should pass ``lang`` explicitly.

Fixed
^^^^^^^

- ``translate()`` called with no ``lang`` argument returned synsets whose
  ``lang`` attribute was ``None``, because the requested language was stored
  on each result rather than the language the result belongs to. Each synset
  now reports its own language, which is what makes language-keyed mappings
  such as ``{s.lang: s.definition() for s in synset.translate()}`` possible.
  Calls that passed an explicit language were never affected.

- The configured languages were deduplicated through a set, leaving their
  order unspecified between runs. Anything iterating them — the default
  ``translate()``, the machine-translation fallback — could vary from one
  process to the next. Order now follows the configuration.

2.0.0
-------

The interface described throughout this documentation — :class:`Wordnet`,
:class:`Word`, :class:`Sense`, :class:`Synset` — is new in this release. The
earlier ``Dictionary`` / ``SearchParam`` interface remains available and
unchanged at its existing import paths; see :doc:`guides/legacy`.

Added
^^^^^^^

- :class:`~passivlingo_dictionary.Wordnet` as a configured entry point over
  both the ``omw`` and ``nltk`` backends, with a single object model across
  the two (:doc:`guides/basic`).
- Semantic relations as direct methods on
  :class:`~passivlingo_dictionary.core.Synset` (:doc:`guides/relations`).
- Interlingual Index lookup via
  :meth:`~passivlingo_dictionary.core.Synset.translate`, and multilingual
  word forms via :meth:`~passivlingo_dictionary.core.Synset.descriptions`
  (:doc:`guides/interlingual`).
- Retrieval-step provenance on results via ``Word.source``
  (:doc:`guides/fallback`).
- A typed exception hierarchy rooted at
  :class:`~passivlingo_dictionary.exceptions.Error`.

Fixed
^^^^^^^

- Queries against a language with no installed lexicon, and other failures
  originating in an underlying backend, now raise
  :class:`~passivlingo_dictionary.exceptions.BackendError` rather than
  letting a backend-specific exception escape.

- An empty or whitespace-only query form now returns no results. Previously
  the backends treated it as an unfiltered query and returned an arbitrary
  synset.

- :meth:`~passivlingo_dictionary.Wordnet.synset` raises
  :class:`~passivlingo_dictionary.exceptions.BackendError` for an
  unresolvable identifier. Previously a malformed identifier could return an
  unrelated synset.

- The ``nltk`` backend no longer fails when NLTK's optional Open Multilingual
  Wordnet corpus is absent; multilingual results are empty instead. The
  corpus is named differently across NLTK releases (``omw-1.4``,
  ``omw-2.0``), so requiring it made the backend fragile.
