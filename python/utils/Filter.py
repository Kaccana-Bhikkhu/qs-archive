"""A module that implements filters for events, sessions, excerpts, and annotations."""

from __future__ import annotations

from collections.abc import Iterable, Callable, Iterator
from collections import ChainMap
from dataclasses import dataclass
from typing import Any, Tuple, NamedTuple
from datetime import timedelta
from enum import Enum
from functools import lru_cache
import copy
import re, itertools
import urllib.parse
import Utils, ParseCSV, Mp3DirectCut, Database
import SetupSearch
import BuildReferences

gDatabase:dict[str] = {} # This will be overwritten by the main program

class InverseSet:
    """A class which contains everything except the objects in self.inverse"""
    inverse: set

    def __init__(self,inverse = None):
        if inverse is None:
            self.inverse = set()
        else:
            self.inverse = inverse
    
    def __contains__(self,item):
        return item not in self.inverse
    
    def __repr__(self):
        return f"InverseSet({repr(self.inverse)})"

All = InverseSet(frozenset())

def FrozenSet(item:str|Iterable[str]) -> set[str]:
    """Intelligently converts a string or iterable a frozenset."""
    if type(item) == str:
        return {item}
    elif type(item) not in (frozenset,InverseSet):
        return frozenset(item)
    else:
        return item

def MinimalPrefixMatches(matchStrings: Iterable[str],allStrings: list[str]) -> list[str]:
    """Return a list of prefix strings p such that all matchStrings but no other elements allStrings begin with an element of p.
    allStrings must be unique, alphabatized and contain all members of matchStrings.
    no element of allStrings can be a truncated version of another member.
    This is used to reduce the length of filter strings."""

    matchStrings = FrozenSet(matchStrings)
    # 1. Check parameter validity
    try:
        if len(remainder := matchStrings - set(allStrings)):
            raise ValueError(f"MinimalPrefixMatches: All members of matchStrings must appear in allStrings; {remainder} do not.")
        for first, second in itertools.pairwise(allStrings):
            if first >= second:
                raise ValueError(f"MinimalPrefixMatches argument allStrings is not unique and sorted; {repr(first)} >= {repr(second)}.")
    except ValueError: # Fix these errors by sorting and eliminating duplicates
        allStrings = sorted(dict.fromkeys(allStrings) | dict.fromkeys(matchStrings))

    for first, second in itertools.pairwise(allStrings):
        if second.startswith(first):
            raise ValueError(f"MinimalPrefixMatches: one member of allStrings cannot start with another; {repr(second)} starts with {repr(first)}.")

    output = []
    def ProcessSandwich(firstNoMatch: str,matches: list[str],secondNoMatch: str) -> None:
        # 3. For each match sandwich, output strings with enough characters to distinguish them from the surrounding no match strings.

        prevOutput = None
        for match in matches:
            if prevOutput and match.startswith(prevOutput):
                continue # prevOutput already matches match
            neededChars = max(Utils.MatchingCharCount(match,firstNoMatch),Utils.MatchingCharCount(match,secondNoMatch)) + 1
            prevOutput = match[0:neededChars]
            output.append(prevOutput)

    # 2. "Sandwich" consecutive values in matchStrings between single values not in matchStrings
    prevNoMatch = ""
    sandwiched = []
    for thisString in allStrings:
        if thisString in matchStrings:
            sandwiched.append(thisString)
        elif sandwiched:
            ProcessSandwich(prevNoMatch,sandwiched,thisString)
            sandwiched.clear()
            prevNoMatch = thisString
        else:
            prevNoMatch = thisString
    if sandwiched:
        ProcessSandwich(prevNoMatch,sandwiched,"")

    return output

def AllItems(excerpt: dict) -> Iterator[dict]:
    """If this is an excerpt, iterate over the excerpt and annotations.
    If not, iterate just this item."""

    yield excerpt
    yield from excerpt.get("annotations",())

def AllSingularItems(excerpt: dict) -> Iterator[dict]:
    """Same as AllItems, but yield the excerpt alone without its annotations, followed by the annotations."""

    if excerpt.get("annotations",None):
        yield ChainMap({"annotations":()},excerpt)
        yield from excerpt["annotations"]
    else:
        yield excerpt

class QueryType(Enum):
    READABLE = 1
    OPTIMIZED = 2
    REGEXP = 3
    OPTIMIZED_REGEXP = 4

