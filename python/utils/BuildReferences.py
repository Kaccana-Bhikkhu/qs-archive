"""Functions that build pages/texts and pages/references.
These could logically be included within Build.py, but this file is already unwieldy due to length."""

from collections.abc import Iterable, Iterator, Hashable
from collections import defaultdict
from typing import NamedTuple, Optional, TypedDict, Literal
from dataclasses import dataclass
from itertools import chain, groupby
from airium import Airium
from enum import Enum
import re, json
import bisect, itertools
from decimal import Decimal
import Html2 as Html
import Suttaplex
import Utils
import Database
import Render
import Build
import Link
import Alert
import Filter
import SetupSearch
from functools import lru_cache

gOptions = None
gDatabase:dict[str] = {} # These will be set later by QSarchive.py
gDhammapada:dict[int:str] = None # Loaded later on

class ReferenceItem(TypedDict):
    """Stores the link to a single refernce."""
    link: str       # Link to the reference, e.g. books/AA.html
    count: int      # The number of excerpts

class ReferenceLinkDatabase(TypedDict):
    """Stores links to reference pages. All dictionary values are filenames relative to
    pages/, e.g. books/being-dharma.html."""
    category:dict[str,ReferenceItem]  # Keys 'Sutta', 'Vinaya', 'Commentary', and 'Modern'
    text: dict[str,ReferenceItem]     # Keys of the form 'SN 12.15'
    author: dict[str,ReferenceItem]   # Keys given by teacher code, e.g. 'AP'
    book: dict[str,ReferenceItem]     # Keys match those in gDatabase["reference"],
                                      # e.g. 'being dharma'

"""
We only know where to link a reference to after BuildReferences has run.
However, we need to know reference links in the Render module.
Thus we use two different dictionaries to track references.
"""
gSavedReferences: ReferenceLinkDatabase = None  # References read from disk
gNewReferences: ReferenceLinkDatabase = None    # References we are in the process of building
gReferencesChanged: bool = False                # Have the references been changed?
                                                # If so, we should run Render again before uploading.

def ReadReferenceDatabase() -> None:
    """Read pages/assets/ReferenceDatabase.json"""
    global gSavedReferences
    if gSavedReferences:
        return
    try:
        with open(Utils.PosixJoin(gOptions.pagesDir,"assets/ReferenceDatabase.json"), 'r', encoding='utf-8') as file:
            gSavedReferences = json.load(file)
    except OSError as error:
        Alert.error(error, "When reading pages/assets/ReferenceDatabase.json. Will use a blank database.")
        gSavedReferences = ReferenceLinkDatabase(text={},author={},book={})

def CompareDicts(oldDict:dict[str,str],newDict:dict[str,str],name: str) -> bool:
    """Print messages comparing oldDict and newDict.
    Return True if the dicts are identical."""

    oldKeys = set(oldDict)
    newKeys = set(newDict)
    
    removed = len(oldKeys - newKeys)
    added = len(newKeys - oldKeys)
    sharedKeys = oldKeys & newKeys
    changed = sum(1 for key in sharedKeys if oldDict[key] != newDict[key])

    if removed or added or changed:
        Alert.info(f"Changes to {name}: {removed} removed, {added} added, {changed} changed.")
        return False
    else:
        return True

def WriteReferenceDatabase() -> bool:
    """Write pages/assets/ReferenceDatabase.json if needed.
    Return True if changes were made."""
    global gSavedReferences, gReferencesChanged
    ReadReferenceDatabase()
    if not gNewReferences:
        gReferencesChanged = False
        return False
    
    changed = False
    for kind in ["text","author","book"]:
        if not CompareDicts(gSavedReferences[kind],gNewReferences[kind],f"{kind} reference database"):
            changed = True
    if not changed:
        gReferencesChanged = False
        return False
    
    with open(Utils.PosixJoin(gOptions.pagesDir,"assets/ReferenceDatabase.json"), 'w', encoding='utf-8') as file:
        json.dump(gNewReferences, file, ensure_ascii=False, indent=2)
    
    gSavedReferences = gNewReferences
    gReferencesChanged = True
    return True

def ReferenceLink(kind: Literal["text","author","book"],key: str) -> str:
    """Return the link for a given reference. Return '' if none.
    kind:       The refrence kind.
    key:        The reference's key."""

    if not gSavedReferences:
        ReadReferenceDatabase()
    ref = gSavedReferences[kind].get(key,"")
    if ref:
        return "../" + ref["link"]
    else:
        return ""

@lru_cache(maxsize=None)
def TextSortOrder() -> dict[str,int]:
    """Return the sort order of the texts."""
    return {text:n for n,text in enumerate(gDatabase["text"])}

@lru_cache(maxsize=None)
def TextGroupSet(which: str) -> set[str]:
    """Return a set of the texts in this group."""
    return set(gDatabase["textGroup"][which])

@lru_cache(maxsize=None)
def UIDGroupSet(which: str) -> set[str]:
    """Return a set of the uids in this group."""
    return set(t.lower() for t in TextGroupSet(which))

def SCToExpress(scLink: str) -> str:
    """Convert a link from SuttaCentral to SuttaCentral Express."""

    return scLink.replace("//suttacentral.net/","//suttacentral.express/")

