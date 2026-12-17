"""Tests for the new public API: Wordnet, Word, Sense, Synset, RelationCounts,
and the module-level convenience functions. Exercised against the same real
locally-installed WordNet data (own-wordnet lexicons en/de/es/fr/it/nl/pt,
NLTK English data) as the legacy test suite, with network calls mocked for
the machine-translation fallback path.

These tests also serve as a parity check: the underlying matching/relation
logic is unchanged from the legacy Dictionary/SearchParam path (this is a
thin layer over the same wrappers), so results are checked against the same
known word/relation fixtures already proven in tests/test_wrappers.py and
tests/test_search_chains.py.
"""
import dataclasses
import warnings

import pytest

import passivlingo_dictionary as pld
from passivlingo_dictionary.core import RelationCounts, Sense, Synset, Word, Wordnet
from passivlingo_dictionary.exceptions import (
    BackendError,
    Error,
    InvalidQueryError,
    LanguageError,
    UnsupportedOperationWarning,
)
from passivlingo_dictionary.Dictionary import Dictionary
from passivlingo_dictionary.models.SearchParam import SearchParam

from conftest import skip_without_lexicon


class _FakeTranslator:
    def translate(self, source_lang, target_lang, woi):
        return f'{woi}-{target_lang}'


class _EmptyTranslator:
    def translate(self, source_lang, target_lang, woi):
        return ''


class TestWordnetConstruction:
    def test_default_backend_is_omw(self):
        assert Wordnet().backend == 'omw'

    def test_nltk_backend_selection(self):
        assert Wordnet(backend='nltk').backend == 'nltk'

    def test_unknown_backend_raises_language_error(self):
        with pytest.raises(LanguageError, match='Unknown backend'):
            Wordnet(backend='not-a-backend')

    def test_lang_accepts_space_separated_string(self):
        wordnet = Wordnet(backend='omw', lang='de fr es')
        assert set(wordnet._wrapper.filterLang) >= {'de', 'fr', 'es'}

    def test_lang_accepts_comma_separated_string(self):
        wordnet = Wordnet(backend='omw', lang='de,fr,es')
        assert set(wordnet._wrapper.filterLang) >= {'de', 'fr', 'es'}

    def test_lang_accepts_a_list(self):
        wordnet = Wordnet(backend='omw', lang=['de', 'fr'])
        assert set(wordnet._wrapper.filterLang) >= {'de', 'fr'}

    def test_unresolvable_language_code_raises_language_error(self):
        with pytest.raises(LanguageError):
            Wordnet(backend='omw', lang='zz-totally-unknown')

    def test_repr(self):
        assert repr(Wordnet(backend='nltk')) == "Wordnet(backend='nltk')"


class TestWordnetSynsets:
    def test_basic_lookup_returns_synsets(self):
        wordnet = Wordnet(lang='de')
        synsets = wordnet.synsets('house', pos='n')
        assert len(synsets) > 0
        assert all(isinstance(s, Synset) for s in synsets)
        assert any(s.lemmas()[0] == 'house' for s in synsets)

    def test_unknown_word_returns_empty_list(self):
        wordnet = Wordnet(lang='de')
        assert wordnet.synsets('zzznotarealwordatall', pos='n') == []

    def test_pos_filters_results(self):
        wordnet = Wordnet(lang='de')
        synsets = wordnet.synsets('house', pos='n')
        assert all(s.pos == 'n' for s in synsets)

    def test_single_synset_lookup_by_id(self):
        wordnet = Wordnet(lang='de')
        synset = wordnet.synset('house.n.03549540.ewn')
        assert synset.id == 'house.n.03549540.ewn'
        assert synset.definition() == (
            'a dwelling that serves as living quarters for one or more families'
        )

    def test_unresolvable_id_raises_backend_error(self):
        wordnet = Wordnet(lang='de')
        with pytest.raises(BackendError):
            wordnet.synset('not.a.real.key.ewn')

    def test_nltk_backend_synsets(self):
        wordnet = Wordnet(backend='nltk')
        synsets = wordnet.synsets('house', pos='n')
        assert len(synsets) > 0
        assert synsets[0].backend == 'nltk'
        assert synsets[0].id == 'house.n.01'
        assert synsets[0].lang == 'en'


class TestWordnetWords:
    def test_basic_lookup(self):
        wordnet = Wordnet(lang='de')
        words = wordnet.words('house', pos='n')
        assert len(words) > 0
        assert all(isinstance(w, Word) for w in words)
        assert all(w.source == 'wordnet' for w in words)

    def test_lemmatization_fallback_tags_source(self):
        wordnet = Wordnet(lang='de')
        words = wordnet.words('houses')
        assert len(words) > 0
        assert any(w.lemma() == 'house' for w in words)
        assert all(w.source == 'lemmatized' for w in words)

    def test_machine_translation_fallback(self):
        wordnet = Wordnet(lang='de', translator=_FakeTranslator())
        words = wordnet.words('zzznotarealwordatall')
        assert len(words) == 1
        assert words[0].source == 'machine_translation'
        assert words[0].lemma() == 'zzznotarealwordatall-de'

    def test_no_translator_configured_returns_empty_on_total_miss(self):
        wordnet = Wordnet(lang='de')
        assert wordnet.words('zzznotarealwordatall') == []

    def test_translator_returning_empty_string_falls_through_to_empty_list(self):
        wordnet = Wordnet(lang='de', translator=_EmptyTranslator())
        assert wordnet.words('zzznotarealwordatall') == []

    def test_nltk_backend_words(self):
        wordnet = Wordnet(backend='nltk')
        words = wordnet.words('happy', pos='a')
        assert len(words) > 0
        assert words[0].lemma() == 'happy'
        assert words[0].backend == 'nltk'