def CombinedQuery(queries: list[str],operator: str = "|",negate: bool = False):
    "Combine search queries using operator."
    negOp = "!" if negate else ""
    if len(queries) == 1:
        return negOp + queries[0]
    else:
        return f"{negOp}{operator}({' '.join(queries)})"

def IsRegexp(q: QueryType) -> bool:
    return q.value >= QueryType.REGEXP.value
    
class Filter:
    """A filter for excerpts and other dicts.
    Subclasses provide the necessary details."""

    def __init__(self) -> None:
        self.negate:bool = False
    
    def Not(self) -> Filter:
        "Modify this filter to reject what it used to pass and vice-versa."
        self.negate = not self.negate
        return self

    def Match(self,item: dict) -> bool:
        "Return True if this filter passes item."
        return not self.negate
    
    def Count(self,items: Iterable[dict]) -> int:
        "Return the number of items that pass this filter"
        return sum(1 for item in items if self.Match(item))

    def Apply(self,items: Iterable[dict]) -> Iterator[dict]:
        "Return an iterator over items that pass this filter. "
        return (item for item in items if self.Match(item))
    
    def __call__(self,items: Iterable[dict]|list[dict]) -> Iterator[dict]|list[dict]:
        """Apply this filter to an iterable or list of items.
        Return an iterator or list depending on the input type."""
        filteredItems = self.Apply(items)
        if type(items) == list:
            return list(filteredItems)
        else:
            return filteredItems
    
    def Indexes(self,items: Iterable[dict]) -> Iterator[int]:
        "Return the indices of items which pass this filter."
        return (n for n,item in enumerate(items) if self.Match(item))
    
    def Partition(self,items:Iterable[dict]) -> Tuple[list[dict],list[dict]]:
        "Split items into two lists depending on the filter function."

        trueList = []
        falseList = []

        for item in items:
            (trueList if self.Match(item) else falseList).append(item)
        
        return trueList,falseList
    
    def FilterAnnotations(self,excerpt: dict[str]) -> dict[str]:
        """Return an excerpt with only annotations that pass this filter.
        Returns excerpt itself if all annotations pass."""

        newAnnotations = [a for a in excerpt["annotations"] if self.Match(a)]
        if len(newAnnotations) < len(excerpt["annotations"]):
            newExcerpt = copy.copy(excerpt)
            newExcerpt["annotations"] = newAnnotations
            return newExcerpt
        else:
            return excerpt

    def Query(self,kind: QueryType = QueryType.READABLE) -> str:
        """Return a search query equivalent to this filter.
        kind indicates what form the query will take."""
        raise NotImplementedError(f"Filter.Query is not defined for {type(self)}")

PassAll = Filter()
PassNone = Filter().Not()


@lru_cache(maxsize=None)
def AllTagBlobs(endChar = "") -> list[str]:
    """Return a sorted list of blobs for all tags."""
    return sorted(SetupSearch.RawBlobify(t) + endChar for t in gDatabase["tag"])

class Tag(Filter):
    "A filter that passes items containing a particular tag."

    def __init__(self,passTags:str|Iterable[str]) -> None:
        super().__init__()
        self.passTags = FrozenSet(passTags)

    @staticmethod
    def SubtagFilter(tag: str) -> Tag|None:
        """If tag has subtags, return a filter that passes tag and its subtags.
        Return None if tag does not have subtags."""

        subtags = Database.Subtags(tag,aptSubtagsOnly=True)
        subtagCount = len(subtags)
        subtags.add(tag)
        if len(subtags) <= 1:
            return None
        filter = Tag(subtags)
        apt = "apt " if subtagCount != len(Database.Subtags(tag,aptSubtagsOnly=False)) else ""
        baseSubtagDesc = f"{subtagCount} {apt}subtags" if subtagCount > 1 else "subtag"
        if gDatabase["tag"][tag].get("excerptCount"):
            filter.subtagDesc = f"and its {baseSubtagDesc}"
        else:
            filter.subtagDesc = f"({baseSubtagDesc if len(subtags) > 1 else '1 subtag'})"
                # Monkey-patch this description for Build.py and AutoComplete.py to use
        return filter
    
    def Match(self, item: dict) -> bool:
        for i in AllItems(item):
            for t in i.get("tags",()):
                if t in self.passTags:
                    return not self.negate
        
        return self.negate

    def Query(self,kind: QueryType = QueryType.READABLE) -> str:
        if kind == QueryType.REGEXP:
            mergedTags = "|".join(sorted(SetupSearch.RawBlobify(t) for t in self.passTags))
            return r"\[(" + mergedTags + r")\]"
        elif kind == QueryType.OPTIMIZED_REGEXP:
            tagsWithEnding = [SetupSearch.RawBlobify(t) + "]" for t in self.passTags]
            mergedTags = "|".join(MinimalPrefixMatches(tagsWithEnding,AllTagBlobs(endChar="]")))
            mergedTags = mergedTags.replace("]",r"\]")
            return r"\[(" + mergedTags + ")"
        else:
            tagStrs = list(map(lambda t:f"[{t}]",sorted(self.passTags)))
            return CombinedQuery(tagStrs,negate=self.negate)    