class TextReference(NamedTuple):
    text: str           # The name of the text, e.g. 'Dhp'
    n0: int = 0         # The three possible index numbers; 0 means an index is omitted
    n1: int = 0
    n2: int = 0

    @staticmethod
    def FromString(reference: str,preferVagga = False) -> "TextReference":
        """Create this object from a sutta reference string.
        preferSection means that Snp 4 refers to the fourth vagga rather than the fourth verse"""
        suttaMatch = r"(\w+)\s*([0-9]+)?(?:[.:]([0-9]+))?(?:[.:]([0-9]+))?(?:\{([a-z]+)\})?"
        """ Sutta reference pattern: uid [n0[.n1[.n2]]]
            Matching groups:
            1: uid: SuttaCentral text uid
            2-4: n0-n2: section numbers
            5: translator"""
        matchObject = re.match(suttaMatch,reference)
        numbers = [int(n) for n in (matchObject[2],matchObject[3],matchObject[4]) if n]
        text = "Kd" if matchObject[1] == "Mv" else matchObject[1] # Mv is equivalent to Kd

        if text not in gDatabase["text"]:
            raise ValueError(f"'{text}' is not an abbreviated text name.")

        # For texts referenced by PTS verse, convert verse numbers to sections
        if len(numbers) == 1 and text in TextGroupSet("ptsVerses") and text in TextGroupSet("doubleRef") and matchObject[5] != "section" and not preferVagga:
            pageUid = Render.SCIndex(text.lower(),numbers[0]).uid
            newNumbers = re.search("[0-9.]+",pageUid)[0]
            if newNumbers:
                newNumbers = newNumbers.split(".")
                numbers = (newNumbers + [numbers[0]])[0:3]
                numbers = [int(n) for n in numbers]

        return TextReference(text,*numbers)

    def TextLevel(self) -> int:
        """Return the number of numbers it takes to specify a specific sutta."""
        return 1 if self.text in TextGroupSet("singleRef") else 2 if self.text in TextGroupSet("doubleRef") else 0

    def Truncate(self,level:int) -> "TextReference":
        """Replace all elements with index >= level with 0 or ''."""
        if all(not self[n] for n in range(level,4)):
            return self # Return self if nothing changes
        keep = self[0:level]
        return TextReference(*keep,*[0 if type(self[index]) == int else "" for index in range(level,len(self))])

    def Numbers(self,minLength:int = 0) -> tuple[int,int,int]:
        """Return a tuple of the reference numbers.
        If minLevel is specified, append zeros as needed to reach this length."""
        returnValue = tuple(int(n) for n in self[1:] if n)
        if minLength:
            returnValue += (minLength - len(returnValue))* (0,)
        return returnValue

    def SortKey(self) -> tuple:
        """Return a tuple to sort these texts by."""
        return (TextSortOrder()[self.text],) + self.Numbers()

    def IsCommentary(self) -> bool:
        return False
    
    def IsSubreference(self) -> bool:
        """Return true if the reference specifies a subsection within a sutta."""
        return self[self.TextLevel() + 1] != 0
    
    def HasTableOfContents(self) -> bool:
        """Return true gDatabase has a TOC for this text."""
        return False

    def TextName(self) -> str:
        """Returns the name of the text, discarding verse numbers, e.g. SN 1.12."""
        return str(self.Truncate(self.TextLevel() + 1))

    def SectionStartPage(self) -> int|Decimal|None:
        """Return the first page/verse of the section this reference is in.
        Return None if there is no table of contents."""

        if not self.text:
            return None
        suttaName = self.TextName()
        if suttaName not in gDatabase["textSection"]:
            return None

        textLevel = self.TextLevel()
        verseNumber = Database.VerseNumber(self[textLevel + 1:])
        subVerseIncrement = Decimal("0.001")
        tableOfContents = gDatabase["textSection"][suttaName]
        testVerse = verseNumber
        while testVerse > 0 and testVerse not in tableOfContents:
            if testVerse != int(testVerse):
                testVerse -= subVerseIncrement
            else:
                testVerse -= 1
        return max(0,testVerse)

    def SectionReference(self,verseNumber: int|Decimal) -> str:
        """Return the abbreviated name of the section this reference belongs to, e.g. MN 2.4"""
        verseText = re.sub(r"\.0+",".",str(verseNumber))
        return f"{self.TextName()}.{verseText}"


    def __str__(self) -> str:
        return f"{self.text} {'.'.join(map(str,self.Numbers()))}".strip()
    
    def SearchQuery(self) -> str:
        "Return text to render into a search query for this reference."
        if self.n0:
            return f'"${self.TextName().replace(" ","")}"' # Quote so that 'SN2' doesn't also match 'SN22'
        else:
            if self.text == "SN":
                return "&($SN !$Snp)" # Explicitly exclude Snp which would otherwise match
            else:
                return f'${self.TextName().replace(" ","")}'

    def Blob(self) -> str:
        "Return a search blob representing this reference."
        return f'{self.TextName().lower().replace(" ","")}' 

    def BlobJoinChar(self) -> str:
        return "$"

    def BaseUid(self) -> str:
        if self.text == "Kd":
            return "pli-tv-kd"
        elif self.text.startswith("Bu"):
            return f"pli-tv-bu-vb-{self.text[2:4].lower()}"
        elif self.text.startswith("Bi"):
            return f"pli-tv-bi-vb-{self.text[2:4].lower()}"
        else:
            return self.text.lower()
    
    def Uid(self) -> str:
        """Return a good guess for the SuttaCentral uid"""
        return f"{self.BaseUid()}{'.'.join(map(str,self.Numbers()))}"

    def Kind(self) -> str:
        """Returns the kind in the ReferenceLinkDatabase."""
        return "text"
    
    def Key(self) -> str:
        """Returns the key in the ReferenceLinkDatabase."""
        return str(self)

    def SuttaCentralLink(self,translator:str = "") -> str:
        """Return the SuttaCentral link for this text."""
        if self.n0 == 0:
            if self.text:
                return gDatabase["text"][self.text].get("wholeTextLink") or f"https://suttacentral.net/{self.BaseUid()}"
            else:
                return ""
        mockMatch = [str(self),self.text] + [str(n) if n else "" for n in self[1:4]] + [translator]
            # ApplySuttaMatchRules usually takes a match, but anything with indices will do.
        return Render.ApplySuttaMatchRules(mockMatch)
    
    def ReadingFaithfullyLink(self) -> str:
        """Return the ReadingFaithfully link for this text."""
        if self.text not in TextGroupSet("readFaith"):
            return ""
        query = self.text + ".".join(str(n) for n in self.Numbers())
        return f"https://sutta.readingfaithfully.org/?q={query}"

    def LinkIcons(self) -> list[str]:
        """Returns a list of html icons linking to this text."""
        returnValue = []
        translator = ""
        if self.text in TextGroupSet("namedVaggas") and not self.n1:
            translator = "section" # Single-number references refer to sections, not verses.
        scLink = self.SuttaCentralLink(translator=translator)
        if scLink:
            returnValue.append(Html.Tag("a",{"href":scLink,"title":"Read on SuttaCentral","target":"_blank"})
                        (Html.Icon("SuttaCentral.png","small-icon")))
            expressLink = SCToExpress(scLink)
            if expressLink != scLink:
                returnValue.append(Html.Tag("a",{"href":expressLink,"title":"Lightweight suttacentral.express","class":"express","target":"_blank"})
                                   (Html.Icon("SuttaCentralExpress.png","small-icon")))
        rfLink = self.ReadingFaithfullyLink()
        if rfLink:
            returnValue.append(Html.Tag("a",{"href":rfLink,"title":"Browse more translations online","target":"_blank"})
                        (Html.Icon("ReadingFaithfully.png","small-icon")))
        return returnValue


    def FullName(self) -> str:
        """Return the full text name of this reference."""
        numbers = self.Numbers()
        fullName = gDatabase["text"][self.text]["name"]
        return f"{fullName} {'.'.join(map(str,numbers))}"
    
    def FullPageHeader(self,minLevel:int,allRefs: list["LinkedReference"]) -> str:
        """Returns an html string like 'Sutta / MN / MN 10' that goes at the top of reference pages.
        level specifies the text level; SN 2.4 is level 3"""

        if not self.text:
            return ""
        referenceCount = TotalItems(allRefs)
        numbers = self.Numbers(minLength=minLevel - 1)
        pageInfo = [ReferencePageInfo(self,level) for level in range(0,len(numbers) + 2)]
        bits = [info.title for info in pageInfo[0:2]]
        bits.extend(str(self.Truncate(level)) + ": " + 
                    Suttaplex.Title(self.Truncate(level).Uid(),translated=False) for level in range(2,len(numbers) + 2))
        for minLevel in range(len(numbers) + 1):
            bits[minLevel] = Html.Tag("a",{"href":f"../{pageInfo[minLevel].file}"})(bits[minLevel])
        
        header = " / ".join(bits)
        if referenceCount:
            header += f" ({referenceCount})"

        if not self.n0 and gDatabase["text"][self.text].get("textNote"):
            header += f"\n{Html.Tag("p")(gDatabase["text"][self.text].get("textNote"))}\n"
        else:
            header += "\n<br/\n><br/>\n"

        filter = Filter.TextFilter(self.Truncate(minLevel + 1))
        header += f"{Build.SearchWithin(bits[-1],filter)}"

        return header
    
    def Citation(self) -> str:
        """Returns the citation information string for this page."""
        return ""
    
    def Keywords(self) -> list[str]:
        """Returns the a list of keywords for this page."""
        return []