@skip_without_lexicon('hyfr')
@skip_without_lexicon('hyde')
class TestMachineTranslatedWord:
    """A machine-translated word belongs to no synset. Every accessor must
    say so with an empty value; most previously raised AttributeError from a
    placeholder synset."""

    @staticmethod
    def _word(backend='omw', configured='de', **query):
        # A lemmatizer that finds nothing: these tests need the fallback, not
        # lemmatization, and the default lemmatizer needs a spaCy model for
        # the query language, which CI installs only for English.
        wordnet = Wordnet(backend=backend, lang=configured,
                          translator=_FakeTranslator(), lemmatizer=lambda form: [])
        word, = wordnet.words('zzznotarealword', **query)
        assert word.source == 'machine_translation'
        return word

    @pytest.mark.parametrize('backend, configured', [('omw', 'de'), ('nltk', 'fr')])
    def test_carries_no_lexical_information(self, backend, configured):
        word = self._word(backend, configured)
        assert word.lemma() == f'zzznotarealword-{configured}'
        assert word.backend == backend
        assert word.pos is None
        assert word.synsets() == []
        assert word.senses() == []
        assert word.forms() == []
        assert word.translate() == {}

    def test_lang_is_the_first_configured_language(self):
        assert self._word(configured='de fr').lang == 'de'

    def test_lang_is_the_explicitly_requested_language(self):
        assert self._word(configured='de fr', lang='fr').lang == 'fr'

    def test_lang_is_reported_in_canonical_form(self):
        assert self._word(configured='deu').lang == 'de'


class TestWordnetSenses:
    def test_basic_lookup(self):
        wordnet = Wordnet(lang='de')
        senses = wordnet.senses('house', pos='n')
        assert len(senses) > 0
        assert all(isinstance(s, Sense) for s in senses)

    def test_nltk_backend_senses(self):
        wordnet = Wordnet(backend='nltk')
        senses = wordnet.senses('house', pos='n')
        assert len(senses) > 0


class TestSynsetRelations:
    """Same fixture words/relations already proven against the legacy
    wrapper/extractor path in tests/test_wrappers.py, exercised here through
    the new Synset API to confirm identical underlying behavior."""

    def test_hypernyms(self):
        wordnet = Wordnet(lang='de')
        synset = wordnet.synsets('vehicle', pos='n')[0]
        assert 'transport' in [s.lemmas()[0] for s in synset.hypernyms()]

    def test_hyponyms(self):
        wordnet = Wordnet(lang='de')
        synset = wordnet.synsets('vehicle', pos='n')[0]
        names = [s.lemmas()[0] for s in synset.hyponyms()]
        assert 'rocket' in names

    def test_antonyms(self):
        wordnet = Wordnet(lang='de')
        synset = wordnet.synsets('hot', pos='a')[0]
        assert 'cold' in [s.lemmas()[0] for s in synset.antonyms()]

    def test_meronyms(self):
        wordnet = Wordnet(lang='de')
        synset = wordnet.synsets('house', pos='n')[0]
        assert 'porch' in [s.lemmas()[0] for s in synset.meronyms()]

    def test_holonyms_returns_a_list(self):
        wordnet = Wordnet(lang='de')
        synset = wordnet.synsets('house', pos='n')[0]
        assert isinstance(synset.holonyms(), list)

    def test_entailments(self):
        wordnet = Wordnet(lang='de')
        synset = wordnet.synsets('snore', pos='v')[0]
        assert 'sleep' in [s.lemmas()[0] for s in synset.entailments()]

    def test_relations_returns_all_by_default(self):
        wordnet = Wordnet(lang='de')
        synset = wordnet.synsets('vehicle', pos='n')[0]
        result = synset.relations()
        assert set(result.keys()) == {
            'antonym', 'hypernym', 'hyponym', 'holonym', 'meronym', 'entailment',
        }

    def test_relations_restricts_to_requested_names(self):
        wordnet = Wordnet(lang='de')
        synset = wordnet.synsets('vehicle', pos='n')[0]
        result = synset.relations('hypernym', 'hyponym')
        assert set(result.keys()) == {'hypernym', 'hyponym'}

    def test_relations_rejects_unknown_name(self):
        wordnet = Wordnet(lang='de')
        synset = wordnet.synsets('vehicle', pos='n')[0]
        with pytest.raises(ValueError, match='Unknown relation'):
            synset.relations('not-a-relation')

    def test_unknown_relation_is_a_library_error(self):
        synset = Wordnet(lang='en').synsets('vehicle', pos='n')[0]
        with pytest.raises(InvalidQueryError, match='Unknown relation') as caught:
            synset.relations('hypernym', 'not-a-relation')
        assert isinstance(caught.value, Error)

    def test_nltk_backend_hypernyms(self):
        wordnet = Wordnet(backend='nltk')
        synset = wordnet.synsets('vehicle', pos='n')[0]
        assert 'conveyance' in [s.lemmas()[0] for s in synset.hypernyms()]

    def test_nltk_backend_antonyms(self):
        wordnet = Wordnet(backend='nltk')
        synset = wordnet.synsets('hot', pos='a')[0]
        assert 'cold' in [s.lemmas()[0] for s in synset.antonyms()]


