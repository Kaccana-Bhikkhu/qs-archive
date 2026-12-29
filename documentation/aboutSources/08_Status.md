[Ajahn Pasanno's 2019 Chao Khun Ceremony](photo:LPP Chao Khun Ceremony.jpg)

## New in the January 2027 release:
 - New content:
    - [Thanksgiving Retreat 2026](event:TG2026)
 - Search filters for event venue, format, and medium
 - Include only relevant subtags in subtag filter searches (e.g. [Killing](tag:) is not an relevant subtag of [Skillful qualities](tag:))


## Content
This release contains $!len(gDatabase["excerpts"])!$ excerpts from $!len(gDatabase["event"])!$ events, comprising over
$!int(Database.ExcerptDuration(gDatabase["excerpts"]).total_seconds() // 36_000)!$0
hours of audio. As of the December 2026 release, the Archive includes all historical recordings that Ajahn Kaccāna could find aside from Winter Retreats which he does not intend to transcribe. The Archive continues to grow as recent teachings are included. The details of what's here are as follows:

### [Thanksgiving Retreats](../indexes/EventsBySeries.html#thanksgiving-retreats)
The seven Thanksgiving Retreats between [2010](event:TG2010) and [2016](event:TG2016) featured daily Q&A sessions with Ajahn Pasanno. The Archive includes these in full (over 900 questions) as well as the single Q&A session from the 2004 retreat co-led with Gloria Taraniya. The [2020](event:TG2020), [2021](event:TG2021), and [2026](event:TG2026) retreats in which multiple Abhayagiri teachers take turns answering questions from online participants are also included.

### [Winter Retreats](../indexes/EventsBySeries.html#winter-retreats)
Ajahn Pasanno's detailed [2005 Ānāpānasati teachings](event:WR2005-1) and the [2013](event:WR2013), [2014](event:WR2014), [2015](event:WR2015), and [2016](event:WR2016) Winter Retreats are included in the Archive. A series of interviews and discussions with Ajahn Pasanno at the end of the 2018 Winter Retreat is included as [The Teaching and the Training](event:WR2018-2). Ajahn Pasanno and Ajahn Amaro read from _[The Island](The Island)_ during Amaravati's 2025 Winter Retreat and the following months; the [first 60 sessions](event:WR2025) are now included in the Archive. Audio recordings are available of many more Winter Retreats on [abhayagiri.org](https://www.abhayagiri.org/talks/collections/1-winter-retreats).

### [Spirit Rock Daylongs](../indexes/EventsBySeries.html#spirit-rock-daylongs)
Eight daylong events led by Ajahn Pasanno at Spirit Rock Meditation Center from 2010 to 2024 are included in the Archive.

### [Upāsika Days](../indexes/EventsBySeries.html#upasika-days)
All $!len([e for e in gDatabase["event"].values() if e["code"].startswith("UD")])!$ recorded Upāsika Days led by Ajahn Pasanno are available in the Archive.

### [Abhayagiri Anniversary Events](../indexes/EventsBySeries.html#abhayagiri-anniversary-events)
The Archive contains material from the [2016](event:Anniversary2016), [2021](event:Anniversary2021), [2024](event:Anniversary2024) anniversaries, and the [first](event:Anniversary2026-1) and [second](event:Anniversary2026-2) parts of the 2026 anniversary celebration.

### [Other](../indexes/EventsBySeries.html#other)
All teachers have given consent for their [2001 Ajahn Chah Conference](event:Chah2001) audio.

## Known issues and limitations

 - References do not link to specific pages within the pdf on mobile browsers.

## Previous releases:
### November 2023:
 - First public release of the Ajahn Pasanno Archive on abhayagiri.org.
### December 2023:
- Completed [Winter Retreat 2015](event:WR2015): The Four Foundations of Mindfulness
- Added five Upāsika Days: [On Pilgrimage and Tudong](event:UD2015-1), [Two Kinds of Thought](event:UD2017-2), [Practice in a Global Context](event:UD2017-3), [Love, Attachment and Friendship](event:UD2019-4), and [Developing Skill in Reflective Meditaton](event:UD2019-5)
- [Numerical tags page](../indexes/NumericalTags.html)
- Tags in the [tag hierarchy](../drilldown/root.html) show the number of excerpts described by any subtag.
- Various bugs and glitches fixed.
### January 2024:
- Completed [Winter Retreat 2014](event:WR2014): Our Roots in the Thai Forest Tradition
- [Text search feature](../search/Text-search.html?featured=&relevant=)
### July 2024:
- Added much material from the [2001 Ajahn Chah Weekend](event:Chah2001). Some sessions have been omitted pending obtaining teacher consent.
- Finalized the [license details](about:license).
- Allow search engine indexing (we hope!).
### August 2024:
- October 2017 Upāsika Day: [Can We Function Without Attachement?](event:UD2017-4)
- Two Q&A sessions with Ajahn Pasanno from [Abhayagiri's 25th Anniversary Retreat](event:Anniversary2021).
- Almost all excerpts from the [2001 Ajahn Chah Weekend](event:Chah2001) are now available. 
- [Search for tags](../search/Text-search.html?featured=&relevant=)
### October 2024:
- Featured excerpts marked <i class="fa fa-star" style="color: #9b7030;"></i> highlight the best material in the Archive. Look for them at the top of any tag page or [see them all together](../indexes/AllExcerpts-featured.html).
- [Key topics](../indexes/KeyTopics.html?hideAll) group tags and featured excerpts into a thematic progression.
- Tag clusters group related tags together. For example, the tag cluster [Buddha](cluster:), contains [Buddha](tag:), [Recollection/Buddha](tag:), and [Buddho mantra](tag:).
- [Events by subject page](../indexes/EventsBySubject.html)
- Added three recent events: [Following the Path of a Forest Monk](event:Podcast2023), [Madison Insight Retreat 2023](event:Madison2023), and [The Interreligious Retreat-Seminar on Dhamma and Non-duality](event:Rishikesh2023).
- Listened to and annotated selected questions in the [2014](event:TG2014) and [2015](event:TG2015) Thanksgiving Retreats.
- Improved tag information including breadcrumbs: [Skillful qualities](tag:Skillful qualities) / [Divine Abidings](tag:Divine Abidings) / [Goodwill](tag:Goodwill).
- The back button now consistently restores the correct scroll position.
### November 2024:
- All subtopics feature at least one excerpt, substantially improving the [Key topics page](../indexes/KeyTopicDetail.html).
- Improved [tag hierarchy](../drilldown/root.html) interface.
- Fragment annotations allow the Archive to feature only the best part of an excerpt.
- Audio splicing allows joining non-contiguous audio clips and removing silence.
### December 2024:
- [Search all](../search/Text-search.html?featured=&relevant=) allows searching key topics, tags, teachers, events, and excerpts at the same time.
- [Random featured excerpts](../search/Featured.html)
- Material from Abhayagiri's [20th](event:Anniversary2016), [25th](event:Anniversary2021), and [28th](event:Anniversary2024) anniversaries
- [Practice and Study Day 2023](event:PSD2023): Mindfulness of Breathing
- More featured excerpts including [Ajahn Chah's teaching to Marjorie](excerpt:Chah2001_S02_F03)
### May 2025 release:
- [Winter Retreat 2005 Ānāpānasati talks](event:WR2005-1): Ajahn Pasanno's most detailed teachings about mindfulness of breathing.
- [2021 Awaken to the New Year Retreat](event:Awaken2021).
- Spirit Rock daylong events: [Happiness on the Buddhist Path (2023)](event:SRD2023) and [Perspectives on Buddhist Practice from Ajahn Chah (2024)](event:SRD2024).
- [2025 Q&A session with monks at Wat Pah Nanachat](event:Nanachat2025).
- Most [tags applied to over 25 excerpts](../indexes/SortedTags.html) feature at least one excerpt.
### June 2025 release:
- Redesigned home page including daily featured excerpts.
- Floating search bar available on all pages; press '/' to bring up the search bar anywhere on the page.
- Improved support for devices with small screens.
### July 2025 release:
 - Auto complete menu drops down from the floating search bar.
 - Illustrate many pages with icons.
 - More material added to the [2016 Winter Retreat](event:WR2016).
### August 2025 release:
 - Added events at Amaravati:
     - [Questions and Answers about Ajahn Chah](event:ChahQA2025).
     - [What Luang Por Chah Taught](event:Sunday2025-1).
 - Color icons represent each key topic.
 - Can be installed as a progressive web app (but has no offline capability).
 - [Advanced search features](about:Search-query-language#advanced-searching): negation and regular expressions.
### September 2025 release:
 - New content:
     - [2016 Winter Retreat](event:WR2016): All except four sessions are included
     - [2025 Winter Retreat](event:WR2025): Includes the first 20 sessions
     - [2025 Q&A at Chithurst Monsastery](event:Chithurst2025)
 - Sutta links go directly to [SuttaCentral](https://suttacentral.net).
 - Links to sutta subsections, e.g. MN 26.13.
### November 2025 release:
 - New content:
     - [2025 Winter Retreat](event:WR2025): The first 46 sessions are now available.
     - [Even the Sāsana Will Pass Away](event:Sunday2025-2).
     - [Kaṭhina Q&A with the Chithurst Community](event:Chithurst2025-2)
 - [Sutta](../texts/Sutta.html), [vinaya](../texts/Vinaya.html), and [book](../books/Modern.html) reference pages list excerpts that refer to these sources.
 - Alt-clicking on sutta, vinaya, or book references takes one to the relevant reference page.
### December 2025 release:
 - New content:
     - [2013 Winter Retreat](event:WR2013): The first 27 sessions are now available.
     - [Upāsika Day 2017: Becoming the Buddha](event:UD2017-1).
 - Search results are [sorted by relevance](../search/Search-instructions.html#sorting-by-relevance).
 - Display special excerpts on the homepage on significant anniversaries.
 - Link to Bhante Buddharakkhita's tranlsation of the [Dhammapada](../texts/Dhp.html) and John D. Ireland's translation of the [Itivuttaka](../texts/Iti.html).
 - Ctrl-click on suttas to link to [SuttaCentral Express](https://suttacentral.express).
 - [Boolean search operators](about:Search-query-language#boolean-search-operations).
### May 2026 release:
 - New content:
     - [2010](event:TG2010), [2011](event:TG2011), and [2012](event:TG2011) Thanksgiving Retreat Q&A sessions
     - Additional sessions from the [2013](event:WR2013) and [2025](event:WR2025) Winter Retreats
 - Home page loads faster and uses less data
### June 2026 release:
 - New content:
    - [Winter Retreat 2025](event:WR2025) through session 54
    - [Upāsikā Day: Ten Perceptions](event:UD2016-3)
    - [Recollectings of Ajahn Chah: 100th Birthday Celebration](event:SRD2018)
    - [Being Dhamma (with Tigers)](event:CMountain2023)
    - [Samādhi, Memory & Renunciation Q&A](event:SamadhiQA2026)
 - All questions from the [seven classic Thanksgiving Retreats](../indexes/EventsBySeries.html#thanksgiving-retreats) from 2010 to 2016 are included in full detail
 - A table lists [all Upāsika Days by theme](about:UpasikaDays)
### September 2026 release:
 - New content:
    - [Thanksgiving Retreat 2004](event:TG2004)
    - [Upāsika Day: A Monastic's Life](event:UD2013-2)
    - [Upāsika Day: Right Speech and Living with Ourselves](event:UD2016-4)
    - [Winter Retreat 2025](event:WR2025) through the end of March (Session 56)
    - [Abhayagiri's 30th Anniversary Part 1](event:Anniversary2026-1)
 - Table of contents for sutta and book pages, e.g. [MN 26](../texts/MN26.html)
 - Images on teacher, tag, and event pages
 - Interface improvements: menu hovers at the top of the screen; audio player has close box
### November 2026 release:
 - New content:
    - [Thanksgiving Retreat 2021](event:TG2021)
    - Three [Clear Mountain Podcasts](../indexes/EventsBySeries.html#clear-mountain-podcasts)
    - Q&A hosted by [Amaravati Lay Buddhist Association](event:ALBA2025)
    - Q&A at [Three Jewels](event:ThreeJewels2026)
    - [Winter Retreat 2025](event:WR2025) through the end of May (Session 60)
    - [Abhayagiri's 30th Anniversary Part 2](event:Anniversary2026-2)
 - Tags can be applied to partial events; e.g. [Stream Entry] applied to Ajahn Pasanno's [readings of _The Island_ Chapters 16--19](../tags/stream-entry-events.html).
 - Fix many inconsistent Pāli diacritics.
### December 2026 release:
 - New content:
    - Finished [Winter Retreat 2013](event:WR2013)
    - [Winter Retreat 2025](event:WR2025) through Session 64.
    - Spirit Rock Daylong [The Anxiety of Impermanence and the Impermanence of Anxiety](event:SRD2016)
    - [Q & A with Dr. Manijeh Motaghy](event:MValley2020)
    - [Thanksgiving Retreat 2020](event:TG2020) -- unfortunate audio glitches make Ajahn Pasanno's Q&A sessions unusable
    - Upāsika Day [Dāna Pārami](event:UD2026-3)
 - Search filters, e.g. [Very short featured excerpts](filterx:indexes/AllExcerpts-featured.html||clock_Duration: Very short [< 1 minute]__#veryshort)