class ConsecutiveTexts(TextReference):
    """A reference to a consecutive group of texts, e.g. SN 12.72-81."""

    @staticmethod
    def FromReference(reference: TextReference) -> Optional["ConsecutiveTexts"]:
        """Returns the group that reference belongs to; returns None if the sutta is not grouped."""
        if not isinstance(reference,TextReference) or reference.text not in ("SN","AN"):
            return None
        groupUid = Suttaplex.InterpolatedSuttaDict(reference.BaseUid()).get(reference.Uid(),"")
        if groupUid:
            startingNumber = int(re.search(r"([0-9]+)-[0-9]+$",groupUid)[1])
            numbers = list(reference.Numbers())
            numbers[-1] = startingNumber
            return ConsecutiveTexts(reference.text,*numbers)
        else:
            return None

    def Uid(self) -> str:
        """Return the SuttaCentral uid"""
        return Suttaplex.InterpolatedSuttaDict(self.BaseUid()).get(super().Uid())

    def RangeEnd(self) -> int:
        """Return the end of the range, eg. 81 for SN 12.72-81."""
        uid = self.Uid()
        m = re.search(r"[0-9]+$",uid)
        return int(m[0])

    def __str__(self) -> str:
        return f"{super().__str__()}-{self.RangeEnd()}"
    
    def FullName(self) -> str:
        return f"{super().FullName()}-{self.RangeEnd()}"


@lru_cache(maxsize=None)
def AlphabetizedTeachers() -> dict[str,tuple[int,str]]:
    """Return a dict of alphabetized teachers.
    keys: teacher code
    values: the tuple (sort order, alphabetized name)"""

    rawAlphabetized = Build.AlphabetizedTeachers(gDatabase["teacher"].values())
    return {t["teacher"]:(n,alphaName) for n,(alphaName,t) in enumerate(rawAlphabetized)}


class BookReference(NamedTuple):
    author: str                  # Teacher code; e.g. 'AP
    abbreviation: str = ""       # Title abbreviation; e.g. 'bmc 1'
    page: int = 0                # Page number; 0 means the whole book   

    @staticmethod
    def FromString(reference: str) -> "BookReference":
        """Create this object from a string of form 'Title|page'."""
        parts = reference.split("|")
        abbreviation = parts[0].lower()
        if abbreviation not in gDatabase["reference"]:
            raise ValueError(f"Cannot find book '{abbreviation}'.")
        author = gDatabase["reference"][abbreviation]["author"]
        if author:
            author = author[0]
        else:
            author = "various"
        page = int(parts[1]) if len(parts) > 1 else 0
        return BookReference(author,abbreviation,page)
    
    def MultipleAuthors(self) -> list["BookReference"]:
        """Return a list of references specifying each author separately."""
        returnValue = [self]
        if not self.abbreviation:
            return returnValue
        for otherAuthor in gDatabase["reference"][self.abbreviation]["author"][1:]:
            returnValue.append(self._replace(author = otherAuthor))
        return returnValue
    
    def FirstAuthor(self) -> "BookReference":
        """Return this reference substituting the first author of the book."""
        if not self.abbreviation or len(gDatabase["reference"][self.abbreviation]["author"]) <= 1:
            return self
        return self._replace(author = gDatabase["reference"][self.abbreviation]["author"][0])

    def Truncate(self,level:int) -> "BookReference":
        """Replace all elements with index >= level with 0 or ''."""
        keep = self[0:level]
        return BookReference(*keep,*[0 if type(self[index]) == int else "" for index in range(level,len(self))])

    def Numbers(self) -> tuple[int,int,int]:
        """Return a tuple of the reference numbers"""
        if self.page:
            return (self.page,)
        else:
            return ()

    def SortKey(self) -> tuple:
        """Return a tuple to sort these texts by."""
        sortTitle = gDatabase["reference"][self.abbreviation]["title"].strip('_“')
        year = gDatabase["reference"][self.abbreviation]["year"]
        try:
            year = int(year)
        except ValueError:
            year = 9999
        if self.IsCommentary(): # Sort commentarial texts only by year
            return (year,year,sortTitle,self.page)
        if self.author:
            return (AlphabetizedTeachers()[self.author][0],year,sortTitle,self.page)
        else:
            return (9999,year,sortTitle,self.page)

    def IsCommentary(self) -> bool|None:
        """Return True if this reference refers to a commentarial work."""
        if self.abbreviation:
            return gDatabase["reference"][self.abbreviation]["commentary"]
        else:
            return None

    def IsSubreference(self) -> bool:
        """Return true if the reference specifies a page number."""
        return self.page != 0
    
    def HasTableOfContents(self) -> bool:
        """Return true if this book has a table of contents in gDatabase."""
        return self.abbreviation in gDatabase["bookSection"]

    def SectionStartPage(self) -> int|None:
        """Return the first page/verse of the section this reference is in.
        Return None if there is no table of contents."""

        if not self.abbreviation or self.abbreviation not in gDatabase["bookSection"]:
            return None
        if self.page <= 0:
            return 0
        tableOfContents = gDatabase["bookSection"][self.abbreviation]
        for testPage in reversed(range(self.page + 1)):
            if testPage in tableOfContents:
                return testPage
        return 0

    def SectionReference(self,verseNumber: int) -> str:
        """Refer to book sections with a simple page number."""
        return f"Page {verseNumber}"

    def __str__(self) -> str:
        bits = [self.author]
        if self.abbreviation:
            bits.append(self.abbreviation)
            if self.page:
                bits.append(f"p. {self.page}")
        return ", ".join(bits)
    
    def TextTitle(self) -> str:
        """Return the book title without markdown formatting."""
        markdown = gDatabase["reference"][self.abbreviation]["title"]
        markdown = re.sub(r"\[([^]]*)\]\([^)]*\)",r"\1",markdown) # Extract text from Markdown hyperlinks
        html,_ = Render.MarkdownFormat(markdown,self)
        html = html.replace("&amp;","and")
        return Utils.RemoveHtmlTags(html,removeSpecialChars=True)

    def SearchQuery(self) -> str:
        return f"%{Utils.slugify(self.TextTitle())}%"

    def Blob(self) -> str:
        return Utils.slugify(self.TextTitle())
    
    def BlobJoinChar(self) -> str:
        return "%"
    
    def FullName(self,showAuthors = False,showYear = True) -> str:
        """Return the full text name of this reference."""
        if self.author and not self.abbreviation:
            return AlphabetizedTeachers()[self.author][1]
        if self.abbreviation:
            book = gDatabase["reference"][self.abbreviation]
            bits = [Utils.CapitalizeFirst(book["title"])]
            if showAuthors and book["author"] and book["attribution"]:
                bits.append(book["attribution"])
            if showYear and book["year"] and not self.IsCommentary():
                bits.append(f"({book['year']})")
            if self.page:
                bits.append(f"p. {self.page}")
            markdown = " ".join(bits)
            markdown = re.sub(r"\[([^]]*)\]\([^)]*\)",r"\1",markdown) # Extract text from Markdown hyperlinks
            text,_ = Render.MarkdownFormat(markdown,book)
            return text
        else:
            return ""

    def Kind(self) -> str:
        """Returns the kind in the ReferenceLinkDatabase."""
        return "book" if self.abbreviation else "author"
    
    def Key(self) -> str:
        """Returns the key in the ReferenceLinkDatabase."""
        return self.abbreviation or self.author

    def FullPageHeader(self,minLevel:int,allRefs: list["LinkedReference"]) -> str:
        """Return an html string like 'Modern / Ajahn Pasanno / The Island'"""
        firstAuthor = self.FirstAuthor()
        bits = []
        pageInfo = None
        referenceCount = TotalItems(allRefs)
        for level in range(3):
            if level >= 1 and not firstAuthor[level - 1]:
                break
            if firstAuthor.IsCommentary() and level == 1:
                continue # Skip the author name for commentarial works
            if pageInfo:
                bits[-1] = Html.Tag("a",{"href":"../" + pageInfo.file})(bits[-1])
            pageInfo = ReferencePageInfo(firstAuthor,level)
            bits.append(pageInfo.title)
        
        header = " / ".join(bits)
        header = re.sub(r" \([0-9]+\)","",header) # Remove any trailing parenthetical date
        if referenceCount:
            header += f" ({referenceCount})"
        if self.abbreviation:
            header = Html.EncloseSecondColumnPhoto(header,Utils.PosixJoin("books",Utils.slugify(self.abbreviation) + ".jpg"),imgClass="square-corners")
        elif self.author:
            if Database.TeacherConsent(self.author,"photo"):
                fullName = gDatabase["teacher"][self.author]["fullName"]
                header = Html.EncloseSecondColumnPhoto(header,Utils.PosixJoin("tags",Utils.slugify(fullName) + ".jpg"))

        isCommentary = set(r.reference.IsCommentary() for r in allRefs)
        isCommentary = next(iter(isCommentary)) if len(isCommentary) == 1 else None
        filter = Filter.BookFilter(self.Truncate(minLevel + 1),isCommentary=isCommentary)
        header += f"\n<br/\n><br/>\n{Build.SearchWithin(bits[-1],filter)}"
        
        return header
    
    def Citation(self) -> str:
        """Returns the citation information string for this page."""
        return ""
    
    def Keywords(self) -> list[str]:
        """Returns the a list of keywords for this page."""
        return []

    def LinkIcons(self) -> list[str]:
        """Returns a list of html icons linking to this text."""
        if not self.abbreviation:
            return []
        returnValue = []
        info = gDatabase["reference"][self.abbreviation]
        
        # If the filename links to a local page, add a "more information" link.
        if info["filename"].startswith("../"):
            link = info["filename"].replace(Utils.PosixJoin("../",gOptions.pagesDir),"../")
            return [Html.Tag("a",{"href":link,"style":"font-size:65%;"})("more information...")]

        if info["filename"]:
            fileLink = Link.URL(info,directoryDepth=2)
            suffix = info["filename"].split(".")[-1].lower()
            kind = ""
            if suffix == "pdf":
                kind = "pdf"
            elif suffix in ("html","htm"):
                kind = "html"
            fileLink = Render.ProcessLocalReference(fileLink)
            if fileLink and suffix and kind:
                returnValue.append(Html.Tag("a",{"href":fileLink,"title":f"Read {kind}","target":"_blank"})
                            (Html.Icon(f"file-{kind}.png","small-icon")))
        otherLink = info["otherUrl"]
        if otherLink:
            returnValue.append(Html.Tag("a",{"href":otherLink,"title":"Browse other formats","target":"_blank"})
                        (Html.Icon("file-other.png","small-icon")))
        return returnValue
        