@skip_without_lexicon('hyde')
class TestSynsetTranslate:
    def test_translate_without_lang_labels_each_result_with_its_own_language(self):
        """Regression: translate() with no argument passed the requested
        language (None) through to every result, so each translated synset
        reported lang=None. The language is now taken from each synset's own
        lexicon, which is what makes {synset.lang: synset.definition()}
        mappings across languages possible."""
        wordnet = Wordnet(lang='de fr it')
        synset = wordnet.synsets('happy', pos='a')[0]

        translated = synset.translate()
        assert translated, 'expected translations for a synset with an ILI'
        assert all(t.lang for t in translated), 'every result must report a language'

        languages = {t.lang for t in translated}
        assert {'de', 'fr', 'it'} <= languages

    def test_translate_without_lang_yields_per_language_definitions(self):
        wordnet = Wordnet(lang='de fr')
        synset = wordnet.synsets('happy', pos='a')[0]

        definitions = {t.lang: t.definition() for t in synset.translate()}
        assert definitions['de'] != definitions['en']
        assert definitions['fr'] != definitions['en']

    @pytest.mark.parametrize('lang', ['de fr', 'de,fr', ['de', 'fr']])
    def test_translate_accepts_multiple_languages(self, lang):
        """translate() takes languages the same way Wordnet(lang=...) and
        descriptions(lang=...) do: one code, a space- or comma-separated
        string, or a list."""
        wordnet = Wordnet(lang='de fr it')
        synset = wordnet.synsets('happy', pos='a')[0]
        assert sorted(t.lang for t in synset.translate(lang=lang)) == ['de', 'fr']

    def test_translate_single_language_returns_one_synset(self):
        # The ILI identifies one concept per lexicon, so a single-language
        # request yields exactly one synset.
        wordnet = Wordnet(lang='de fr')
        synset = wordnet.synsets('happy', pos='a')[0]
        assert len(synset.translate(lang='de')) == 1

    def test_sense_translate_accepts_multiple_languages(self):
        wordnet = Wordnet(lang='de fr')
        sense = wordnet.synsets('happy', pos='a')[0].senses()[0]
        languages = {s.synset().lang for s in sense.translate(lang='de fr')}
        assert languages == {'de', 'fr'}

    def test_word_translate_accepts_multiple_languages(self):
        wordnet = Wordnet(lang='de fr')
        word = wordnet.words('happy', pos='a')[0]
        lemmas = {
            lemma
            for words in word.translate(lang='de fr').values()
            for lemma in (w.lemma() for w in words)
        }
        assert {'glücklich', 'heureux'} <= lemmas

    def test_result_includes_the_source_synset(self):
        """translate() resolves an ILI across lexicons, and the source lexicon
        is one of them, so the synset itself appears under its own language.
        This matches wn's behaviour and is pinned here because it is
        surprising enough to be 'fixed' by mistake."""
        wordnet = Wordnet(lang='de fr')
        synset = wordnet.synsets('happy', pos='a')[0]

        translated = synset.translate()
        assert any(s.id == synset.id for s in translated)

        others = [s for s in translated if s.lang != synset.lang]
        assert synset.lang not in {s.lang for s in others}
        assert {s.lang for s in others} == {'de', 'fr'}

    def test_bare_call_honours_the_configured_languages(self):
        """Regression: translate() with no argument passed None to the backend,
        which returns every installed lexicon regardless of what the Wordnet
        was configured with. descriptions() already honoured the configuration,
        so the two disagreed."""
        wordnet = Wordnet(lang='de fr')
        synset = wordnet.synsets('happy', pos='a')[0]
        languages = {s.lang for s in synset.translate()}
        assert languages == {'de', 'en', 'fr'}
        assert 'it' not in languages

    def test_translate_by_ili(self):
        wordnet = Wordnet(lang='de')
        synset = wordnet.synsets('happy', pos='a')[0]
        translated = synset.translate(lang='it')
        assert 'felice' in [s.lemmas()[0] for s in translated]

    def test_translate_with_nltk_style_language_code(self):
        # Regression coverage matching the earlier IliSearchChain fix:
        # an NLTK/ISO-639-3-style code ('deu') must resolve through the
        # wrapper's language map before the ILI lookup runs.
        wordnet = Wordnet(lang='de')
        synset = wordnet.synsets('house', pos='n')[0]
        translated = synset.translate(lang='deu')
        assert len(translated) > 0
        assert all(s.lang == 'de' for s in translated)

    def test_translate_without_ili_returns_empty_list(self):
        wordnet = Wordnet(backend='nltk')
        synset = wordnet.synsets('house', pos='n')[0]
        assert synset.translate(lang='de') == []

    def test_translate_without_any_ili_returns_empty_list(self):
        # A synset with no ILI at all (e.g. a raw object lacking one) should
        # short-circuit to [] rather than error.
        wordnet = Wordnet(lang='de')
        synset = Synset(wordnet._wrapper, _NoIliSynset())
        assert synset.translate(lang='de') == []


