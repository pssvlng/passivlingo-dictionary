from nltk.corpus import wordnet as wn
from nltk.corpus.reader.wordnet import WordNetError
from passivlingo_dictionary.models.Word import Word
import copy
from passivlingo_dictionary.models.LinguisticCounter import LinguisticCounter
from passivlingo_dictionary.models.LanguageDescriptions import LanguageDescriptions
from passivlingo_dictionary.models.GenericLanguageDescriptions import GenericLanguageDescriptions
from passivlingo_dictionary.helpers.Constants import VALID_WORDNET_LANGS
from passivlingo_dictionary.helpers.Constants import VALID_EU_LANGS
from passivlingo_dictionary.helpers.Constants import OWN_TO_NLTK_LANGMAP
from passivlingo_dictionary.helpers.Constants import OWN_TO_NLTK_LANGMAP_EXCLUSIONS
from passivlingo_dictionary.helpers.CommonHelper import CommonHelper
from .WordNetWrapper import WordNetWrapper
from passivlingo_dictionary.searchChains.CategorySearchChain import CategorySearchChain
from passivlingo_dictionary.searchChains.WordKeySearchChain import WordKeySearchChain

class NltkWordNetWrapper(WordNetWrapper):
    
    def __init__(self, filterLang):
        if filterLang:
            self.filterLang = ['eng']
            for lang in filterLang.split(','):
                code = self.getWordnetLanguageCode(lang)
                # Deduplicate while preserving the caller's order: building
                # this through a set leaves the order unspecified, which
                # surfaces downstream wherever the list is iterated.
                if code not in self.filterLang:
                    self.filterLang.append(code)
        else:
            self.filterLang = ['eng', 'fra', 'ita', 'spa', 'por', 'nld']    
            
    def getPOSDescription(self, pos):   
        if pos in ['t', 'c', 'p']:
            return 'Unknown'

        if pos == wn.VERB:
            return 'Verb'
        if pos == wn.NOUN:
            return 'Noun'
        if pos == wn.ADJ:
            return 'Adjective'
        if pos == wn.ADV:
            return 'Adverb'
        if pos == wn.ADJ_SAT:
            return 'Adjective'                

        raise ValueError(f'Unknown POS: {pos}. Unable to find corresponding description')         
    
    def getWordByPos(self, pSynsets, classifier, posDescription):         
        result = []
        for synset in pSynsets:
            if synset.name().split('.')[1] == classifier:
                item = Word()
                item.lang = 'en'
                item.wordnetId = 'nltk'
                item.name = synset.name().split('.')[0].replace('_', ' ')
                item.pos = posDescription                
                item.definition = synset.definition()                
                item.example = synset.examples()[0] if len(synset.examples()) > 0 else ''
                item.offset = synset.offset()
                item.wordKey = synset.name()
                item.linguisticCounter = self.getLinguisticCounter(synset)
                #TODO: Deprecated - use only GenericLanguageDescriptions object in future
                item.languageDescriptions = self.getLanguageDescriptions(synset)
                item.genericLanguageDescriptions = self.getGenericLanguageDescriptions(synset)
                item.synonyms = self.getSynonyms(synset, synset.name().split('.')[0])
                result.append(item)

        return result        
        
    def getWord(self, synset): 
        result = Word()
        result.lang = 'en'
        result.wordnetId = 'nltk'
        result.name = synset.name().split('.')[0].replace('_', ' ')
        result.pos = self.getPOSDescription(synset.name().split('.')[1])       
        result.definition = synset.definition()                
        result.example = synset.examples()[0] if len(synset.examples()) > 0 else ''
        result.offset = synset.offset()
        result.wordKey = synset.name()
        result.linguisticCounter = self.getLinguisticCounter(synset)
        #TODO: Deprecated - use only GenericLanguageDescriptions object in future
        result.languageDescriptions = self.getLanguageDescriptions(synset)
        result.genericLanguageDescriptions = self.getGenericLanguageDescriptions(synset)
        result.synonyms = self.getSynonyms(synset, synset.name().split('.')[0])
        
        return result        
    
    def getLinguisticCounter(self, pSynset): 
        result = LinguisticCounter()
        count = 0
        for lemma in pSynset.lemmas():
            count = count + len(lemma.antonyms())
        result.antonym = count
        result.hypernym = len(pSynset.hypernyms())
        result.hyponym = len(pSynset.hyponyms())
        result.holonym = len(pSynset.member_holonyms()) + len(pSynset.part_holonyms())
        result.meronym = len(pSynset.member_meronyms()) + len(pSynset.part_meronyms())
        result.entailment = len(pSynset.entailments())
        result.mt = 1

        return result    
    
    def getSynonyms(self, pSynset, pName):
        results = pSynset.lemma_names()        
        if pName in results:
            results.remove(pName)    
        results = [w.replace('_', ' ') for w in results]

        return results    

    def getAntonyms(self, pSynsets):
        results = []        
        for synset in pSynsets:
            for lemma in synset.lemmas():
                for a in lemma.antonyms():
                    results.append(self.getWord(a.synset()))
                    
        return results      

    def getEntailments(self, pSynsets):
        results = []
        for synset in pSynsets:
            for synset2 in synset.entailments():
                results.append(self.getWord(synset2))
        return results               

    def getHolonyms(self, pSynsets):
        results = []
        #MEMBER HOLONYMS
        for synset in pSynsets:
            for synset2 in synset.member_holonyms():
                results.append(self.getWord(synset2))
        #PART HOLONYMS
        for synset in pSynsets:
            for synset2 in synset.part_holonyms():
                results.append(self.getWord(synset2))
        return results

    def getHypernyms(self, pSynsets):
        results = []
        for synset in pSynsets:
            for synset2 in synset.hypernyms():
                results.append(self.getWord(synset2))
        return results    

    def getHyponyms(self, pSynsets): 
        results = []
        for synset in pSynsets:
            for synset2 in synset.hyponyms():
                results.append(self.getWord(synset2))
        return results

    def getMeronyms(self, pSynsets): 
        results = []
        #MEMBER MERONYMS
        for synset in pSynsets:
            for synset2 in synset.member_meronyms():
                results.append(self.getWord(synset2))
        #PART MERONYMS
        for synset in pSynsets:
            for synset2 in synset.part_meronyms():
                results.append(self.getWord(synset2))
        return results        
    
    def getLanguageDescriptions(self, pSynset):
        result = LanguageDescriptions()                

        for lang in self.filterLang:
            result.setWordDescription(lang, self.getLanguageStr(pSynset, lang).replace("_", " "))        
        
        return result
    
    def getGenericLanguageDescriptions(self, pSynset):
        result = GenericLanguageDescriptions()                        

        for lang in self.filterLang:
            result.setWordDescription(lang, self.getLanguageStr(pSynset, lang).replace("_", " "))        
        
        return result

    def getLanguageStr(self, pSynset, plang):
        result = ''
        filterlist = ['GAP!', 'PSEUDOGAP!']
        try:
            lemmas = pSynset.lemmas(lang=plang)
        except (LookupError, WordNetError):
            # NLTK serves non-English lemmas from its Open Multilingual
            # Wordnet corpus, which is an optional download (and is named
            # differently across NLTK releases: 'omw-1.4', 'omw-2.0'). When it
            # is absent, this backend simply has no translations to offer, so
            # report none rather than failing the whole lookup - English-only
            # operation is a supported configuration.
            #
            # WordNetError covers a language that corpus does not include,
            # such as German: likewise no translations rather than a failure.
            # This method runs for every related synset, so letting it raise
            # broke hypernyms() and the other relations as well.
            return result
        for lemma in lemmas:
            if lemma.name() not in filterlist:
                result = result + lemma.name() + ','
        if len(result) > 0:
            result = result[:-1]

        return result

    def translatePos(self, woi, posToken, lang):
        woi = woi.replace(" ", "_")
        
        lang = self.getWordnetLanguageCode(lang)

        if lang not in VALID_WORDNET_LANGS:
            return []
        return self.__synsets(woi, lang, pos=posToken)

    def translate(self, woi, lang = None):
        woi = woi.replace(" ", "_")

        result = []
        if lang == None:
            for l in self.filterLang:
                result = result + self.__synsets(woi, l)

        if len(result) > 0:
            return result

        if lang not in VALID_WORDNET_LANGS:
            return []

        return self.__synsets(woi, lang)

    def __synsets(self, woi, lang, pos=None):
        """Look up synsets for a language, tolerating a missing OMW corpus.

        Non-English lookups read NLTK's Open Multilingual Wordnet corpus,
        which is an optional download and is named differently across NLTK
        releases ('omw-1.4', 'omw-2.0'). When it is absent there are simply no
        synsets to return for that language, so report none rather than
        failing the whole query - English-only operation is supported.

        A language the corpus does not include, such as German, raises
        WordNetError rather than LookupError, and is treated the same way.
        """
        try:
            if pos is None:
                return wn.synsets(woi, lang=lang)
            return wn.synsets(woi, lang=lang, pos=pos)
        except (LookupError, WordNetError):
            return []

    def isValidWordKey(self, wordkey):
        wordkeyArr = wordkey.split('.')
        return len(wordkeyArr) == 3

    def getWordKey(self, wordkey):         
        return wordkey

    def getWordKeySynset(self, wordkey, lang):
        return wn.synset(wordkey)       

    def filterResults(self, result, items):
        #if self.filterLang is not None and not any(isinstance(val, (CategorySearchChain, WordKeySearchChain)) for val in items):    
        #    return list(filter(lambda x: x.LanguageDescriptions.getWordDescription(self.filterLang) != '', result))            
        return result                   
    
    def getWordnetLanguageCode(self, lang):
        langMap = {}
        langMap.update(OWN_TO_NLTK_LANGMAP)
        langMap.update(OWN_TO_NLTK_LANGMAP_EXCLUSIONS)
        return CommonHelper.getWordnetLanguageCode(lang, VALID_WORDNET_LANGS, langMap)

    def getWordsFromIli(self, ili, lang):
        return []

    def getSynsetsFromIli(self, ili, lang):
        return []    

    def __repr__(self):
        return 'NltkWordNetWrapper()'