Reference = TextReference | BookReference

def RegisterReference(reference: Reference|str,link: str,count: int) -> None:
    """Register link as a reference page.
    reference:  The reference to register (or a string reference name)
    link:       The link (possibly including a bookmark) relative to pages/
    count:      The number of excerpts referenced"""

    global gNewReferences
    if gNewReferences is None:
        gNewReferences = ReferenceLinkDatabase(category={},text={},author={},book={})

    if isinstance(reference,Reference):
        key = reference.Key()
        kind = reference.Kind()
    else:
        key = reference
        kind = "category"

    if key:
        gNewReferences[kind][key] = ReferenceItem(link=link,count=count)

@dataclass
class LinkedReference():
    reference: Reference            # The refererence itself
    items: list[dict[str]]          # A list of events and excerpts that reference it

def TotalItems(references: Iterable[LinkedReference]) -> int:
    """Return the nubmer of unique items in references."""
    allReferences = list(itertools.chain.from_iterable(group.items for group in references))
    return len(set(id(ref) for ref in allReferences))

def CountVerseReferences(references: Iterable[LinkedReference],textLevel: int) -> int:
    """Return the number of excerpts in references which specify a specific page or verse."""
    return sum(len(group.items) for group in references if group.reference[textLevel])

def UniqueVerseReferences(references: Iterable[LinkedReference],textLevel: int) -> int:
    """Return the number of excerpts in references which specify a specific page or verse."""
    uniqueRefs = {group.reference[textLevel] for group in references}
    uniqueRefs.discard(0)
    return len(uniqueRefs)

def GroupByBook(references: Iterable[Reference]) -> Iterable[list[LinkedReference]]:
    """Group references by sutta or book and yield a list of each group."""

    for key,group1 in groupby(references,key = lambda ref:ref[0:2]):
        group1 = list(group1)
        if isinstance(group1[0],TextReference) and group1[0].text in TextGroupSet("doubleRef"):
            for key,group2 in groupby(group1,key = lambda ref:ref[0:3]):
                yield list(group2)
        else:
            yield group1