class _NoIliSynset:
    ili = None


@skip_without_lexicon('hyde')
@skip_without_lexicon('hyde')
class TestCrossLingualLanguageConsistency:
    """The three cross-lingual methods must agree on which languages they
    cover, both when defaulting to the Wordnet's configuration and when given
    an explicit selection."""

    @pytest.mark.parametrize('configured', ['de fr', 'de fr it'])
    def test_all_three_default_to_the_configured_languages(self, configured):
        wordnet = Wordnet(lang=configured)
        synset = wordnet.synsets('happy', pos='a')[0]

        from_translate = {s.lang for s in synset.translate()}
        from_descriptions = set(synset.descriptions())
        from_definitions = set(synset.definitions())

        assert from_translate == from_descriptions == from_definitions

    def test_all_three_honour_an_explicit_selection(self):
        wordnet = Wordnet(lang='de fr it')
        synset = wordnet.synsets('happy', pos='a')[0]

        assert {s.lang for s in synset.translate(lang='de fr')} == {'de', 'fr'}
        assert set(synset.descriptions(lang='de fr')) == {'de', 'fr'}
        assert set(synset.definitions(lang='de fr')) == {'de', 'fr'}

    def test_own_language_is_present_in_both_mappings(self):
        """descriptions() previously omitted the synset's own language,
        returning an empty list for it, while definitions() included it. Both
        now cover every requested language, and the own-language entries agree
        with the singular accessors."""
        wordnet = Wordnet(lang='de fr')
        synset = wordnet.synsets('happy', pos='a')[0]

        assert synset.descriptions()[synset.lang] == synset.lemmas()
        assert synset.definitions()[synset.lang] == synset.definition()

    def test_own_language_is_not_english_specific(self):
        # The rule is "the synset's own language", not "English".
        wordnet = Wordnet(lang='de fr')
        german = next(s for s in wordnet.synsets('car') if s.lang == 'de')
        descriptions = german.descriptions()
        assert descriptions['de'] == german.lemmas()
        assert descriptions['en']  # other languages still populated

    def test_language_order_follows_the_configuration(self):
        """The configured languages were deduplicated through a set, leaving
        their order unspecified. Anything iterating them — the default
        translate(), the machine-translation fallback — then varied between
        runs."""
        wordnet = Wordnet(lang='de fr es')
        assert wordnet._wrapper.filterLang == ['en', 'de', 'fr', 'es']

    def test_configuration_excludes_uninstalled_choices(self):
        # Italian is installed but not configured, so it must not appear.
        wordnet = Wordnet(lang='de')
        synset = wordnet.synsets('happy', pos='a')[0]
        assert 'it' not in {s.lang for s in synset.translate()}
        assert 'it' not in synset.descriptions()
        assert 'it' not in synset.definitions()


@skip_without_lexicon('hyde')
class TestSynsetDefinitions:
    def test_defaults_to_all_configured_languages(self):
        wordnet = Wordnet(lang='de fr it')
        synset = wordnet.synsets('happy', pos='a')[0]
        definitions = synset.definitions()
        assert {'en', 'de', 'fr', 'it'} <= set(definitions)
        assert all(isinstance(text, str) and text for text in definitions.values())

    def test_definitions_differ_per_language(self):
        wordnet = Wordnet(lang='de fr')
        synset = wordnet.synsets('happy', pos='a')[0]
        definitions = synset.definitions()
        assert definitions['de'] != definitions['en']
        assert definitions['fr'] != definitions['en']

    def test_own_language_definition_matches_definition_method(self):
        wordnet = Wordnet(lang='de')
        synset = wordnet.synsets('happy', pos='a')[0]
        assert synset.definitions()[synset.lang] == synset.definition()

    @pytest.mark.parametrize('lang', ['de fr', 'de,fr', ['de', 'fr']])
    def test_accepts_the_same_language_forms_as_translate(self, lang):
        wordnet = Wordnet(lang='de fr it')
        synset = wordnet.synsets('happy', pos='a')[0]
        assert sorted(synset.definitions(lang=lang)) == ['de', 'fr']

    def test_single_language_subselection(self):
        wordnet = Wordnet(lang='de fr')
        synset = wordnet.synsets('happy', pos='a')[0]
        definitions = synset.definitions(lang='de')
        assert list(definitions) == ['de']
        assert definitions['de']

    def test_unknown_language_raises_language_error(self):
        wordnet = Wordnet(lang='de')
        synset = wordnet.synsets('happy', pos='a')[0]
        with pytest.raises(LanguageError):
            synset.definitions(lang='not-a-lang')

    def test_backend_without_ili_returns_empty_mapping(self):
        synset = Wordnet(backend='nltk').synsets('house', pos='n')[0]
        assert synset.definitions() == {}


