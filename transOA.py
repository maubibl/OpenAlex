import json
import xml.etree.ElementTree as ET
import sys
import datetime
import re
import requests
from urllib.parse import urlsplit

BOOK_CHAPTER_TYPES = [
    "book-chapter", "book-part", "book sections", "contributiontoeditedbook/bookchapter",
    "contributionToEditedBook", "Book Section", "bookChapter", "chapter in raport",
    "contributiontobookanthology/chapter",
]
CONFERENCE_PAPER_TYPES = [
    "proceedings-article", "Conference papers", "conference paper", "Conference Proceeding",
    "Conference Paper, peer reviewed", "contributiontobookanthology/conference",
    "contributiontoconference/paper", "info:eu-repo/semantics/conferencePaper",
    "InProceedings", "Paper in proceeding", "PAPER", "Peer-reviewed Paper",
]
OTHER_CONFERENCE_TYPES = [
    "Conference Paper, other", "Conference Meeting Abstract", "contributiontoconference/abstract",
]


def is_doi_url(url):
    return bool(url) and urlsplit(url).hostname in ("doi.org", "dx.doi.org", "www.doi.org")


def enrich_parent_works(json_data_list):
    """Fetch referenced parent works once and attach them to their child records."""
    cache = {}
    for record in json_data_list:
        for parent in record.get("_parent_work_records", []):
            cache[parent["id"]] = parent

    for record in json_data_list:
        parents = []
        for reference in record.get("parent_works") or []:
            parent_id = reference.get("id")
            match = re.fullmatch(r"(?:https://openalex\.org/)?(W\d+)", parent_id or "")
            if not match:
                raise ValueError(f"Invalid parent work ID: {parent_id!r}")
            canonical_id = f"https://openalex.org/{match.group(1)}"
            if canonical_id not in cache:
                response = requests.get(
                    f"https://api.openalex.org/works/{match.group(1)}",
                    headers={"User-Agent": "mailto=aron.lindhagen@mau.se"},
                    timeout=30,
                )
                response.raise_for_status()
                parent = response.json()
                if parent.get("id") != canonical_id:
                    raise ValueError(f"Unexpected parent work returned for {canonical_id}")
                cache[canonical_id] = parent
            parents.append(cache[canonical_id])
        if parents:
            record["_parent_work_records"] = parents