def CollateReferences(referenceKind: str) -> list[LinkedReference]:
    """Read the references stored in gDatabase and return a sorted list of LinkedReference objects.
    referenceKind is either 'texts' or 'books'."""

    referenceDict:dict[Reference,list[dict[str]]] = defaultdict(list)
    referenceClass = TextReference if referenceKind == "texts" else BookReference

    for event in gDatabase["event"].values():
        references = [referenceClass.FromString(ref) for ref in event.get(referenceKind,())]
        if not references:
            continue
        references.sort(key = lambda r:r.SortKey())
        for group in GroupByBook(references):
            if isinstance(group[0],TextReference):
                referenceDict[group[0]].append(event) # Append only the first reference to an event.
            else:
                for authorRef in group[0].MultipleAuthors():
                    referenceDict[authorRef].append(event)
    
    def AppendMultipleBookAuthors(reference: Reference,excerpt: dict) -> None:
        """Add reference multiple times if it's a book with multiple authors."""
        if isinstance(reference,TextReference):
            referenceDict[reference].append(excerpt)
        else:
            for authorRef in reference.MultipleAuthors():
                referenceDict[authorRef].append(excerpt)

    for excerpt in Database.RemoveFragments(gDatabase["excerpts"]):
        referenceStrings = set()
        for item in Filter.AllItems(excerpt):
            referenceStrings.update(item.get(referenceKind) or [])

        references:list[Reference] = [referenceClass.FromString(ref) for ref in referenceStrings]
        if not references:
            continue
        references.sort(key=referenceClass.SortKey)
        for group in GroupByBook(references):
            if len(group) > 1 and not group[0].IsSubreference():
                del group[0] # Don't list a reference to the whole if the excerpt also specifies a page/verse number
            if group[0].HasTableOfContents():
                # Excerpts can be listed more than once in references with TOCs
                startPages = [ref.SectionStartPage() for ref in group]
                lastStartPage = None
                for startPage,reference in zip(startPages,group):
                    if startPage != lastStartPage:
                        AppendMultipleBookAuthors(reference,excerpt)
                        startPage = lastStartPage
            else: # Otherwise list the excerpt by the lowest page nuber (if any)
                AppendMultipleBookAuthors(group[0],excerpt)
                

    collated:list[LinkedReference] = []
    for ref,items in referenceDict.items():
        collated.append(LinkedReference(ref,items))

    collated.sort(key = lambda r:r.reference.SortKey())
    return collated

def WriteReferences(references:list[LinkedReference],filename:str) -> None:
    """Write a list of these references for debugging purposes."""
    with open(filename,"w",encoding='utf8') as file:
        for ref in references:
            print(ref.reference,file=file)
            for item in ref.items:
                print("   ",Database.ItemRepr(item),file=file)


def TopLevelHeader(pageInfo: Html.PageInfo,refs: list[LinkedReference]) -> str:
    """Return html strings for the headers of the top level pages: Sutta, Vinaya, Commentary, and Modern."""

    referenceCount = TotalItems(refs)
    RegisterReference(pageInfo.title,pageInfo.file,referenceCount)
    firstLine = pageInfo.title + f" ({referenceCount})"

    firstRef = refs[0].reference
    if isinstance(firstRef,TextReference):
        vinayaQuery = '|($Bu $Bi $Kd $Pvr)' # This query matches any Vinaya text
        if firstRef.text in TextGroupSet("vinaya"):
            query = vinayaQuery
        else:
            query = f'~($ !{vinayaQuery})'
    else:
        queries = [BookReference("x",r).SearchQuery() for r in gDatabase["reference"] if gDatabase["reference"][r]["commentary"]]
        commentaryQuery = f"|({' '.join(queries)})"
        if firstRef.IsCommentary():
            query = commentaryQuery
        else:
            query = f'~(`%[a-z]` !{commentaryQuery})'

    return firstLine + f"\n<br/\n><br/>\n{Build.SearchWithin(pageInfo.title,query)}" + "\n<hr>"

class ReferencePageMaker:
    """A class to create html pages from lists of LinkedReference.
    Can be used in two ways:
    1) Whole page mode - Call __init__ with a list of references and call FinishPage to return a PageDesc object.
    2) Subpage mode - Call __init__without references, then call AppendReferences and YieldHtml repeatedly to produce subpage content."""

    wholePage: bool = False             # Are we rendering a whole page?
    level: int                          # The reference level we are working at
    references: list[LinkedReference]   # The list of references to render
    page: Html.PageDesc                 # The page we have rendered so far

    def __init__(self,level: int,references: list[LinkedReference] = None):
        self.level = level
        self.page = Html.PageDesc()
        if references:
            self.references = references
            self.wholePage = True
            firstReference = references[0].reference
            self.SetPageInfo(firstReference)
            self.page.AppendContent(self.HeaderHtml())
            self.page.AppendContent("book-open" if isinstance(firstReference,BookReference) else "DhammaWheel.png"
                                    ,section="titleIcon")
            
            truncated = firstReference.Truncate(self.level)
            icons = truncated.LinkIcons()
            if icons:
                self.page.AppendContent("&emsp;" + "&ensp;".join(icons),section="rightTitleIcon")
            self.page.AppendContent(truncated.Citation(),section="citationTitle")
            self.page.keywords = truncated.Keywords()
        else:
            self.references = []

    def SetPageInfo(self,fromReference: Reference) -> None:
        """Set the page information for this object; usually fromReference is the first reference in the list.
        Calls the general dispatch function below."""
        self.page.info = ReferencePageInfo(fromReference,self.level)

    def HeaderHtml(self,level = None) -> str:
        """Returns html that goes a the top of the page in whole page mode."""
        if level is None:
            level = self.level
        if level > 0:
            reference = self.references[0].reference.Truncate(level)
            return reference.FullPageHeader(level,self.references) + "\n<hr>"
        else:
            return TopLevelHeader(self.page.info,self.references)
    
    def FooterHtml(self) -> str:
        """Returns html that goes a the bottom of the page in whole page mode."""
        return ""

    def RenderAndYieldSubpages(self) -> Iterator[Html.PageDesc]:
        """Append the html description of self.references to the page under construction.
        Yield PageDesc objects describing any subpages created in the process.
        Then clear the reference list and page to start anew."""
        self.references = [] # Base class implementation simply clears the reference list
        return ()
    
    def FinishPage(self) -> Html.PageDesc:
        """Return the page generated so far and clear the page for future use."""
        self.page.AppendContent(self.FooterHtml())
        returnValue = self.page
        self.page = Html.PageDesc(self.page.info)
        return returnValue

    def AllPages(self) -> Iterator[Html.PageDesc]:
        """Yield all pages and subpages."""
        yield from self.RenderAndYieldSubpages()
        yield self.FinishPage()
    
    def AppendReferences(self,references: Iterable[LinkedReference]) -> None:
        """Append these references to the list waiting to be rendered."""
        if not self.references:
            self.SetPageInfo(references[0].reference)
        self.references.extend(references)

    def YieldHtml(self) -> str:
        """Return the html generated so far and clear the in-progress page."""
        html = str(self.page)
        self.page = Html.PageDesc(self.page.info)
        return html

class YieldSubpages(ReferencePageMaker):
    """Generate no body html, but link to the page indicated by the references.
    Should be used only in subpage mode."""

    def __init__(self, level):
        super().__init__(level)
    
    def RenderAndYieldSubpages(self):
        pageGenerator = ReferencePageDispatch(self.references,self.level + 1)
        yield from pageGenerator.AllPages()
        yield from super().RenderAndYieldSubpages()