class TestUnsupportedOperationWarning:
    """On the NLTK backend, which has no ILI, cross-lingual methods return
    empty results. The warning tells that apart from a concept that has no
    counterpart, without changing what is returned."""

    @staticmethod
    def _nltk_synset():
        return Wordnet(backend='nltk').synsets('house', pos='n')[0]

    @pytest.mark.parametrize('method, expected', [('translate', []), ('definitions', {})])
    @pytest.mark.parametrize('lang', [None, 'fr', 'de fr'])
    def test_nltk_backend_warns_and_still_returns_empty(self, method, expected, lang):
        synset = self._nltk_synset()
        with pytest.warns(UnsupportedOperationWarning) as caught:
            assert getattr(synset, method)(lang=lang) == expected
        assert len(caught) == 1
        assert str(caught[0].message).startswith(f'{method}() is not supported')

    def test_word_and_sense_translate_warn_and_keep_their_results(self):
        word = Wordnet(backend='nltk').words('house', pos='n')[0]
        with pytest.warns(UnsupportedOperationWarning):
            assert word.senses()[0].translate() == []
        with pytest.warns(UnsupportedOperationWarning):
            assert list(word.translate().values()) == [[]]

    @pytest.mark.parametrize('call', [
        lambda synset: synset.translate(),
        lambda synset: synset.definitions(),
        lambda synset: synset.senses()[0].translate(),
        lambda synset: synset.words()[0].translate(),
    ])
    def test_warning_points_at_the_calling_code(self, call):
        with pytest.warns(UnsupportedOperationWarning) as caught:
            call(self._nltk_synset())
        assert caught[0].filename == __file__

    @pytest.mark.parametrize('method', ['translate', 'definitions'])
    def test_warning_can_be_escalated_to_a_library_error(self, method):
        synset = self._nltk_synset()
        with warnings.catch_warnings():
            warnings.simplefilter('error', UnsupportedOperationWarning)
            with pytest.raises(Error):
                getattr(synset, method)()

    def test_nltk_descriptions_do_not_warn(self):
        synset = self._nltk_synset()
        with warnings.catch_warnings():
            warnings.simplefilter('error', UnsupportedOperationWarning)
            assert synset.descriptions()['en'] == ['house']

    def test_omw_synset_without_ili_does_not_warn(self):
        synset = Synset(Wordnet(lang='de')._wrapper, _NoIliSynset())
        with warnings.catch_warnings():
            warnings.simplefilter('error', UnsupportedOperationWarning)
            assert synset.translate(lang='de') == []
            assert synset.definitions(lang='de') == {}

    def test_omw_backend_does_not_warn(self):
        synset = Wordnet(lang='en').synsets('house', pos='n')[0]
        with warnings.catch_warnings():
            warnings.simplefilter('error', UnsupportedOperationWarning)
            assert synset.translate(lang='en')
            assert synset.definitions(lang='en')

    def test_is_public(self):
        assert pld.UnsupportedOperationWarning is UnsupportedOperationWarning
        assert 'UnsupportedOperationWarning' in pld.__all__


class TestSynsetDescriptions:
    def test_defaults_to_configured_languages(self):
        wordnet = Wordnet(lang='de fr')
        synset = wordnet.synsets('house', pos='n')[0]
        descriptions = synset.descriptions()
        assert set(descriptions.keys()) >= {'de', 'fr'}
        assert descriptions['de'] != []

    def test_single_language_filter(self):
        wordnet = Wordnet(lang='de fr')
        synset = wordnet.synsets('house', pos='n')[0]
        assert synset.descriptions(lang='de') == {
            'de': ['Behausung', 'Bude', 'Haus', 'Heim', 'Hütte']
        }

    def test_list_of_languages_filter(self):
        wordnet = Wordnet(lang='de fr')
        synset = wordnet.synsets('house', pos='n')[0]
        result = synset.descriptions(lang=['de', 'fr'])
        assert set(result.keys()) == {'de', 'fr'}

    def test_nltk_style_code_resolves_to_canonical_key(self):
        wordnet = Wordnet(lang='de')
        synset = wordnet.synsets('house', pos='n')[0]
        assert synset.descriptions(lang='deu') == synset.descriptions(lang='de')

    def test_unknown_language_raises_language_error(self):
        wordnet = Wordnet(lang='de')
        synset = wordnet.synsets('house', pos='n')[0]
        with pytest.raises(LanguageError):
            synset.descriptions(lang='not-a-lang')