class FTag(Tag):
    "A filter that passes excerpts containing particular featured tags."

    def Match(self, item: dict) -> bool:        
        for t in item.get("fTags",()):
            if t in self.passTags:
                return not self.negate
        
        return self.negate

    def Query(self,kind: QueryType = QueryType.READABLE) -> str:
        if self.passTags is All:
            return "+"
        else:
            return super().Query().replace("]","]+")

class HomepageOnlyTag(Tag):
    "A filter that passes excerpts that should be displayed on the homepage despite not being featured."

    def Match(self, item: dict) -> bool:        
        for t in item.get("homepageOnlyTags",()):
            if t in self.passTags:
                return not self.negate
        
        return self.negate

class ClusterFTag(Filter):
    "A filter that passes excerpts that should be featured on a cluster page."

    def __init__(self,cluster:str) -> None:
        super().__init__()
        self.cluster = cluster
        self.passTags = FrozenSet([cluster] + list(gDatabase["subtopic"][cluster]["subtags"]))
    
    def Match(self, item: dict) -> bool:
        for n,t in enumerate(item.get("fTags",())):
            if t in self.passTags:
                flag = item["fTagOrderFlags"][n].upper()
                if flag == ParseCSV.FTagOrderFlag.EVERYWHERE:
                    return not self.negate
                if flag == ParseCSV.FTagOrderFlag.PRIMARY_SUBTOPIC and not t in gDatabase["subtopic"][self.cluster].get("secondarySubtags",()):
                    return not self.negate
        
        return self.negate

class QTag(Tag):
    """A filter that passes items containing a particular qTag.
    Note that this Filter can take only a str as its argument."""
    
    def Match(self, excerpt: dict) -> bool:
        for index in range(excerpt["qTagCount"]):
            if excerpt["tags"][index] in self.passTags:
                return not self.negate

        return self.negate
    
    def Query(self, kind: QueryType = QueryType.READABLE) -> str:
        tagStrs = list(map(lambda t:f"[{t}]//",sorted(self.passTags)))
        return CombinedQuery(tagStrs,negate=self.negate)    
    
    
class MaxFTagOrder(Filter):
    """A class that passes featured excerpts having fTagOrder less than a specified value."""

    def __init__(self,maxOrder:int) -> None:
        super().__init__()
        self.maxOrder = maxOrder
    
    def Match(self, excerpt: dict) -> bool:
        if not excerpt["fTags"]:
            return self.negate
        
        if min(excerpt["fTagOrder"]) > self.maxOrder:
            return self.negate
        else:
            return not self.negate

@lru_cache(maxsize=None)
def IndirectSpeechQuery(queryType: QueryType = QueryType.READABLE) -> str:
    "Return a query that matches indirect speech kinds."
    indirectSpeech = Kind(k for k in gDatabase["kind"] if gDatabase["kind"][k]["indirectSpeech"])
    return indirectSpeech.Query(queryType)