def BoldfaceTextReferences(html: str,text: TextReference) -> str:
    """Return html with each reference to text in boldface."""

    if isinstance(text,TextReference):
        textDB = gDatabase["text"]
        if text.text == "Kd":
            textName = f'({textDB["Kd"]["name"]}|{textDB["Mv"]["name"]})' # Kd also matches Mv
        else:
            textName = textDB[text.text]["name"] if textDB[text.text]["citeFullName"] else text.text
        
        numbers = text.Numbers()
        if numbers:
            nonOptional = "[.:]".join(str(n) for n in numbers)
        else:
            nonOptional = "[0-9]+"
        optional = (3 - min(len(numbers),1)) * "(?:[.:][0-9]+)?"
        fullRegex = r"\b" + textName + r"\s+" + f"{nonOptional}(?![0-9]){optional}(?:-[0-9]+)?"

        return Html.BoldfaceMatches(html,fullRegex)
    else:
        return html

class ExcerptListPage(ReferencePageMaker):
    """Generate a page containing the list of specified excerpts."""

    def RegisterReference(self) -> None:
        """Register this list in the reference database."""

        truncated = self.references[0].reference.Truncate(self.level)
        # Don't register references of the form Snp 4.0; the link should go to Snp 4
        if self.level > 1 and truncated[self.level - 1] != 0:
            RegisterReference(truncated,self.page.info.file,TotalItems(self.references))

    def RenderAndYieldSubpages(self) -> Iterator[Html.PageDesc]:
        a = Airium()
        formatter = Build.Formatter()
        formatter.SetHeaderlessFormat()
        firstLoop = True
        truncated = self.references[0].reference.Truncate(self.level)
        for reference in self.references:
            events,excerpts = Utils.Partition(reference.items,lambda item: "endDate" in item)
            for event in events:
                if not firstLoop:
                    a.hr()
                firstLoop = False
                a(Build.EventDescription(event,showMonth=True,excerptCount=False).replace("<p>","<p><b>Event</b>: "))
            if excerpts:
                if not firstLoop:
                    a.hr()
                firstLoop = False
                a(BoldfaceTextReferences(formatter.HtmlExcerptList(excerpts),truncated))

        self.RegisterReference()
        self.page.AppendContent(str(a))
        yield from super().RenderAndYieldSubpages()


class ExcerptsGroupedBySection(ExcerptListPage):
    """Generate a page containing a list of excerpts grouped by section.
    self.references must all come from the same book or sutta.
    self.sectionHeadings 
    """
    sectionHeading: dict[int,str] # sectionHeadings[page] = pageHeadingStr

    def __init__(self, level:int, references: list[LinkedReference],sectionHeading: dict[int,str]):
        super().__init__(level, references)
        self.sectionHeading = sectionHeading
        self.isBook = isinstance(references[0].reference,BookReference)
        if self.isBook:
            self.baseReference = references[0].reference.Truncate(2)
        else:
            self.baseReference = references[0].reference.Truncate(references[0].reference.TextLevel() + 1)
        
    
    def RenderAndYieldSubpages(self):
        groupedReferences:dict[int,list[LinkedReference]] = {}
        for page,refs in itertools.groupby(self.references,key = lambda r:r.reference.SectionStartPage()):
            refList = []
            for ref in refs:
                refList.extend(ref.items)
            if refList:
                groupedReferences[page] = refList

        a = Airium()
        with a.h2():
            a.a(href="#").i(Class="fa fa-plus-square toggle-view noscript-hide",id="TOC")
            a("Table of Contents")
        with a.div(Class=f"{'toc-list' if self.isBook else 'listing'} javascript-hide",id="TOC.b"):
            for page in groupedReferences:
                if page:
                    with a.p(Class="indent-1").a(href=f"#{Utils.slugify(self.sectionHeading[page])}"):
                        if self.isBook:
                            with a.span(Class="toc-section"):
                                a(f"{self.sectionHeading[page]}")
                                with a.span(**{"Class":"leaders","aria-hidden":"true"}):
                                    pass
                            with a.span(Class="toc.page"):
                                a(page)
                        else:
                            a(f"<b>{self.baseReference.SectionReference(page)}:</b> {self.sectionHeading[page]}")
        a.hr()

        formatter = Build.Formatter()
        formatter.SetHeaderlessFormat()
        for page,items in groupedReferences.items():
            if page:
                with a.div(Class="title",id = Utils.slugify(self.sectionHeading[page])):
                    a(f"{self.baseReference.SectionReference(page)}: {self.sectionHeading[page]}")

            events,excerpts = Utils.Partition(items,lambda item: "endDate" in item)
            for event in events:
                a(Build.EventDescription(event,showMonth=True,excerptCount=False).replace("<p>","<p><b>Event</b>: "))
                a.hr()
            if excerpts:
                htmlExcerpts = formatter.HtmlExcerptList(excerpts)
                htmlExcerpts = BoldfaceTextReferences(htmlExcerpts,self.baseReference)
                a(htmlExcerpts)
                if page != next(reversed(groupedReferences)): # Don't add <hr> at the end of the page
                    a.hr()

        self.RegisterReference()
        html = str(a)
        self.page.AppendContent(html)
        yield from ReferencePageMaker.RenderAndYieldSubpages(self)

HeadingGroupCode = Hashable
"""A code to group references together by; can be any hashable type."""
class Heading:
    """A class that groups references under headings."""
    groupCode: HeadingGroupCode             # The current heading group we are iterating over
    groupReferences: list[LinkedReference]  # The current group of references
    enclosingClass: str = ""                # Enclose the entire list headers in a div of this class

    def HeadingCode(self,reference: Reference) -> HeadingGroupCode:
        """Return the HeadingGroupCode of this reference."""
        raise NotImplementedError("Heading subclasses must implement this.")
    
    def GroupedReferences(self,references: Iterable[LinkedReference]) -> Iterator[list[LinkedReference]]:
        """Iterate over these references grouped by heading code.
        Update the Heading's members to reflect the current header."""
        for code,groupedRefs in groupby(references,lambda ref:self.HeadingCode(ref.reference)):
            self.groupCode = code
            self.groupReferences = list(groupedRefs)
            yield self.groupReferences
    
    def Html(self,headingCode: HeadingGroupCode = None) -> str | Html.Wrapper:
        """Return an html string or wrapper that renders this heading code."""
        return Html.Tag("span",{"id",self.Bookmark(headingCode or self.groupCode)})
    
    def Bookmark(self,headingCode: HeadingGroupCode = None) -> str:
        """Returns the bookmark corresponding to this heading code."""
        return Utils.slugify(str(headingCode or self.groupCode).replace(".","-"))
    
    def BookmarkText(self,headingCode: HeadingGroupCode = None) -> str:
        """Returns the text in the bookmark menu at the top of the page which links to this heading code."""
        return str(headingCode or self.groupCode)
    
    def RegisteredReferences(self) -> list[Reference]:
        """Returns the reference(s) to register."""
        return []
    

