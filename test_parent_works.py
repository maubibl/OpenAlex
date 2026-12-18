import copy
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import requests

import importOpenAlex
import transOA


NS = {"mods": "http://www.loc.gov/mods/v3"}
PARENT = {
    "id": "https://openalex.org/W123",
    "type": "book",
    "title": "The parent book",
    "ids": {"isbn": ["9780000000001", "9780000000002"]},
}
CHAPTER = {
    "id": "https://openalex.org/W456",
    "type": "book-chapter",
    "title": "The chapter: A subtitle",
    "doi": "https://doi.org/10.1/chapter",
    "primary_location": {
        "raw_type": "book-chapter",
        "source": {"display_name": "Old source title"},
        "is_oa": True,
        "landing_page_url": "https://doi.org/10.1/chapter",
    },
    "parent_works": [{"id": PARENT["id"], "link_type": "subwork"}],
}


class ParentWorkTests(unittest.TestCase):
    def test_openalex_conference_type_overrides_book_chapter_raw_type(self):
        conference = copy.deepcopy(CHAPTER)
        conference["type"] = "conference-paper"
        conference["_parent_work_records"] = [PARENT]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output.xml"
            transOA.json_to_xml([conference], output)
            record = ET.parse(output).getroot().find("mods:mods", NS)
        self.assertEqual(record.findtext("mods:genre[@type='publicationTypeCode']", namespaces=NS), "conferencePaper")
        self.assertEqual(record.findtext("mods:genre[@authority='kev']", namespaces=NS), "proceeding")
        self.assertEqual(record.findtext("mods:genre[@type='contentTypeCode']", namespaces=NS), "refereed")
        self.assertIsNone(record.find("mods:genre[@authority='svep']", NS))
        self.assertEqual(record.findall("mods:identifier[@type='isbn']", NS), [])
        self.assertEqual(
            record.findtext("mods:relatedItem/mods:titleInfo/mods:title", namespaces=NS),
            "The parent book",
        )

    def test_conference_parent_is_host_and_book_series_is_series(self):
        conference = copy.deepcopy(CHAPTER)
        conference["type"] = "conference-paper"
        conference["primary_location"]["source"] = {
            "type": "book series",
            "display_name": "A book series",
            "issn_l": "0302-9743",
            "issn": ["0302-9743", "1611-3349"],
        }
        conference["biblio"] = {"first_page": "476", "last_page": "484"}
        conference["_parent_work_records"] = [{
            "id": PARENT["id"],
            "type": "conference-paper",
            "title": "Conference proceedings: Details of the conference",
        }]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output.xml"
            transOA.json_to_xml([conference], output)
            record = ET.parse(output).getroot().find("mods:mods", NS)
        series = record.find("mods:relatedItem[@type='series']", NS)
        host = record.find("mods:relatedItem[@type='host']", NS)
        self.assertEqual(series.findtext("mods:titleInfo/mods:title", namespaces=NS), "A book series")
        self.assertEqual(series.findtext("mods:identifier[@type='issn']", namespaces=NS), "0302-9743")
        self.assertIsNone(series.find("mods:identifier[@type='eissn']", NS))
        self.assertEqual(host.findtext("mods:titleInfo/mods:title", namespaces=NS), "Conference proceedings")
        self.assertEqual(host.findtext("mods:titleInfo/mods:subTitle", namespaces=NS), "Details of the conference")
        self.assertEqual(host.findtext("mods:part/mods:extent/mods:start", namespaces=NS), "476")
        self.assertEqual(host.findtext("mods:part/mods:extent/mods:end", namespaces=NS), "484")
        self.assertEqual(host.findall("mods:identifier[@type='issn']", NS), [])
        self.assertEqual(record.findall("mods:identifier[@type='issn']", NS), [])

    def test_book_series_without_parent_has_no_invented_host_title(self):
        conference = copy.deepcopy(CHAPTER)
        conference["type"] = "conference-paper"
        conference["primary_location"]["source"] = {"type": "book series", "display_name": "A book series"}
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output.xml"
            transOA.json_to_xml([conference], output)
            record = ET.parse(output).getroot().find("mods:mods", NS)
        self.assertEqual(
            record.findtext("mods:relatedItem[@type='series']/mods:titleInfo/mods:title", namespaces=NS),
            "A book series",
        )
        self.assertIsNone(record.find("mods:relatedItem[@type='host']/mods:titleInfo", NS))

    def test_conference_with_non_series_source_keeps_issn(self):
        conference = copy.deepcopy(CHAPTER)
        conference["type"] = "conference-paper"
        conference["primary_location"]["source"] = {
            "type": "journal", "display_name": "A journal", "issn_l": "1234-5678",
        }
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output.xml"
            transOA.json_to_xml([conference], output)
            record = ET.parse(output).getroot().find("mods:mods", NS)
        self.assertIsNone(record.find("mods:relatedItem[@type='series']", NS))
        self.assertEqual(record.findtext("mods:identifier[@type='issn']", namespaces=NS), "1234-5678")
        self.assertEqual(
            record.findtext("mods:relatedItem[@type='host']/mods:titleInfo/mods:title", namespaces=NS),
            "A journal",
        )

    def test_openalex_conference_type_without_raw_type(self):
        conference = copy.deepcopy(CHAPTER)
        conference["type"] = "conference-paper"
        conference["primary_location"].pop("raw_type")
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output.xml"
            transOA.json_to_xml([conference], output)
            record = ET.parse(output).getroot().find("mods:mods", NS)
        self.assertEqual(record.findtext("mods:genre[@type='publicationTypeCode']", namespaces=NS), "conferencePaper")
        self.assertEqual(record.findtext("mods:genre[@type='contentTypeCode']", namespaces=NS), "refereed")

    def test_existing_conference_raw_type_mappings(self):
        for raw_type, content_type in (
            ("proceedings-article", "refereed"),
            ("Conference Paper, other", "science"),
            ("Conference Meeting Abstract", "science"),
        ):
            for work_type in ("book-chapter", "conference-paper"):
                with self.subTest(raw_type=raw_type, work_type=work_type):
                    conference = copy.deepcopy(CHAPTER)
                    conference["type"] = work_type
                    conference["primary_location"]["raw_type"] = raw_type
                    conference["_parent_work_records"] = [PARENT]
                    with tempfile.TemporaryDirectory() as directory:
                        output = Path(directory) / "output.xml"
                        transOA.json_to_xml([conference], output)
                        record = ET.parse(output).getroot().find("mods:mods", NS)
                    self.assertEqual(record.findtext("mods:genre[@type='publicationTypeCode']", namespaces=NS), "conferencePaper")
                    self.assertEqual(record.findtext("mods:genre[@type='contentTypeCode']", namespaces=NS), content_type)
                    self.assertEqual(record.findall("mods:identifier[@type='isbn']", NS), [])

    def test_fetch_cache_and_host_metadata(self):
        chapters = [copy.deepcopy(CHAPTER), copy.deepcopy(CHAPTER)]
        with patch("transOA.requests.get") as get:
            get.return_value.json.return_value = PARENT
            transOA.enrich_parent_works(chapters)
            transOA.enrich_parent_works(chapters)
        get.assert_called_once()

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output.xml"
            transOA.json_to_xml(chapters, output)
            records = ET.parse(output).getroot().findall("mods:mods", NS)
        for record in records:
            self.assertEqual(record.findtext("mods:titleInfo/mods:title", namespaces=NS), "The chapter: A subtitle")
            self.assertIsNone(record.find("mods:titleInfo/mods:subTitle", NS))
            self.assertEqual(
                record.findtext("mods:relatedItem/mods:titleInfo/mods:title", namespaces=NS),
                "The parent book",
            )
            self.assertEqual(
                [item.text for item in record.findall("mods:identifier[@type='isbn']", NS)],
                PARENT["ids"]["isbn"],
            )
            self.assertEqual(record.findall("mods:relatedItem/mods:identifier[@type='isbn']", NS), [])
            self.assertEqual(record.findtext("mods:identifier[@type='doi']", namespaces=NS), "10.1/chapter")
            self.assertIsNone(record.find("mods:location", NS))
            self.assertEqual(record.findtext("mods:typeOfResource", namespaces=NS), "text")
            self.assertEqual(record.findtext("mods:genre[@authority='svep']", namespaces=NS), "kap")
            self.assertIsNone(record.find("mods:relatedItem/mods:part", NS))

    def test_locations_skip_doi_urls_but_keep_other_urls(self):
        cases = [
            ("https://doi.org/10.1/chapter", "https://example.org/paper.pdf", "https://example.org/paper.pdf"),
            ("https://example.org/paper", "https://doi.org/10.1/chapter", "https://example.org/paper"),
            ("https://DX.DOI.ORG/10.1/chapter", None, None),
        ]
        for landing, pdf, expected in cases:
            with self.subTest(landing=landing, pdf=pdf):
                chapter = copy.deepcopy(CHAPTER)
                chapter["primary_location"]["landing_page_url"] = landing
                chapter["primary_location"]["pdf_url"] = pdf
                with tempfile.TemporaryDirectory() as directory:
                    output = Path(directory) / "output.xml"
                    transOA.json_to_xml([chapter], output)
                    record = ET.parse(output).getroot().find("mods:mods", NS)
                self.assertEqual(record.findtext("mods:location/mods:url", namespaces=NS), expected)
                self.assertEqual(record.findtext("mods:identifier[@type='doi']", namespaces=NS), "10.1/chapter")
                if expected:
                    self.assertEqual(record.find("mods:location/mods:url", NS).get("note"), "free")
                else:
                    self.assertIsNone(record.find("mods:location", NS))

    def test_record_without_doi_does_not_emit_doi_resolver_url(self):
        chapter = copy.deepcopy(CHAPTER)
        chapter["doi"] = None
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output.xml"
            transOA.json_to_xml([chapter], output)
            record = ET.parse(output).getroot().find("mods:mods", NS)
        self.assertIsNone(record.find("mods:location", NS))

    def test_non_chapter_without_doi_keeps_non_doi_landing_page(self):
        article = copy.deepcopy(CHAPTER)
        article["type"] = "article"
        article["doi"] = None
        article["primary_location"]["raw_type"] = "journal-article"
        article["primary_location"]["landing_page_url"] = "https://example.org/article"
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output.xml"
            transOA.json_to_xml([article], output)
            record = ET.parse(output).getroot().find("mods:mods", NS)
        self.assertEqual(record.findtext("mods:location/mods:url", namespaces=NS), "https://example.org/article")

    def test_unrelated_parent_does_not_replace_host(self):
        chapter = copy.deepcopy(CHAPTER)
        chapter["parent_works"][0]["link_type"] = "other"
        chapter["_parent_work_records"] = [PARENT]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output.xml"
            transOA.json_to_xml([chapter], output)
            record = ET.parse(output).getroot().find("mods:mods", NS)
        self.assertEqual(
            record.findtext("mods:relatedItem/mods:titleInfo/mods:title", namespaces=NS),
            "Old source title",
        )
        self.assertEqual(record.findall("mods:relatedItem/mods:identifier[@type='isbn']", NS), [])
        self.assertEqual(record.findall("mods:identifier[@type='isbn']", NS), [])

    def test_chapter_pages_and_non_open_access(self):
        chapter = copy.deepcopy(CHAPTER)
        chapter["primary_location"]["is_oa"] = False
        chapter["primary_location"].pop("raw_type")
        chapter["biblio"] = {"first_page": "103", "last_page": "119"}
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output.xml"
            transOA.json_to_xml([chapter], output)
            record = ET.parse(output).getroot().find("mods:mods", NS)
        self.assertEqual(record.findtext("mods:genre[@type='publicationTypeCode']", namespaces=NS), "chapter")
        self.assertEqual(record.findtext("mods:relatedItem/mods:part/mods:extent/mods:start", namespaces=NS), "103")
        self.assertEqual(record.findtext("mods:relatedItem/mods:part/mods:extent/mods:end", namespaces=NS), "119")
        self.assertIsNone(record.find("mods:location", NS))

    def test_record_without_parent_keeps_existing_host(self):
        record = copy.deepcopy(CHAPTER)
        record.pop("parent_works")
        with patch("transOA.requests.get") as get:
            transOA.enrich_parent_works([record])
            get.assert_not_called()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output.xml"
            transOA.json_to_xml([record], output)
            host = ET.parse(output).getroot().find("mods:mods/mods:relatedItem", NS)
        self.assertEqual(host.findtext("mods:titleInfo/mods:title", namespaces=NS), "Old source title")

    def test_main_fetch_saves_enriched_data_and_fails_on_parent_error(self):
        with tempfile.TemporaryDirectory() as directory, patch("requests.get") as get:
            output = Path(directory) / "records.json"
            get.return_value.json.side_effect = [copy.deepcopy(CHAPTER), PARENT]
            importOpenAlex.fetch_openalex_records(["W456"], [], output)
            saved = json.loads(output.read_text())
            self.assertEqual(saved[0]["_parent_work_records"], [PARENT])

            get.reset_mock()
            get.return_value.json.side_effect = [copy.deepcopy(CHAPTER)]
            get.return_value.raise_for_status.side_effect = [None, requests.HTTPError("parent unavailable")]
            with self.assertRaisesRegex(RuntimeError, "parent unavailable"):
                importOpenAlex.fetch_openalex_records(["W456"], [], output)
            self.assertEqual(json.loads(output.read_text()), saved)

    def test_invalid_parent_id_is_rejected(self):
        chapter = copy.deepcopy(CHAPTER)
        chapter["parent_works"][0]["id"] = "https://example.com/W123"
        with patch("transOA.requests.get") as get:
            with self.assertRaisesRegex(ValueError, "Invalid parent work ID"):
                transOA.enrich_parent_works([chapter])
            get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