class Teacher(Filter):
    "A filter that passes items containing particular teacher(s)."

    def __init__(self,passTeachers:str|Iterable[str],quotesOthers:bool = True,quotedBy:bool = True) -> None:
        super().__init__()
        self.passTeachers = FrozenSet(passTeachers)
        self.quotesOthers = quotesOthers
        self.quotedBy = quotedBy
    
    def Match(self, item: dict) -> bool:
        teacherNames = {gDatabase["teacher"][t]["attributionName"] for t in self.passTeachers}

        for i in AllItems(item):
            for t in i.get("teachers",()):
                if t in self.passTeachers:
                    if "kind" in i:
                        if self.quotesOthers or not gDatabase["kind"][i["kind"]]["indirectSpeech"]:
                            return not self.negate
                    else:
                        return not self.negate

            if i.get("kind") and gDatabase["kind"][i["kind"]]["indirectSpeech"] and self.quotedBy:
                if i.get("tags",None) and i["tags"][0] in teacherNames:
                    return not self.negate
                
        return self.negate

    def Query(self, kind: QueryType = QueryType.READABLE) -> str:
        if len(self.passTeachers) > 1:
            raise NotImplementedError("Filter.Teacher.Query() currently supports only one teacher.")
        teacher = gDatabase["teacher"][next(iter(self.passTeachers))]["attributionName"]
        
        directPart = "{" + teacher + "}"
        if not self.quotesOthers:
            directPart = CombinedQuery([directPart,"!" + IndirectSpeechQuery(kind)],operator="~")
        parts = [directPart]

        if self.quotedBy:
            firstTagRegexp = r"`\}/?/?\[" + teacher + r"\]`"
                # The first tag follows the last teacher, so search for '}'.
                # Annotations have the form {Last Teacher}//[First tag], so permit matching '//'
            indirectPart = CombinedQuery([firstTagRegexp,IndirectSpeechQuery(kind)],operator="~")
            parts.append(indirectPart)

        return CombinedQuery(parts,negate=self.negate)    
    

class FirstTeacher(Filter):
    "A filter that passes items matching a particular first teacher."

    def __init__(self,firstTeacher:str) -> None:
        super().__init__()
        self.firstTeacher = firstTeacher
    
    def Match(self, item: dict) -> bool:
        for i in AllItems(item):
            if i.get("teachers",None) and i["teachers"][0] == self.firstTeacher:
                return not self.negate
                
        return self.negate


class Kind(Filter):
    "A filter that passes items of a particular kind."

    def __init__(self,passKinds:str|Iterable[str]) -> None:
        super().__init__()
        self.passKinds = FrozenSet(passKinds)
    
    def Match(self, item: dict) -> bool:
        for i in AllItems(item):
            if i["kind"] in self.passKinds:
                return not self.negate
        
        return self.negate

    def Query(self, kind: QueryType = QueryType.READABLE) -> str:
        tagStrs = list(map(lambda c:f"#{c}#",sorted(k.replace(" ","") for k in self.passKinds)))
        return CombinedQuery(tagStrs,negate=self.negate)
    

class Category(Filter):
    "A filter that passes excerpts of a particular category."

    def __init__(self,passCategories:str|Iterable[str]) -> None:
        super().__init__()
        self.passCategories = FrozenSet(passCategories)
    
    def Match(self, item: dict) -> bool:
        for i in AllItems(item):
            if gDatabase["kind"][i["kind"]]["category"] in self.passCategories:
                return not self.negate
        
        return self.negate

    def Query(self, kind: QueryType = QueryType.READABLE) -> str:
        tagStrs = list(map(lambda c:f"&{c}&",sorted(self.passCategories)))
        return CombinedQuery(tagStrs,negate=self.negate)    

class Event(Filter):
    "A filter that passes items within a particular event."

    def __init__(self,passEvents:str|Iterable[str]) -> None:
        super().__init__()
        self.passEvents = FrozenSet(passEvents)
    
    def Match(self, item: dict) -> bool:
        eventCode = item.get("event") or item.get("code")
        if eventCode in self.passEvents:
            return not self.negate
        else:
            return self.negate

    def Query(self, kind: QueryType = QueryType.READABLE) -> str:
        tagStrs = list(map(lambda c:f"@{c}",sorted(self.passEvents)))
        return CombinedQuery(tagStrs,negate=self.negate)    
        
class Flags(Filter):
    """A filter that passes items which contain any of a specified list of flags.
    Does not match flags in annotations."""

    def __init__(self,passFlags:str) -> None:
        super().__init__()
        self.passFlags = passFlags
    
    def Match(self, item):
        if any(char in self.passFlags for char in item.get("flags","")):
            return not self.negate
    
        return self.negate

    def Query(self, kind: QueryType = QueryType.READABLE) -> str:
        if self.passFlags == "d":
            tagStrs = ["#-"]
            return CombinedQuery(tagStrs,negate=self.negate)    
    