class TestAntonymy:
    """Antonymy links senses, not synsets. Synset.antonyms() is the union
    over member senses; Sense.antonyms() keeps the pairs. The synset
    {big, large} is the standard case: big-little and large-small."""

    @staticmethod
    def _big(backend):
        lang = 'en' if backend == 'omw' else None
        return Wordnet(backend=backend, lang=lang).synsets('big', pos='a')[0]

    @staticmethod
    def _pairs(synset):
        return {
            sense.word().lemma(): sorted(a.word().lemma() for a in sense.antonyms())
            for sense in synset.senses()
        }

    @pytest.mark.parametrize('backend', ['omw', 'nltk'])
    def test_sense_antonyms_keep_the_pairs(self, backend):
        assert self._pairs(self._big(backend)) == {'big': ['little'], 'large': ['small']}

    @pytest.mark.parametrize('backend', ['omw', 'nltk'])
    def test_sense_antonyms_belong_to_the_antonym_synset(self, backend):
        synset = self._big(backend)
        antonym_synsets = {
            a.synset().id for sense in synset.senses() for a in sense.antonyms()
        }
        assert antonym_synsets == {s.id for s in synset.antonyms()}

    @pytest.mark.parametrize('backend', ['omw', 'nltk'])
    def test_synset_antonyms_list_each_synset_once(self, backend):
        # The nltk backend previously returned small.a.01 twice here.
        antonyms = self._big(backend).antonyms()
        assert len(antonyms) == 1
        assert sorted(antonyms[0].lemmas()) == ['little', 'small']

    @pytest.mark.parametrize('backend', ['omw', 'nltk'])
    def test_relations_agree_with_antonyms(self, backend):
        synset = self._big(backend)
        assert synset.relations('antonym')['antonym'] == synset.antonyms()

    @pytest.mark.parametrize('backend', ['omw', 'nltk'])
    def test_relation_count_counts_sense_links(self, backend):
        synset = self._big(backend)
        assert synset.relation_counts().antonym == 2
        assert len(synset.antonyms()) == 1

    @skip_without_lexicon('hyde')
    def test_sense_antonyms_list_a_duplicated_relation_once(self):
        # The German hybrid lexicon records this sense's antonym relation
        # twice, to the same target sense.
        gross = Wordnet(lang='de').synsets('groß', pos='a', lang='de')[0]
        sense = next(s for s in gross.senses() if s.word().lemma() == 'groß')
        assert [a.word().lemma() for a in sense.antonyms()] == ['minderwertig']

    def test_sense_without_antonym_returns_empty_list(self):
        vehicle = Wordnet(lang='en').synsets('vehicle', pos='n')[0]
        assert all(sense.antonyms() == [] for sense in vehicle.senses())


class TestTaxonomy:
    """Taxonomy and similarity pass through to the backend library. For dog
    and cat both backends give the same values, so the tests run on each."""

    @staticmethod
    def _first(backend, word, pos):
        return Wordnet(backend=backend, lang='en').synsets(word, pos=pos)[0]

    @pytest.mark.parametrize('backend', ['omw', 'nltk'])
    def test_depths(self, backend):
        dog = self._first(backend, 'dog', 'n')
        assert (dog.min_depth(), dog.max_depth()) == (8, 13)

    @pytest.mark.parametrize('backend', ['omw', 'nltk'])
    def test_hypernym_paths_run_from_a_direct_hypernym_to_the_root(self, backend):
        dog = self._first(backend, 'dog', 'n')
        paths = dog.hypernym_paths()
        assert sorted(len(path) for path in paths) == [dog.min_depth(), dog.max_depth()]
        assert {path[0] for path in paths} == set(dog.hypernyms())
        assert all(path[-1].lemmas() == ['entity'] for path in paths)
        assert all(dog not in path for path in paths)
        assert all(s.backend == backend for path in paths for s in path)

    @pytest.mark.parametrize('backend', ['omw', 'nltk'])
    def test_root_and_adjective_have_no_paths(self, backend):
        entity = self._first(backend, 'entity', 'n')
        assert entity.hypernym_paths() == []
        assert entity.min_depth() == 0
        assert self._first(backend, 'big', 'a').hypernym_paths() == []

    @pytest.mark.parametrize('backend', ['omw', 'nltk'])
    def test_lowest_common_hypernyms(self, backend):
        dog, cat = self._first(backend, 'dog', 'n'), self._first(backend, 'cat', 'n')
        assert [s.lemmas()[0] for s in dog.lowest_common_hypernyms(cat)] == ['carnivore']

    @pytest.mark.parametrize('backend', ['omw', 'nltk'])
    def test_similarities(self, backend):
        dog, cat = self._first(backend, 'dog', 'n'), self._first(backend, 'cat', 'n')
        assert dog.path_similarity(cat) == pytest.approx(0.2)
        assert dog.wup_similarity(cat) == pytest.approx(6 / 7)
        assert dog.path_similarity(dog) == pytest.approx(1.0)

    @pytest.mark.parametrize('backend', ['omw', 'nltk'])
    def test_unconnected_verbs_give_none(self, backend):
        run, eat = self._first(backend, 'run', 'v'), self._first(backend, 'eat', 'v')
        assert run.lowest_common_hypernyms(eat) == []
        assert run.path_similarity(eat) is None
        assert run.wup_similarity(eat) is None

    @pytest.mark.parametrize('backend', ['omw', 'nltk'])
    def test_different_parts_of_speech_give_none(self, backend):
        dog, run = self._first(backend, 'dog', 'n'), self._first(backend, 'run', 'v')
        assert dog.lowest_common_hypernyms(run) == []
        assert dog.path_similarity(run) is None
        assert dog.wup_similarity(run) is None

    @pytest.mark.parametrize('method', [
        'lowest_common_hypernyms', 'path_similarity', 'wup_similarity'])
    def test_other_backend_or_non_synset_raises(self, method):
        dog = self._first('omw', 'dog', 'n')
        with pytest.raises(InvalidQueryError):
            getattr(dog, method)(self._first('nltk', 'cat', 'n'))
        with pytest.raises(InvalidQueryError):
            getattr(dog, method)('cat')

    @skip_without_lexicon('hyde')
    def test_translated_synset(self):
        haus = self._first('omw', 'house', 'n').translate(lang='de')[0]
        paths = haus.hypernym_paths()
        assert paths and haus.min_depth() == min(len(path) for path in paths)
        assert all(s.lang == 'de' for path in paths for s in path)


