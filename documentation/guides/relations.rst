Semantic Relations
=====================

Every :class:`~passivlingo_dictionary.core.Synset` exposes its semantic
relations to other synsets as methods — no separate query or category
parameter needed.

.. doctest::

    >>> import passivlingo_dictionary as pld
    >>> wordnet = pld.Wordnet(lang="de")
    >>> vehicle = wordnet.synsets("vehicle", pos="n")[0]

Hypernyms and hyponyms
------------------------

Hypernyms are more general concepts; hyponyms are more specific ones.

.. doctest::

    >>> [s.lemmas()[0] for s in vehicle.hypernyms()]
    ['transport']
    >>> [s.lemmas()[0] for s in vehicle.hyponyms()][:3]
    ['Dodgem', 'craft', 'military vehicle']

Antonyms
----------

.. doctest::

    >>> hot = wordnet.synsets("hot", pos="a")[0]
    >>> [s.lemmas()[0] for s in hot.antonyms()]
    ['cold']

Antonymy differs from the other relations here. In WordNet and WN-LMF it is
a *lexical* relation: it links senses, recording which word is the opposite
of which, not synsets. :meth:`~passivlingo_dictionary.core.Synset.antonyms`
is a convenience that returns the synsets containing an antonym of *any*
member sense. Where several members have antonyms of their own, that loses
the pairing:

.. doctest::

    >>> big = wordnet.synsets("big", pos="a")[0]
    >>> big.lemmas()
    ['big', 'large']
    >>> [s.lemmas() for s in big.antonyms()]
    [['little', 'small']]

:meth:`~passivlingo_dictionary.core.Sense.antonyms` gives the pairs
themselves:

.. doctest::

    >>> for sense in big.senses():
    ...     print(sense.word().lemma(), "<->",
    ...           [a.word().lemma() for a in sense.antonyms()])
    big <-> ['little']
    large <-> ['small']

For the same reason, ``relation_counts().antonym`` counts antonym links
between senses, and can exceed the number of synsets ``antonyms()`` returns.

Meronyms and holonyms
------------------------

Meronyms are parts of the queried concept; holonyms are wholes the queried
concept is a part of.

.. doctest::

    >>> house = wordnet.synsets("house", pos="n")[0]
    >>> [s.lemmas()[0] for s in house.meronyms()][:4]
    ['library', 'garret', 'porch', 'study']

.. note::

   Relations reflect the full lexical data for every sense of the queried
   word, which can surface results that look surprising out of context —
   see :doc:`../faq` for a worked example with ``house``'s holonyms.

Entailments
-------------

For verbs: an entailment is an action necessarily implied by the queried
action.

.. doctest::

    >>> snore = wordnet.synsets("snore", pos="v")[0]
    >>> [s.lemmas()[0] for s in snore.entailments()]
    ['sleep']

Relation counts
------------------

To get a quick summary of how many related synsets exist for each relation
type, without fetching the synsets themselves:

.. doctest::

    >>> counts = vehicle.relation_counts()
    >>> counts.hypernym, counts.hyponym
    (1, 9)

Generic relation access
--------------------------

:meth:`~passivlingo_dictionary.core.Synset.relations` returns a dictionary
of relation name to related synsets, useful when the relation type is
chosen dynamically:

.. doctest::

    >>> result = vehicle.relations("hypernym", "hyponym")
    >>> sorted(result.keys())
    ['hypernym', 'hyponym']

Called with no arguments, it returns every supported relation
(``antonym``, ``hypernym``, ``hyponym``, ``holonym``, ``meronym``,
``entailment``).

Taxonomy and similarity
--------------------------

Depth in the hypernym hierarchy, the paths up to its root, and two
similarity measures pass through to the backend library (``wn`` or NLTK),
so their values follow its definitions:

.. doctest::

    >>> english = pld.Wordnet(lang="en")
    >>> dog = english.synsets("dog", pos="n")[0]
    >>> cat = english.synsets("cat", pos="n")[0]
    >>> dog.min_depth(), dog.max_depth()
    (8, 13)
    >>> sorted(len(path) for path in dog.hypernym_paths())
    [8, 13]
    >>> [s.lemmas()[0] for s in dog.lowest_common_hypernyms(cat)]
    ['carnivore']
    >>> dog.path_similarity(cat), round(dog.wup_similarity(cat), 3)
    (0.2, 0.857)

Each path starts with a direct hypernym and ends at a root, without the
synset itself, as in ``wn``. Two synsets that no hypernym path connects,
such as most pairs of verbs or two different parts of speech, give ``None``
for both similarities and an empty list for ``lowest_common_hypernyms()``.
Both synsets must come from the same backend.

.. note::

   The ``nltk`` backend returns NLTK's own scores, which can differ from
   ``wn``'s in edge cases: NLTK's Wu-Palmer similarity of a synset with itself
   can be below 1.0. Shortest paths and the measures that need extra data
   (Leacock-Chodorow, Resnik, Jiang-Conrath, Lin) are not wrapped; use
   ``wn.similarity`` or NLTK directly for those.