class HomepageFlags(Filter):
    "A Filter that passes excerpts that should be diplayed on the homepage based on their fTagOrderFlags."

    def Match(self, excerpt):
        flags = excerpt.get("fTagOrderFlags","")
        if flags and flags.lower() != flags:
            return not self.negate
    
        return self.negate

class Duration(Filter):
    """A filter that passes items which have a duration that falls within a specified range.
    Does not pass items without a duration."""

    def __init__(self, minDuration:timedelta = None, maxDuration:timedelta = None) -> None:
        super().__init__()
        self.minDuration = minDuration
        self.maxDuration = maxDuration
    
    def Match(self, item:dict[str]):
        if "duration" in item:
            duration = Mp3DirectCut.ToTimeDelta(item["duration"])
            if self.minDuration and duration < self.minDuration:
                return self.negate
            if self.maxDuration and duration > self.maxDuration:
                return self.negate
            return not self.negate
        else:
            return self.negate

class TextFilter(Filter):
    """Filter items which contain matching text references."""

    def __init__(self,text: BuildReferences.TextReference):
        super().__init__()
        self.text = text

    def Match(self, item: dict) -> bool:
        for i in Filter.AllItems(item):
            for t in i.get("texts",()):
                if all(self.text[index] == t[index] for index in range(self.text.TextLevel() + 1)):
                    return not self.negate
        
        return self.negate

    def Query(self,kind: QueryType = QueryType.READABLE) -> str:
        return self.text.SearchQuery()



class BookFilter(Filter):
    """Filter items which contain matching text references."""

    def __init__(self,book: BuildReferences.BookReference,isCommentary:bool = None):
        """Filter either books, authors, or commentary/modern.
        If book.title, then filter references to only this book,
        otherwise filter references that have the same author as book.
        if isCommentary is not None, pass only items which match the given commentatarial status.
        """
        super().__init__()
        self.book = book
        self.isCommentary = isCommentary

    def Match(self, item: dict) -> bool:
        raise NotImplemented("Code not written.")
        for i in Filter.AllItems(item):
            for t in i.get("books",()):
                if all(self.book[index] == t[index] for index in range(self.book.TextLevel() + 1)):
                       return not self.negate
        
        return self.negate

    def Query(self,kind: QueryType = QueryType.READABLE) -> str:
        if self.book.abbreviation:
            return self.book.SearchQuery()
        else:
            books = [b for b in gDatabase["reference"].values() if self.book.author in b["author"]]
            bookRefs = [BuildReferences.BookReference(self.book.author,b["abbreviation"].lower()) for b in books]
            if self.isCommentary is not None:
                bookRefs = [b for b in bookRefs if b.IsCommentary() == self.isCommentary]
            bookStrs = [b.SearchQuery() for b in bookRefs]
            if len(bookStrs) > 1:
                return f"|({' '.join(bookStrs)})"
            else:
                return bookStrs[0]


class FilterGroup(Filter):
    """A group of filters to operate on items using boolean operations.
    The default group passes items which match all filters e.g And."""

    def __init__(self,*subFilters:Filter):
        super().__init__()
        self.subFilters = subFilters
        self.operator = "&"
    
    def Match(self, item: dict) -> bool:
        for filter in self.subFilters:
            if not filter.Match(item):
                return self.negate
        
        return not self.negate

    def Query(self, kind: QueryType = QueryType.READABLE) -> str:
        tagStrs = [s.Query(kind) for s in self.subFilters]
        return CombinedQuery(tagStrs,operator=self.operator,negate=self.negate)    
    
    
class And(FilterGroup):
    "Pass items which match all specified filters."
    pass

class Or(FilterGroup):
    "Pass items which match any of the specified filters."

    def __init__(self,*subFilters:Filter):
        super().__init__(*subFilters)
        self.operator = "|"

    def Match(self, item: dict) -> bool:
        for filter in self.subFilters:
            if filter.Match(item):
                return not self.negate
        
        return self.negate

class SingleItemMatch(FilterGroup):
    "Pass excerpts for which the excerpt itself or a single annotation  matches all these conditions."

    def __init__(self,*subFilters:Filter):
        super().__init__(*subFilters)
        self.operator = "~"

    def Match(self, item: dict) -> bool:
        for i in AllSingularItems(item):
            matchesAllFilters = True
            for filter in self.subFilters:
                if not filter.Match(i):
                    matchesAllFilters = False
        
            if matchesAllFilters:
                return not self.negate
        
        return self.negate
    