class TestLemmatizerCache:
    def test_default_lemmatizer_is_created_once_per_language(self, monkeypatch):
        from passivlingo_dictionary import core
        from passivlingo_dictionary.helpers.FactoryMethods import FactoryMethods

        real = FactoryMethods.getLemmatizer
        calls = []

        def counting(cls, lang):
            calls.append(lang)
            return real(lang)

        core._default_lemmatizer.cache_clear()
        monkeypatch.setattr(FactoryMethods, 'getLemmatizer', classmethod(counting))
        try:
            wordnet = Wordnet(lang='en')
            # Neither inflected form is in the lexicon, so both fall back to
            # lemmatization.
            assert wordnet.words('houses')[0].source == 'lemmatized'
            assert wordnet.words('cats')[0].source == 'lemmatized'
            assert calls == ['en']
        finally:
            core._default_lemmatizer.cache_clear()


class TestSynsetRelationCounts:
    def test_matches_underlying_wrapper_counts(self):
        wordnet = Wordnet(lang='de')
        synset = wordnet.synsets('vehicle', pos='n')[0]
        counts = synset.relation_counts()
        raw_counts = wordnet._wrapper.getLinguisticCounter(synset._raw)
        assert counts.hypernym == raw_counts.hypernym
        assert counts.hyponym == raw_counts.hyponym
        assert counts.mt == raw_counts.mt

    def test_is_immutable(self):
        counts = RelationCounts(0, 0, 0, 0, 0, 0, 0)
        with pytest.raises(dataclasses.FrozenInstanceError):
            counts.antonym = 99


class TestSynsetEqualityAndRepr:
    def test_equal_synsets_from_same_backend_compare_equal(self):
        wordnet = Wordnet(lang='de')
        a = wordnet.synset('house.n.03549540.ewn')
        b = wordnet.synset('house.n.03549540.ewn')
        assert a == b
        assert hash(a) == hash(b)

    def test_repr_contains_id(self):
        wordnet = Wordnet(lang='de')
        synset = wordnet.synset('house.n.03549540.ewn')
        assert repr(synset) == "Synset('house.n.03549540.ewn')"


class TestWordMethods:
    def test_lemma_and_forms(self):
        wordnet = Wordnet(lang='de')
        word = wordnet.words('house', pos='n')[0]
        assert word.lemma() == 'house'
        assert isinstance(word.forms(), list)

    def test_synsets_and_senses(self):
        wordnet = Wordnet(lang='de')
        word = wordnet.words('house', pos='n')[0]
        assert len(word.synsets()) == 1
        assert len(word.senses()) >= 1

    def test_translate(self):
        wordnet = Wordnet(lang='de')
        word = wordnet.words('happy', pos='a')[0]
        translations = word.translate(lang='it')
        assert any(
            any(w.lemma() == 'felice' for w in words)
            for words in translations.values()
        )

    def test_repr(self):
        wordnet = Wordnet(lang='de')
        word = wordnet.words('house', pos='n')[0]
        assert repr(word) == "Word('house')"


class TestSenseMethods:
    def test_word_and_synset_for_omw_backend(self):
        wordnet = Wordnet(lang='de')
        synset = wordnet.synsets('house', pos='n')[0]
        sense = synset.senses()[0]
        assert sense.word().lemma() == 'house'
        assert sense.synset() == synset

    def test_word_and_synset_for_nltk_backend(self):
        wordnet = Wordnet(backend='nltk')
        synset = wordnet.synsets('house', pos='n')[0]
        sense = synset.senses()[0]
        assert sense.word().lemma() == 'house'
        assert sense.synset().id == synset.id

    def test_examples_for_omw_backend(self):
        wordnet = Wordnet(lang='de')
        synset = wordnet.synsets('house', pos='n')[0]
        sense = synset.senses()[0]
        assert isinstance(sense.examples(), list)


class TestModuleLevelFunctions:
    def test_words(self):
        assert pld.words('house', pos='n')[0].lemma() == 'house'

    def test_synsets(self):
        assert pld.synsets('house', pos='n')[0].lemmas()[0] == 'house'

    def test_senses(self):
        assert len(pld.senses('house', pos='n')) > 0

    def test_backend_argument(self):
        assert pld.synsets('house', pos='n', backend='nltk')[0].backend == 'nltk'