class SingleLevelHeadings(Heading):
    """A class that groups references at a specific level. 
    The base class generates headers with the name of each level."""

    level: int              # The heading level; level 0 groups by sutta (all MN together)
                            # level 1 groups by sutta and the first number (all MN 2 together)
    topOfPage: bool = True  # Flag to mark the top of the page

    def __init__(self,level):
        self.level = level

    def HeadingCode(self,reference: Reference) -> Reference:
        """The heading code is simply the truncated reference."""
        header = reference.Truncate(self.level + 1)
        groupHeader = ConsecutiveTexts.FromReference(header)
        return groupHeader or header
    
    def Html(self, headingCode:Reference = None) -> str:
        headingCode = headingCode or self.groupCode
        name = headingCode.FullName()
        if isinstance(headingCode,TextReference):
            if headingCode.text == "Dhp":
                translatedTitle = f'“{Utils.EllideText(gDhammapada[headingCode.n0],40,endAtWordBoundary=True)}”'
            else:
                translatedTitle = Suttaplex.Title(headingCode.Uid())
            if translatedTitle:
                name += f": {translatedTitle}"
        icons = headingCode.LinkIcons()
        if icons:
            name += "&emsp;" + "&ensp;".join(icons)
        prefix = "" if self.topOfPage else "<hr>\n"
        self.topOfPage = False
        return prefix + Html.Tag("div",{"class":"title","id":self.Bookmark()})(name)
    
    def BookmarkText(self, headingCode = None):
        headingCode = headingCode or self.groupCode
        headingCode = headingCode.Truncate(self.level + 1)
        return headingCode.TextTitle()
    
    def RegisteredReferences(self):
        if isinstance(self.groupCode,ConsecutiveTexts):
            return []
        else:
            return [self.groupCode]

class LinkedHeadings(SingleLevelHeadings):
    """Generates a list of links to subpages."""
    enclosingClass = "listing"
    
    def Html(self, headingCode:Reference = None) -> str:
        headingCode = headingCode or self.groupCode
        subPageInfo = ReferencePageInfo(headingCode,self.level + 1)
        thisReference = headingCode.Truncate(self.level + 1)
        link = Html.Tag("a",{"href":Utils.PosixJoin("../",subPageInfo.file)})
        if self.level == 0 or isinstance(headingCode,BookReference):
            name = link(thisReference.FullName())
        else:
            name = link(str(thisReference))
            if isinstance(thisReference,TextReference):
                translatedTitle = Suttaplex.Title(thisReference.Uid())
                if translatedTitle:
                    name += f": {translatedTitle}"
        totalTexts = TotalItems(self.groupReferences)
        return Html.Tag("p",{"id":self.Bookmark()})(f"{name} ({totalTexts})")

class PageWithHeadings(ReferencePageMaker):
    """Split references into groups by level: (level 0 means DN, MN,...; level 1 means DN 1, DN 2,...).
    Then generate one page with headings for this level plus any pages required for sublevels."""
    
    heading: Heading                    # The heading generator for this object
    content: ReferencePageMaker         # Generates content within each heading
    bookmarkMenu: Html.Menu|None        # The bookmark menu at the top of the page
    pageReferenceLink: bool = False     # Generate a reference link to the page itself
    innerReferenceLinks: bool = False   # Generate reference links to headings within this page?

    def __init__(self,heading: Heading,content: ReferencePageMaker,references: list[LinkedReference],bookmarkLinks: bool = False):
        """If bookmarks is True, add bookmarks at the top of the page that link to the headings below."""
        super().__init__(content.level,references)
        self.heading = heading
        self.content = content
        if bookmarkLinks:
            self.bookmarkMenu = Html.Menu([],wrapper = Html.Wrapper("","<hr>"))
            self.page.AppendContent(self.bookmarkMenu)
        else:
            self.bookmarkMenu = None

    def RenderAndYieldSubpages(self) -> Iterator[Html.PageDesc]:
        if self.pageReferenceLink:
            truncated = self.references[0].reference.Truncate(self.level)
            RegisterReference(truncated,self.page.info.file,TotalItems(self.references))
        a = Airium()
        if getattr(self.references[0].reference,"text","") == "Dhp":
            self.DhammapadaTOC(a)
        with a.div(Class=self.heading.enclosingClass):
            for referenceGroup in self.heading.GroupedReferences(self.references):
                a(self.heading.Html())
                self.content.AppendReferences(referenceGroup)
                yield from self.content.RenderAndYieldSubpages()
                a(self.content.YieldHtml())

                bookmark = "#" + self.heading.Bookmark()
                if self.innerReferenceLinks:
                    for ref in self.heading.RegisteredReferences():
                        RegisterReference(ref,self.page.info.file + bookmark,TotalItems(referenceGroup))

                if self.bookmarkMenu:
                    self.bookmarkMenu.items.append(Html.PageInfo(
                        self.heading.BookmarkText(),
                        bookmark
                    ))

        self.page.AppendContent(str(a))
        yield from super().RenderAndYieldSubpages()

    def DhammapadaTOC(self,a: Airium) -> None:
        """Build an html table of contents for the Dhammapada."""
        with a.h2():
            a.a(href="#").i(Class="fa fa-plus-square toggle-view noscript-hide",id="TOC")
            a("Table of Contents")
        dhpSections = gDatabase["textSection"]["Dhp"]

        # citedSections[verse] is the first cited verse in this section.
        citedSections = {r.reference.SectionStartPage():r.reference.n0 for r in reversed(self.references)}

        # lastVerses[verse] is the last verse in this section.
        lastVerses = {firstVerse:nextFirstVerse - 1 for firstVerse,nextFirstVerse in itertools.pairwise(dhpSections)}
        lastVerses[next(reversed(dhpSections))] = 423

        with a.div(Class=f"listing javascript-hide",id="TOC.b"):
            for verse,sectionName in dhpSections.items():
                if verse in citedSections:
                    with a.p(Class="indent-1").a(href=f"#dhp-{citedSections[verse]}"):
                        a(f"<b>Dhp {verse}-{lastVerses[verse]}:</b> {sectionName}")
        a.hr()

    def FinishPage(self):
        if self.bookmarkMenu and len(self.bookmarkMenu.items) < 2:
            self.bookmarkMenu.items = []    # Remove the bookmark menu if there is only one item in it.
            self.bookmarkMenu.menu_wrapper = Html.Wrapper()
        return super().FinishPage()
        