class ExcerptMatch(FilterGroup):
    "Pass excerpts for which the excerpt itself matches all these conditions. Annotations are ignored."

    def Match(self, item: dict) -> bool:
        excerptOnly = next(iter(AllSingularItems(item)))
        return super().Match(excerptOnly)

def MostRelevant(tags:str|Iterable[str]) -> Filter:
    "Return a filter that passes the most relevant excerpts for the given tag(s)."
    t = FrozenSet(tags)
    relevanceFilter = Or(FTag(t),QTag(t),SingleItemMatch(Tag(t),Category(("Quotes","Stories"))))
    return And(relevanceFilter,Flags(ParseCSV.ExcerptFlag.DEMOTE).Not())

def AllTags(item: dict) -> set:
    """Return the set of all tags in item, which is either an excerpt or an annotation."""
    allTags = set(item.get("tags",()))

    for annotation in item.get("annotations",()):
        allTags.update(annotation.get("tags",()))

    return allTags

def AllTagsOrdered(item: dict) -> list:
    """Return the set of all tags in item, which is either an excerpt or an annotation."""
    allTags = list(item["tags"])

    for annotation in item.get("annotations",()):
        Utils.ExtendUnique(allTags,annotation.get("tags",()))

    return allTags

def AllTeachers(item: dict) -> set:
    """Return the set of all teachers in item, which is either an excerpt or an annotation."""
    allTeachers = set(item.get("teachers",()))

    for annotation in item.get("annotations",()):
        allTeachers.update(annotation.get("teachers",()))

    return allTeachers


class RegexpFilter(Filter):
    """A filter which passes items which have a 'blob' key matching a given regexp."""

    def __init__(self,regexp:str) -> None:
        super().__init__()
        self.regexp = regexp
    
    def Match(self, item: dict) -> bool:
        Database.LoadBlobs()
        for i in AllItems(item):
            if re.search(self.regexp,i.get("blob","")):
                return not self.negate
        
        return self.negate

    def Query(self,kind: QueryType = QueryType.READABLE) -> str:
        return f"`{self.regexp}`" 

class QueryChip(NamedTuple):
    """Information about a single query filter chip"""
    name: str               # The name of the filter chip
    query: str              # The query itself
    icon: str = ""          # The icon name passed to Build.HtmlIcon
    flags: str = ""         # Search chip flags

    def __str__(self):
        return "_".join((self.icon,self.name,self.flags,self.query))

    @staticmethod
    def FromEncodedUrl(urlQuery: str) -> QueryChip:
        icon,name,flags,query = urlQuery.split("_",maxsplit=4)
        return QueryChip(name,query,icon,flags)

def EncodeSearchQuery(query: str) -> str:
    """Encode special URL characters (?=#&:) as other characters to make URL decoding more robust."""

    charsToEncode = "?=#&:/%"
    encoding = {charsToEncode[n]:chr(0xA4 + n) for n in range(len(charsToEncode))}
    return re.sub(f"[{charsToEncode}]",lambda m:encoding[m[0]],query)

@dataclass
class SearchQuery():
    """Information about a search query. Passed to ."""
    query:str = ""
    searchType:str = "x"
    strictSearch:bool|None = None
    featuredFirst:bool|None = None
    relevantFirst:bool|None = None
    filters:list[QueryChip] = ()
    filtersStrict:bool = False

    def SearchPageLink(self) -> str:
        """Return the link to the search page corresponding to this query."""

        if not isinstance(self.filters,list):
            self.filters = list(self.filters)

        queryDict = {"search":self.searchType, "q": self.query}

        def AddParam(name: str,value: bool|None):
            if value is not None:
                queryDict[name] = "1" if value else "0"
        
        AddParam("featured",self.featuredFirst)
        AddParam("relevant",self.relevantFirst)
        AddParam("strict",self.strictSearch)

        for n,query in enumerate(self.filters,start = 1):
            queryDict[f"filter{n}"] = EncodeSearchQuery(str(query))
    
        queryDict["q"] = EncodeSearchQuery(queryDict["q"].strip())
        htmlQuery = urllib.parse.urlencode(queryDict,doseq=True,quote_via=urllib.parse.quote)
        return f"../search/Text-search.html?{htmlQuery}"
        