@skip_without_lexicon('hyde')
class TestParityWithLegacyApi:
    """Confirms the new API is a thin layer over the same matching logic
    the legacy Dictionary/SearchParam path uses, not a re-implementation."""

    def test_same_hypernym_result_as_legacy_category_search(self):
        dictionary = Dictionary()
        param = SearchParam()
        param.woi = 'vehicle'
        legacy_result = dictionary.findWords(param)
        noun_word = next(w for w in legacy_result if w.pos == 'Noun')

        param.reset()
        param.wordkey = noun_word.wordKey
        param.category = 'hypernym'
        param.lang = noun_word.lang
        legacy_hypernyms = {w.name for w in dictionary.findWords(param)}

        new_hypernyms = {
            s.lemmas()[0]
            for s in Wordnet(lang='de').synsets('vehicle', pos='n')[0].hypernyms()
        }
        assert new_hypernyms == legacy_hypernyms

    def test_same_definition_as_legacy_lookup(self):
        dictionary = Dictionary()
        param = SearchParam()
        param.woi = 'house'
        legacy_result = dictionary.findWords(param)
        legacy_word = next(w for w in legacy_result if w.wordKey == 'house.n.03549540.ewn')

        new_synset = Wordnet(lang='de').synset('house.n.03549540.ewn')
        assert new_synset.definition() == legacy_word.definition


class TestErrorHandlingRegressions:
    """Regressions for defects found by probing the public API directly.

    Each case previously either leaked an untyped backend exception or
    returned a plausible-looking but wrong result.
    """

    def test_missing_lexicon_raises_backend_error_not_wn_error(self):
        # Japanese has no installed lexicon; wn.Error previously escaped.
        wordnet = Wordnet(lang='ja')
        with pytest.raises(BackendError):
            wordnet.synsets('house')

    def test_missing_lexicon_raises_on_words_and_senses(self):
        wordnet = Wordnet(lang='ja')
        with pytest.raises(BackendError):
            wordnet.words('house')
        with pytest.raises(BackendError):
            wordnet.senses('house')

    def test_translate_to_uninstalled_language_raises_backend_error(self):
        synset = Wordnet(lang='de').synsets('house', pos='n')[0]
        with pytest.raises(BackendError):
            synset.translate(lang='ja')

    def test_module_level_functions_also_raise_typed_errors(self):
        with pytest.raises(BackendError):
            pld.synsets('house', lang='ja')

    def test_every_public_error_derives_from_error(self):
        from passivlingo_dictionary.exceptions import Error
        wordnet = Wordnet(lang='ja')
        with pytest.raises(Error):
            wordnet.synsets('house')

    @pytest.mark.parametrize('form', ['', '   ', '\t\n'])
    def test_empty_query_returns_no_results(self, form):
        # Previously returned an arbitrary synset, because the backends treat
        # an empty form as an unfiltered query.
        assert Wordnet(lang='de').synsets(form) == []
        assert Wordnet(lang='de').words(form) == []

    @pytest.mark.parametrize('bad_id', ['nonsense', '', '   '])
    def test_unresolvable_synset_id_raises_rather_than_returning_a_synset(self, bad_id):
        # 'nonsense' previously returned Synset('psyche.n.05619057.ewn').
        with pytest.raises(BackendError):
            Wordnet().synset(bad_id)

    def test_unresolvable_word_id_raises(self):
        with pytest.raises(BackendError):
            Wordnet().word('nonsense')

    def test_nltk_synset_id_does_not_require_optional_omw_corpus(self):
        """Synset.id previously derived the identifier through the wrapper's
        getWord(), which eagerly builds multilingual descriptions and so
        required NLTK's optional OMW corpus. Reading it from the synset keeps
        the core attribute usable with only the base wordnet corpus."""
        synset = Wordnet(backend='nltk').synsets('vehicle', pos='n')[0]
        assert synset.id == 'vehicle.n.01'

    def test_nltk_relations_do_not_require_optional_omw_corpus(self):
        """NltkWordNetWrapper.getWord() eagerly builds multilingual
        descriptions, which read NLTK's optional OMW corpus. With only the
        core wordnet corpus installed that raised LookupError from every
        relation call; missing translations now degrade to empty."""
        synset = Wordnet(backend='nltk').synsets('vehicle', pos='n')[0]
        assert 'conveyance' in [s.lemmas()[0] for s in synset.hypernyms()]
        descriptions = synset.descriptions()
        assert descriptions['en']  # English is always available

    def test_nltk_relations_work_with_a_language_nltk_lacks(self):
        """NLTK's multilingual corpus has no German, and NLTK reports that
        with its own WordNetError. Every relation call resolves the related
        synsets' word forms in each configured language, so that error
        escaped from hypernyms() and the other relations, outside the
        library's exception hierarchy."""
        synset = Wordnet(backend='nltk', lang='de').synsets('house', pos='n')[0]
        assert 'building' in [s.lemmas()[0] for s in synset.hypernyms()]
        assert synset.relations()['hypernym'] == synset.hypernyms()

    def test_nltk_language_it_lacks_yields_no_forms_rather_than_an_error(self):
        wordnet = Wordnet(backend='nltk', lang='de')
        assert 'house.n.01' in [s.id for s in wordnet.synsets('house')]
        descriptions = wordnet.synsets('house', pos='n')[0].descriptions()
        assert descriptions['en'] == ['house']
        assert isinstance(descriptions['de'], list)