def json_to_xml(json_data_list, output_file):
    """
    Convert a list of JSON records to a single XML file with a <modsCollection> root.

    Args:
        json_data_list (list): List of JSON records to convert.
        output_file (str): The path to the output XML file.
    """
   # Define namespaces
    namespaces = {
        "": "http://www.loc.gov/mods/v3",  # Default namespace
        "xlink": "http://www.w3.org/1999/xlink",  # xlink namespace
        "xsi": "http://www.w3.org/2001/XMLSchema-instance"  # xsi namespace
    }
    for prefix, uri in namespaces.items():
        ET.register_namespace(prefix, uri)  # Register namespaces

        # Create the <modsCollection> element with the default namespace
    mods_collection = ET.Element("modsCollection", {
            "xmlns": namespaces[""],  # Default namespace
            "xmlns:xlink": namespaces["xlink"],  # xlink namespace
            "xmlns:xsi": namespaces["xsi"]  # xsi namespace
        })

    # Define a mapping from ISO 639-1 (two-letter) to ISO 639-2/B (three-letter) language codes
    language_code_mapping = {
        "en": "eng",
        "sv": "swe",
        "da": "dan",
        "de": "ger",
        "fr": "fre",
        "es": "spa",
        "it": "ita",
        "zh": "chi",
        "ru": "rus",
        "ja": "jpn",
        "no": "nor",
        "nl": "dut",
        "pt": "por",
        "fi": "fin",
        # Add more mappings as needed
    }

    # Mapping of ISO 3166-1 alpha-2 country codes to country names
    country_code_mapping = {
        "AE": "United Arab Emirates",
        "AM": "Armenia",
        "AR": "Argentina",
        "AT": "Austria",
        "AU": "Australia",
        "BA": "Bosnia and Herzegovina",
        "BD": "Bangladesh",
        "BE": "Belgium",
        "BG": "Bulgaria",
        "BR": "Brazil",
        "CA": "Canada",
        "CH": "Switzerland",
        "CL": "Chile",
        "CN": "China",
        "CZ": "Czech Republic",
        "DE": "Germany",
        "DK": "Denmark",
        "DZ": "Algeria",
        "EE": "Estonia",
        "ES": "Spain",
        "ET": "Ethiopia",
        "FI": "Finland",
        "FR": "France",
        "GB": "United Kingdom",
        "GE": "Georgia",
        "GR": "Greece",
        "HK": "Hong Kong",
        "HR": "Croatia",
        "HU": "Hungary",
        "ID": "Indonesia",
        "IE": "Ireland",
        "IN": "India",
        "IR": "Iran",
        "IT": "Italy",
        "JO": "Jordan",
        "JP": "Japan",
        "KH": "Cambodia",
        "KR": "South Korea",
        "LS": "Lesotho",
        "LV": "Latvia",
        "MX": "Mexico",
        "MY": "Malaysia",
        "NG": "Nigeria",
        "NL": "Netherlands",
        "NO": "Norway",
        "NZ": "New Zealand",
        "PH": "Philippines",
        "PL": "Poland",
        "PT": "Portugal",
        "RO": "Romania",
        "RS": "Serbia",
        "RU": "Russia",
        "SA": "Saudi Arabia",
        "SE": "Sweden",
        "SG": "Singapore",
        "SI": "Slovenia",
        "SK": "Slovakia",
        "SZ": "Swaziland",
        "TH": "Thailand",
        "TR": "Turkey",
        "TW": "Taiwan",
        "UA": "Ukraine",
        "US": "United States",
        "VN": "Vietnam",
        "ZA": "South Africa",
        # Add more mappings as needed
    }

    # Iterate over each JSON record and create a <mods> element for each
    for json_data in json_data_list:
        mods = ET.SubElement(mods_collection, "mods", {
            "version": "3.7",
            "xsi:schemaLocation": "http://www.loc.gov/mods/v3 http://www.loc.gov/standards/mods/v3/mods-3-7.xsd",
        })

        # Determine publication type before applying type-specific metadata.
        primary_location = json_data.get("primary_location", {})
        primary_location_raw_type = primary_location.get("raw_type", "")
        is_openalex_conference_paper = json_data.get("type") == "conference-paper"
        is_conference_paper = (
            is_openalex_conference_paper
            or primary_location_raw_type in CONFERENCE_PAPER_TYPES
            or primary_location_raw_type in OTHER_CONFERENCE_TYPES
        )
        is_chapter = (
            not is_conference_paper
            and (json_data.get("type") == "book-chapter" or primary_location_raw_type in BOOK_CHAPTER_TYPES)
        )
        parent_work = None
        if is_chapter or is_conference_paper:
            for reference, parent in zip(
                json_data.get("parent_works") or [],
                json_data.get("_parent_work_records") or [],
            ):
                if reference.get("link_type") == "subwork" and (
                    is_conference_paper or parent.get("type") in ("book", "edited-book")
                ):
                    parent_work = parent
                    break

        if primary_location_raw_type in CONFERENCE_PAPER_TYPES or (
            is_openalex_conference_paper and primary_location_raw_type not in OTHER_CONFERENCE_TYPES
        ):
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "contentTypeCode"}).text = "refereed"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationTypeCode"}).text = "conferencePaper"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationType", "lang": "eng"}).text = "Conference paper"
            ET.SubElement(mods, "genre", {"authority": "kev", "type": "publicationType", "lang": "eng"}).text = "proceeding"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationSubTypeCode"}).text = "publishedPaper"
        elif primary_location_raw_type == "Conference Paper, other":
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "contentTypeCode"}).text = "science"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationTypeCode"}).text = "conferencePaper"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationType", "lang": "eng"}).text = "Conference paper"
            ET.SubElement(mods, "genre", {"authority": "kev", "type": "publicationType", "lang": "eng"}).text = "proceeding"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationSubTypeCode"}).text = "publishedPaper"
        elif primary_location_raw_type in ["Conference Meeting Abstract", "contributiontoconference/abstract"]:
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "contentTypeCode"}).text = "science"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationTypeCode"}).text = "conferencePaper"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationType", "lang": "eng"}).text = "Conference paper"
            ET.SubElement(mods, "genre", {"authority": "kev", "type": "publicationType", "lang": "eng"}).text = "proceeding"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationSubTypeCode"}).text = "publishedPaper"          
        elif primary_location_raw_type in ["journal-article", "article-journal", "Article in journal", "Article, other", "Article, other scientific","Article, peer reviewed scientific","contributiontojournal/article","contributiontoperiodical/newspaperarticle","contributionToPeriodical","info:eu-repo/semantics/article","journal article","Journal Item","journalArticle"]:
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "contentTypeCode"}).text = "refereed"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationTypeCode"}).text = "article"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationType", "lang": "eng"}).text = "Article in journal"
            ET.SubElement(mods, "genre", {"authority": "kev", "type": "publicationType", "lang": "eng"}).text = "article"
        elif primary_location_raw_type in ["Article, review","Article, review peer-reviewed scientific"]:
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "contentTypeCode"}).text = "refereed"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationTypeCode"}).text = "review" 
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationType", "lang": "eng"}).text = "Article, review/survey"
            ET.SubElement(mods, "genre", {"authority": "kev", "type": "publicationType", "lang": "eng"}).text = "article"
        elif primary_location_raw_type == "Conference Abstract":
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "contentTypeCode"}).text = "science"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationTypeCode"}).text = "article"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationType", "lang": "eng"}).text = "Article in journal"
            ET.SubElement(mods, "genre", {"authority": "kev", "type": "publicationType", "lang": "eng"}).text = "article"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationSubTypeCode"}).text = "meetingAbstract"
        elif primary_location_raw_type == "contributiontoperiodical/newspaperarticle":
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "contentTypeCode"}).text = "other"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationTypeCode"}).text = "article"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationType", "lang": "eng"}).text = "Article in journal"
            ET.SubElement(mods, "genre", {"authority": "kev", "type": "publicationType", "lang": "eng"}).text = "article"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationSubTypeCode"}).text = "newsItem"
        elif primary_location_raw_type == "Article, book review":
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "contentTypeCode"}).text = "science"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationTypeCode"}).text = "bookReview"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationType", "lang": "eng"}).text = "Article, book review"
            ET.SubElement(mods, "genre", {"authority": "kev", "type": "publicationType", "lang": "eng"}).text = "article"
        elif is_chapter:
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "contentTypeCode"}).text = "science"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationTypeCode"}).text = "chapter"
            ET.SubElement(mods, "genre", {"authority": "svep", "type": "publicationType"}).text = "kap"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationType", "lang": "eng"}).text = "Chapter in book"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationType", "lang": "swe"}).text = "Kapitel i bok, del av antologi"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationType", "lang": "nor"}).text = "Kapittel i bok, del av antologi"
            ET.SubElement(mods, "genre", {"authority": "kev", "type": "publicationType", "lang": "eng"}).text = "bookitem"
        elif primary_location_raw_type in ["book", "monograph", "book-set","Buch / Monografie","Hochschulschrift","info:eu-repo/semantics/book"]:
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "contentTypeCode"}).text = "science"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationTypeCode"}).text = "book"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationType", "lang": "eng"}).text = "Book"
            ET.SubElement(mods, "genre", {"authority": "kev", "type": "publicationType", "lang": "eng"}).text = "book"
        elif primary_location_raw_type in ["report","bookanthology/report","Reports","info:eu-repo/semantics/report"]:
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "contentTypeCode"}).text = "science"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationTypeCode"}).text = "report"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationType", "lang": "eng"}).text = "Report"
            ET.SubElement(mods, "genre", {"authority": "kev", "type": "publicationType", "lang": "eng"}).text = "book"
        elif primary_location_raw_type in ["edited-book","bookanthology/book","Aufsatzsammlung"]:
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "contentTypeCode"}).text = "science"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationTypeCode"}).text = "collection"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationType", "lang": "eng"}).text = "Collection (editor)"
            ET.SubElement(mods, "genre", {"authority": "kev", "type": "publicationType", "lang": "eng"}).text = "book"
        elif primary_location_raw_type == "posted-content":
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "contentTypeCode"}).text = "science"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationTypeCode"}).text = "manuscript"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationType", "lang": "eng"}).text = "Manuscript (preprint)"
            ET.SubElement(mods, "genre", {"authority": "kev", "type": "publicationType", "lang": "eng"}).text = "preprint"
        else:
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "contentTypeCode"}).text = "science"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationTypeCode"}).text = "vet"
            ET.SubElement(mods, "genre", {"authority": "diva", "type": "publicationType", "lang": "eng"}).text = "Other"

        # Add author information with duplicate handling (preserve order, keep conflicts)
        authorships = json_data.get("authorships", [])
        
        # Track the first instance of each author to check for conflicts
        seen_authors = {}  # display_name -> first instance data
        
        for authorship in authorships:
            author = authorship.get("author", {})
            institutions = authorship.get("institutions", [])
            raw_affiliation_strings = authorship.get("raw_affiliation_strings", [])
            display_name = author.get("display_name", "")
            orcid = author.get("orcid", None)
            
            # Create affiliation string
            if raw_affiliation_strings and any("," in s for s in raw_affiliation_strings):
                affiliation_str = "; ".join(raw_affiliation_strings)
                print(f"Using raw for {display_name}: {affiliation_str}")
            else:
                affiliations = []
                for institution in institutions:
                    inst_display_name = institution.get("display_name", "")
                    country_code = institution.get("country_code", "")
                    country_name = country_code_mapping.get(country_code)
                    
                    if not country_name:
                        print(f"Error: Country code '{country_code}' not found in country_code_mapping.")
                        country_name = country_code
                    
                    if inst_display_name:
                        affiliations.append(f"{inst_display_name}, {country_name}")
                
                affiliation_str = "; ".join(affiliations)
                print(f"Using institutions for {display_name}: {affiliation_str}")
            
            current_author_data = {
                'orcid': orcid,
                'affiliation': affiliation_str,
                'institutions': institutions
            }
            
            # Check if we've seen this author before
            if display_name in seen_authors:
                # Check for conflicts with the first instance
                first_instance = seen_authors[display_name]
                has_orcid_conflict = (first_instance['orcid'] != current_author_data['orcid']) and (first_instance['orcid'] and current_author_data['orcid'])
                has_affiliation_conflict = (first_instance['affiliation'] != current_author_data['affiliation']) and (first_instance['affiliation'] and current_author_data['affiliation'])
                
                # If there are conflicts, add this as a separate author entry
                if has_orcid_conflict or has_affiliation_conflict:
                    # Create XML for this conflicting author
                    name_parts = display_name.split()
                    family_name = name_parts[-1] if name_parts else ""
                    given_name = " ".join(name_parts[:-1]) if len(name_parts) > 1 else ""

                    name_elem = ET.SubElement(mods, "name", {"type": "personal"})
                    ET.SubElement(name_elem, "namePart", {"type": "family"}).text = family_name
                    ET.SubElement(name_elem, "namePart", {"type": "given"}).text = given_name

                    if primary_location_raw_type in ["edited-book","bookanthology/book","Aufsatzsammlung"]:
                        role_elem = ET.SubElement(name_elem, "role")
                        ET.SubElement(role_elem, "roleTerm", {"type": "code", "authority": "marcrelator"}).text = "edt"
                    else:
                        role_elem = ET.SubElement(name_elem, "role")
                        ET.SubElement(role_elem, "roleTerm", {"type": "code", "authority": "marcrelator"}).text = "aut"

                    if current_author_data['affiliation']:
                        print(f"Setting affiliation for {display_name}: {current_author_data['affiliation']}")
                        affiliation_elem = ET.SubElement(name_elem, "affiliation")
                        affiliation_elem.text = current_author_data['affiliation']

                    if current_author_data['orcid']:
                        orcid_value = current_author_data['orcid'].replace("https://orcid.org/", "")
                        ET.SubElement(name_elem, "description").text = f"orcid.org={orcid_value}"
                # If no conflicts, skip this duplicate (don't add it again)
            else:
                # First time seeing this author, store their data and create XML
                seen_authors[display_name] = current_author_data
                
                # Create XML for the first instance
                name_parts = display_name.split()
                family_name = name_parts[-1] if name_parts else ""
                given_name = " ".join(name_parts[:-1]) if len(name_parts) > 1 else ""

                name_elem = ET.SubElement(mods, "name", {"type": "personal"})
                ET.SubElement(name_elem, "namePart", {"type": "family"}).text = family_name
                ET.SubElement(name_elem, "namePart", {"type": "given"}).text = given_name

                if primary_location_raw_type in ["edited-book","bookanthology/book","Aufsatzsammlung"]:
                    role_elem = ET.SubElement(name_elem, "role")
                    ET.SubElement(role_elem, "roleTerm", {"type": "code", "authority": "marcrelator"}).text = "edt"
                else:
                    role_elem = ET.SubElement(name_elem, "role")
                    ET.SubElement(role_elem, "roleTerm", {"type": "code", "authority": "marcrelator"}).text = "aut"

                if current_author_data['affiliation']:
                    print(f"Setting affiliation for {display_name}: {current_author_data['affiliation']}")
                    affiliation_elem = ET.SubElement(name_elem, "affiliation")
                    affiliation_elem.text = current_author_data['affiliation']

                if current_author_data['orcid']:
                    orcid_value = current_author_data['orcid'].replace("https://orcid.org/", "")
                    ET.SubElement(name_elem, "description").text = f"orcid.org={orcid_value}"
        # Add Language
        language_field = json_data.get("language", "")
        if isinstance(language_field, dict):
            # Extract the "lang" value if the language field is a dictionary
            language = language_field.get("lang", "")
        else:
            # Use the language field directly if it's a string
            language = language_field

        # Map the two-letter language code to the three-letter code
        language_term = language_code_mapping.get(language, "und")  # Default to "und" (undefined) if not found
        
        # Add title information
        title = json_data.get("title", "")
        if ":" in title and not is_chapter:
            # Split the title into main title and subtitle
            main_title, sub_title = map(str.strip, title.split(":", 1))
            # Remove trailing periods
            main_title = main_title.rstrip(".")
            sub_title = sub_title.rstrip(".")  # Remove trailing periods
            
            # Create <titleInfo> with <title> and <subTitle>
            title_info_elem = ET.SubElement(mods, "titleInfo", {"lang": language_term})
            ET.SubElement(title_info_elem, "title").text = main_title
            ET.SubElement(title_info_elem, "subTitle").text = sub_title
        else:
            # Remove trailing period and create <titleInfo> with only <title>
            title = title.rstrip(".")
            title_info_elem = ET.SubElement(mods, "titleInfo", {"lang": language_term})
            ET.SubElement(title_info_elem, "title").text = title
        
        # Create the <language> element
        language_elem = ET.SubElement(mods, "language")
        ET.SubElement(language_elem, "languageTerm", {"type": "code", "authority": "iso639-2b"}).text = language_term

        # Extract the publisher information from "host_organization_name"
        primary_location = json_data.get("primary_location", {})
        source = primary_location.get("host_organization_name", None)  # Explicitly check if source is None

        # Only proceed if source is not None
        if source:
            publisher = source.get("host_organization_name", None)

            # Create the <originInfo> element
            origin_info_elem = ET.SubElement(mods, "originInfo")
            ET.SubElement(origin_info_elem, "dateIssued").text = str(json_data.get("publication_year", ""))

            # Add the <publisher> element only if "host_organization_name" is not None
            if publisher:
                ET.SubElement(origin_info_elem, "publisher").text = publisher
        else:
            # Create the <originInfo> element without a publisher
            origin_info_elem = ET.SubElement(mods, "originInfo")
            ET.SubElement(origin_info_elem, "dateIssued").text = str(json_data.get("publication_year", ""))

        # Create the <physicalDescription> element
        physical_description_elem = ET.SubElement(mods, "physicalDescription")
        ET.SubElement(physical_description_elem, "form", {"authority": "marcform"}).text = "electronic"

        if is_chapter and parent_work:
            for isbn in (parent_work.get("ids") or {}).get("isbn") or []:
                if isbn:
                    ET.SubElement(mods, "identifier", {"type": "isbn"}).text = isbn

        # Create <identifier type=doi> element
        doi = json_data.get("doi", "")
        if doi and doi.lower() != "none":  # Check if DOI exists and is not "none"
            doi_value = doi.replace("https://doi.org/", "")
            ET.SubElement(mods, "identifier", {"type": "doi"}).text = doi_value

        # Create <identifier type=pmid> element
        pmid = json_data.get("ids", {}).get("pmid", "")
        if pmid and pmid.lower() != "none":  # Check if PMID exists and is not "none"
            pmid_value = pmid.replace("https://pubmed.ncbi.nlm.nih.gov/", "")
            ET.SubElement(mods, "identifier", {"type": "pmid"}).text = pmid_value

        # Initialize issn with a default value
        issn = None

        # Check if "source" exists
        primary_location = json_data.get("primary_location", {})
        source = primary_location.get("source", None)
        is_series = is_conference_paper and source and source.get("type") == "book series"

        # Only proceed if "source" is not None
        if source:
            issn = source.get("issn_l", None)  # Explicitly check for None
            if issn and isinstance(issn, str) and not is_series:
                ET.SubElement(mods, "identifier", {"type": "issn"}).text = issn

        # Add location
        primary_location = json_data.get("primary_location", {})
        landing_url = primary_location.get("landing_page_url")
        chapter_url = next(
            (url for url in (primary_location.get("pdf_url"), landing_url) if url and not is_doi_url(url)),
            None,
        ) if is_chapter and primary_location.get("is_oa") else None

        if chapter_url:
            location_elem = ET.SubElement(mods, "location")
            ET.SubElement(location_elem, "url", {"displayLabel": "Fulltext", "note": "free"}).text = chapter_url
        elif not doi and not is_doi_url(landing_url):
            # Create <location> with landing_page_url if there is no DOI
            if primary_location.get("is_oa", False) is True:
                location_elem = ET.SubElement(mods, "location")
                ET.SubElement(location_elem, "url", {"displayLabel": "Fulltext", "note": "free"}).text = primary_location.get("landing_page_url", "")
            else:
                location_elem = ET.SubElement(mods, "location")
                ET.SubElement(location_elem, "url", {"displayLabel": "Fulltext"}).text = primary_location.get("landing_page_url", "")

        if is_chapter:
            ET.SubElement(mods, "typeOfResource").text = "text"

        if is_series and (source.get("display_name") or issn):
            series_elem = ET.SubElement(mods, "relatedItem", {"type": "series"})
            if source.get("display_name"):
                title_info_elem = ET.SubElement(series_elem, "titleInfo")
                ET.SubElement(title_info_elem, "title").text = source["display_name"]
            if issn and isinstance(issn, str):
                ET.SubElement(series_elem, "identifier", {"type": "issn"}).text = issn

        # Add related item
        related_item_elem = ET.SubElement(mods, "relatedItem", {"type": "host"})

        # Check if "source" and "display_name" exist and are not None
        display_name = source.get("display_name", None) if source and not is_series else None

        if parent_work:
            display_name = parent_work.get("title") or parent_work.get("display_name") or display_name

        if display_name:
            title_info_elem = ET.SubElement(related_item_elem, "titleInfo")
            if is_conference_paper and parent_work and ":" in display_name:
                title, subtitle = map(str.strip, display_name.split(":", 1))
                ET.SubElement(title_info_elem, "title").text = title
                ET.SubElement(title_info_elem, "subTitle").text = subtitle
            else:
                ET.SubElement(title_info_elem, "title").text = display_name

        # Use issn in the related item section
        if issn and isinstance(issn, str) and not is_series:
            ET.SubElement(related_item_elem, "identifier", {"type": "issn"}).text = issn

        # Access the "biblio" object
        biblio = json_data.get("biblio", {})
        if not is_chapter or any(biblio.get(field) for field in ("volume", "issue", "first_page", "last_page")):
            part_elem = ET.SubElement(related_item_elem, "part")

        # Extract volume, issue, first_page, and last_page from "biblio"
        volume = biblio.get("volume", "")
        if volume:
            detailv_elem = ET.SubElement(part_elem, "detail", {"type": "volume"})
            ET.SubElement(detailv_elem, "number").text = volume

        issue = biblio.get("issue", "")
        if issue:
            detaili_elem = ET.SubElement(part_elem, "detail", {"type": "issue"})
            ET.SubElement(detaili_elem, "number").text = issue

        page_start = biblio.get("first_page", "")
        page_end = biblio.get("last_page", "")
        if page_start or page_end:
            extent_elem = ET.SubElement(part_elem, "extent")
            if page_start:
                ET.SubElement(extent_elem, "start").text = page_start
            if page_end:
                ET.SubElement(extent_elem, "end").text = page_end
       

        if primary_location_raw_type in ["journal-article", "article-journal", "Article in journal", "Article, other", "Article, other scientific","Article, peer reviewed scientific","contributiontojournal/article",
                                         "contributiontoperiodical/newspaperarticle","contributionToPeriodical","info:eu-repo/semantics/article","journal article","Journal Item","journalArticle","Article, book review",
                                         "Article, review","Article, review peer-reviewed scientific"] and not biblio.get("volume") and not biblio.get("issue"):
            ET.SubElement(mods, "note", {"type": "publicationStatus", "lang": "eng"}).text = "Epub ahead of print"    

        # Add SDG information
        sdgs = json_data.get("sustainable_development_goals", [])
        if sdgs:
            for sdg in sdgs:
                sdg_id = sdg.get("id", "")
                sdg_number = sdg_id.split('/')[-1]
                sdg_name = sdg.get("display_name", "")
                if sdg_number and sdg_name:
                    ET.SubElement(mods, "note", {"type": "sustainableDevelopment"}).text = f"{sdg_number} {sdg_name}"

        # Add funding information
        funders = json_data.get("funders", [])
        if funders:
            for funder in funders:
                funder_name = funder.get("display_name", "")
                if funder_name:
                    ET.SubElement(mods, "note", {"type": "funder"}).text = funder_name

        
    # Write the XML to a file
    tree = ET.ElementTree(mods_collection)
    tree.write(output_file, encoding="utf-8", xml_declaration=True)
    print(f"XML file saved to {output_file}")

if __name__ == "__main__":

    # Check if command-line arguments are provided
    if len(sys.argv) < 3:
        print(f"No input or output file provided. Using default input file 'openalex_records.json' and output file 'openalex.xml'.")
        input_file = "openalex_records.json"  # Default input file
        output_file = f"openalex.xml"  # Default output file with today's date
    else:
        input_file = sys.argv[1]
        output_file = sys.argv[2]

    # Load the JSON data from the input file
    try:
        with open(input_file, "r", encoding="utf-8") as file:
            json_data = json.load(file)
    except FileNotFoundError:
        print(f"Error: The file '{input_file}' was not found.")
        sys.exit(1)

    try:
        enrich_parent_works(json_data)
    except (requests.exceptions.RequestException, ValueError) as e:
        print(f"Error fetching parent works: {e}", file=sys.stderr)
        sys.exit(1)

    # Convert JSON to XML
    json_to_xml(json_data, output_file)