def ReferencePageInfo(firstRef: Reference,level: int) -> Html.PageInfo:
    """Return the page information for a given page of references."""

    def FullTitle(title: str) -> str:
        return f"References – {title}"

    if isinstance(firstRef,TextReference):
        text = firstRef.text
        if level == 0:
            if text in TextGroupSet("vinaya"):
                return Html.PageInfo("Vinaya","texts/Vinaya.html",FullTitle("Vinaya"))
            else:
                return Html.PageInfo("Sutta","texts/Sutta.html",FullTitle("Suttas"))
        
        referenceGroup = firstRef.Truncate(level)
        referenceGroup = ConsecutiveTexts.FromReference(referenceGroup) or referenceGroup
            # Check to see if this reference falls into a group of consecutive texts
        directory = "texts/"
        strNumbers = '_'.join(map(str,referenceGroup.Numbers(minLength=level - 1)))
        if level > 1:
            title = str(referenceGroup)
            translatedTitle = Suttaplex.Title(referenceGroup.Uid())
            if translatedTitle:
                title += f": {translatedTitle}"
        else:
            title = referenceGroup.FullName()
        return Html.PageInfo(
            title,
            f"{directory}{text}{strNumbers}.html",
            FullTitle(title)
        )
    else:
        directory = "books/"
        if level == 0:
            if firstRef.IsCommentary():
                return Html.PageInfo("Commentary","books/Commentary.html",FullTitle("Commentary"))
            else:
                return Html.PageInfo("Modern","books/Modern.html",FullTitle("Modern Authors"))
        elif level == 1: # An author page
            author = firstRef.author
            if not author:
                author = "various"
            authorName = gDatabase["teacher"][author]["attributionName"]

            return Html.PageInfo(
                Utils.CapitalizeFirst(authorName),
                f"{directory}{author}.html",
                FullTitle(authorName)
            )
        elif level == 2: # A book page
            title = firstRef.Truncate(level).FullName()
            return Html.PageInfo(
                Utils.RemoveHtmlTags(title),
                f"{directory}{Utils.slugify(firstRef.abbreviation)}.html",
                FullTitle(title)
            )

def ReferencePageDispatch(references: list[LinkedReference],level: int) -> ReferencePageMaker:
    """Return a series of pages that link references to where they occur in the Archive.
    Apply logic to determine whether to call PlainHeadingPage or ExcerptListPage.
    level 0 means DN, MN,...; level 1 means DN 1, DN 2,...)"""

    class PageType(Enum):
        LINKED_HEADINGS = 1
        EXCERPTS_WITH_HEADINGS = 2
        EXCERPTS_ONLY = 3

    skipLevel = False
    bookmarkLinks = False
    firstReference = references[0].reference

    def TextDispatch() -> PageType:
        if level == 0:
            return PageType.LINKED_HEADINGS
        
        textLevel = firstReference.TextLevel() + 1

        if textLevel == 1:
            return PageType.EXCERPTS_WITH_HEADINGS

        if level < textLevel and TotalItems(references) >= gOptions.minSubsearchExcerpts:
            return PageType.LINKED_HEADINGS
        else:
            if level < textLevel:
                return PageType.EXCERPTS_WITH_HEADINGS
            else:
                return PageType.EXCERPTS_ONLY
    
    def BookDispatch() -> PageType:
        nonlocal skipLevel, bookmarkLinks
        if level == 0:
            if firstReference.IsCommentary():
                skipLevel = True # Skip the list of authors for commentarial works.
            return PageType.LINKED_HEADINGS
        elif level == 1:
            onlyOneTitle = isinstance(firstReference,BookReference) and all(r.reference.abbreviation == firstReference.abbreviation for r in references)
            if TotalItems(references) < gOptions.minSubsearchExcerpts or onlyOneTitle:
                bookmarkLinks = not onlyOneTitle
                return PageType.EXCERPTS_WITH_HEADINGS
            else:
                return PageType.LINKED_HEADINGS
        else:
            return PageType.EXCERPTS_ONLY

    pageType = TextDispatch() if isinstance(firstReference,TextReference) else BookDispatch()
    if pageType == PageType.LINKED_HEADINGS:
        if skipLevel:
            level += 1
        pageMaker = PageWithHeadings(LinkedHeadings(level),YieldSubpages(level),references)
        if skipLevel: # If we skip a level of headings, manually remake the page header to match the previous level
            scratchPage = PageWithHeadings(LinkedHeadings(level - 1),YieldSubpages(level - 1),references)
            pageMaker.page = scratchPage.page
        pageMaker.pageReferenceLink = True
        return pageMaker
    elif pageType == PageType.EXCERPTS_WITH_HEADINGS:
        pageMaker = PageWithHeadings(SingleLevelHeadings(level),ExcerptListPage(level),references,bookmarkLinks)
        pageMaker.innerReferenceLinks = True
        pageMaker.pageReferenceLink = True
        return pageMaker
    elif pageType == PageType.EXCERPTS_ONLY:
        if isinstance(firstReference,BookReference):
            sectionHeading = gDatabase["bookSection"].get(firstReference.abbreviation)
        else:
            sectionHeading = gDatabase["textSection"].get(firstReference.TextName())
        if sectionHeading:
            return ExcerptsGroupedBySection(level,references,sectionHeading)
        else:
            if gOptions.listPotentialTOC:
                verseReferences = CountVerseReferences(references,level)
                uniqueReferences = UniqueVerseReferences(references,level)
                if verseReferences >= 4:
                    kind = "verses" if isinstance(references[0].reference,TextReference) else "pages"
                    Alert.notice(Utils.RemoveHtmlTags(references[0].reference.Truncate(level).FullName()),
                                "has",CountVerseReferences(references,level),f"references ({uniqueReferences} unique) to specific",kind,"but no TOC; it references",
                                TotalItems(references),"total excerpts.")
            return ExcerptListPage(level,references)
    Alert.error("Unknown page type",pageType)

def FirstLevelMenu(references: list[LinkedReference]) -> Html.PageDescriptorMenuItem:
    """Return the menu item and pages corresponding to references."""

    yield ReferencePageInfo(references[0].reference,0)
    pageGenerator = ReferencePageDispatch(references,0)
    if isinstance(references[0].reference,BookReference):
        yield from map(Build.RegisterSearchWithin,map(Build.LinkToPeoplePages,pageGenerator.AllPages()))
    else:
        yield from map(Build.RegisterSearchWithin,pageGenerator.AllPages())

def TextMenu() -> Html.PageDescriptorMenuItem:
    """Return a list containing the sutta and vinaya reference pages."""

    textReferences = CollateReferences("texts")
    vinayaRefs,suttaRefs = Utils.Partition(textReferences,lambda r:r.reference.text in TextGroupSet("vinaya"))

    bookReferences = CollateReferences("books")
    commentaryRefs,modernRefs = Utils.Partition(bookReferences,lambda r:r.reference.IsCommentary())
    # WriteReferences(textReferences,"BookReferences.txt")

    return [
        Build.YieldAllIf(FirstLevelMenu(suttaRefs),"texts" in gOptions.buildOnly),
        Build.YieldAllIf(FirstLevelMenu(vinayaRefs),"texts" in gOptions.buildOnly),
        Build.YieldAllIf(FirstLevelMenu(commentaryRefs),"books" in gOptions.buildOnly),
        Build.YieldAllIf(FirstLevelMenu(modernRefs),"books" in gOptions.buildOnly)
    ]

def ReferencesMenu() -> Html.PageDescriptorMenuItem:
    """Create the References menu item and its associated submenus."""
    global gDhammapada
    gDhammapada = Suttaplex.DhammapadaVerses()

    referencesMenu = TextMenu()
    yield Html.PageInfo("References","texts/Sutta.html")

    baseTagPage = Html.PageDesc()
    yield from baseTagPage.AddMenuAndYieldPages(referencesMenu,**Build.SUBMENU_STYLE)

    gDhammapada = None # Clear storage space
    