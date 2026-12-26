"""Schema markup from facts and pages: vocabulary, value formats, policies, page reading and the script."""
import contextlib
import csv
import io
import json
import os
import re
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from support import ROOT, FixtureSite, codes, html, html_record, jsonld, load_script, page
from tseo import vocabulary as words
from tseo.common import InputError
from tseo.schema_builder import (HINTS, SHEETS, SHORT, ask_for, assemble, build, check, entities, existing_facts, fact_sheet, find_path, match_member, overview, page_facts,
                                 parse_duration, parse_hours, parse_moment, parse_number, read_cell, read_zone, script, split_currency, unseen)
from tseo.structured_data import analyze_structured_data, rule_type, rules

SITE = "https://www.example.com"
SCRIPT = "structured-data/generate_jsonld.py"
DATA = ROOT / "examples" / "data"
ADDRESS = {"street": "Musterstrasse 12", "postal_code": "10115", "city": "Berlin", "country": "DE"}
FUTURE = (date.today() + timedelta(days=90)).isoformat()
SAMPLES = {
    "Organization": {"name": "Example Workshop", "legal_name": "Example Workshop GmbH", "url": SITE + "/", "logo": "/img/logo.png", "description": "Handmade boots.", "phone": "+49 30 23125 014",
                     "email": "service@example.com", **ADDRESS, "profiles": ["https://www.linkedin.com/company/example"]},
    "ShoeStore": {"name": "Workshop Berlin", "url": SITE + "/berlin", "image": "/store.jpg", "phone": "+49 30 23125 014", **ADDRESS, "latitude": "52.53041", "longitude": 13.38432,
                  "opening_hours": ["Mon-Fri 10:00-19:00", "Sat 10am-4pm"], "closed": "2026-12-25/2026-12-26", "price_range": "\u20ac\u20ac"},
    "WebSite": {"name": "Example Workshop", "alternate_name": "EW", "url": SITE + "/"},
    "WebPage": {"name": "Handmade boots", "url": SITE + "/", "language": "en"},
    "BreadcrumbList": {"url": SITE + "/boots/x2", "breadcrumbs": [["Boots", "/boots/"], ["Trail Boot X2"]]},
    "Service": {"name": "Boot repair", "service_type": "Shoe repair", "url": SITE + "/repair", "provider": "Example Workshop", "area": "Berlin"},
    "BlogPosting": {"headline": "How often?", "url": SITE + "/blog/wax", "image": ["/a.jpg", "/b.jpg"], "published": "2026-03-04 09:00", "modified": "2026-11-18T10:30:00+01:00",
                    "author": "Maya Lind", "author_url": "/team/maya", "publisher": "Example Workshop"},
    "Person": {"name": "Maya Lind", "url": SITE + "/team/maya", "job_title": "Shoemaker", "works_for": "Example Workshop"},
    "ProfilePage": {"name": "Maya Lind", "url": SITE + "/team/maya", "image": "/m.jpg", "job_title": "Shoemaker", "date_created": "2024-02-12"},
    "VideoObject": {"name": "How to wax", "url": SITE + "/care", "thumbnail": "/v.jpg", "uploaded": "4 March 2026", "duration": "4 min 12 s", "file": "/v.mp4", "description": "Cleaning.",
                    "clips": [{"name": "Cleaning", "start": 15, "end": 80, "url": "/care?t=15"}]},
    "ImageObject": {"file": SITE + "/w.jpg", "creator": "Jonas Weber", "license": SITE + "/licence/", "license_page": SITE + "/licence/#request"},
    "Recipe": {"name": "Lentil stew", "url": SITE + "/stew", "image": "/l.jpg", "author": "Maya Lind", "published": "2026-01-15", "prep_time": "15 min", "cook_time": "40 min",
               "total_time": "55 min", "servings": "4 servings", "calories": 390, "category": "Main course", "cuisine": "German", "ingredients": ["300 g lentils", "3 carrots"],
               "steps": ["Fry the onion.", {"name": "Simmer", "text": "Simmer for 35 minutes."}]},
    "Course": {"name": "Repair basics", "description": "Change soles.", "url": SITE + "/courses/repair", "provider": "Example Workshop"},
    "ItemList": {"items": [{"type": "Course", "name": name, "description": name, "url": f"{SITE}/courses/#{name}", "provider": "EW"} for name in "abc"]},
    "Product": {"name": "Trail Boot X2", "url": SITE + "/x2", "image": ["/front.jpg", "/sole.jpg"], "description": "Waterproof.", "brand": "Example Workshop", "sku": "TBX2",
                "gtin": "9521234543213", "price": "189,00 \u20ac", "availability": "in stock", "condition": "new",
                "shipping": {"cost": 4.9, "currency": "EUR", "country": "DE", "handling_days": [0, 1], "transit_days": 3}, "returns": {"days": 30, "country": "DE", "method": "by mail", "fees": "free"},
                "rating": "4,6", "review_count": 87, "reviews": [{"author": "Lena K.", "rating": 5, "date": "2026-10-19", "text": "Dry feet."}]},
    "ProductGroup": {"name": "Trail Boot X2", "url": SITE + "/x2", "brand": "Example Workshop", "group_id": "TBX2", "varies_by": ["color", "size"],
                     "variants": [{"name": "Brown 42", "sku": "B42", "color": "brown", "size": "42", "image": "/b.jpg", "price": 189, "currency": "EUR", "availability": "in stock"},
                                  {"name": "Black 43", "sku": "B43", "color": "black", "size": "43", "image": "/k.jpg", "price": 179, "currency": "eur", "availability": "sold out"}]},
    "MobileApplication": {"name": "Boot Size Finder", "url": SITE + "/app", "operating_system": "Android, iOS", "application_category": "UtilitiesApplication", "price": 0, "currency": "EUR",
                          "rating": 4.3, "rating_count": 1250},
    "Event": {"name": "Workshop", "url": SITE + "/w", "description": "Repair.", "image": "/w.jpg", "start": "2027-05-08T10:00+02:00", "end": "2027-05-08T16:00+02:00", "place": "Workshop Berlin",
              **ADDRESS, "status": "scheduled", "mode": "offline", "price": 45, "currency": "EUR", "availability": "in stock", "ticket_url": "/w", "organizer": "Example Workshop",
              "performer": {"type": "PerformingGroup", "name": "The Band"}},
    "JobPosting": {"title": "Shoemaker", "url": SITE + "/jobs/1", "description": "<p>You repair boots.</p>", "posted": "2026-12-01", "valid_until": FUTURE, "employment_type": ["full time", "part-time"],
                   "company": "Example Workshop", "company_url": SITE + "/", **ADDRESS, "salary_min": 2900, "salary_max": 3400, "salary_currency": "EUR", "salary_unit": "month", "job_id": "007",
                   "direct_apply": "yes"},
    "Review": {"item": {"type": "Book", "name": "Boots"}, "rating": 4, "author": "Maya Lind", "text": "Good.", "date": "2026-10-19"},
    "AggregateRating": {"item": {"type": "Book", "name": "Boots"}, "rating": 4.5, "rating_count": 12},
    "FAQPage": {"url": SITE + "/faq", "faq": [["Do you ship?", "Yes."], {"question": "Returns?", "answer": "30 days."}]},
}


def draft_of(kind, facts, zone="+01:00", **more):
    return build(kind, [("data", facts)], zone=read_zone(zone) if zone else None, **more)


def result_of(draft, **more):
    return check(assemble([draft]), draft.url, **more)


class VocabularyTests(unittest.TestCase):
    def test_release_and_size(self):
        data = words.vocabulary()
        self.assertRegex(data["version"], r"^\d+\.\d+$")
        self.assertIn("ShareAlike", data["licence"])
        self.assertGreater(len(data["types"]), 800)
        self.assertGreater(len(data["properties"]), 1400)

    def test_inheritance(self):
        self.assertEqual(words.lineage("ShoeStore")[:3], ("ShoeStore", "Store", "LocalBusiness"))
        self.assertTrue(words.is_a("Hotel", "LocalBusiness"))
        self.assertFalse(words.is_a("Product", "CreativeWork"))
        self.assertIn("name", words.properties_of("Offer"))
        self.assertNotIn("price", words.properties_of("Product"))

    def test_every_name_in_the_rules_exists(self):
        """The requirements of Google that this toolkit stores use names that Schema.org defines."""
        for kind, spec in rules()["types"].items():
            self.assertTrue(words.is_type(kind), kind)
            for feature in spec["features"]:
                for wanted in [*feature["required"], *feature["recommended"]]:
                    for name in re.split(r"[.|]", wanted):
                        self.assertTrue(words.is_property(name), f"{kind}: {name}")
        for name in rules()["valid_without_rich_result"]:
            self.assertTrue(words.is_type(name), name)

    def test_unknown_names(self):
        found = words.unknown_names({"@type": "Product", "aggregaterating": 1, "price": 1, "name": "x", "gs1:code": 1}, ["Product"])
        self.assertEqual(found, ["property aggregaterating does not exist; did you mean aggregateRating?",
                                 "property price is not defined for Product, only for DonateAction, Offer, PriceSpecification, TradeAction"])
        self.assertEqual(words.unknown_names({"name": "x"}, ["Localbusiness"]), ["type Localbusiness does not exist; did you mean LocalBusiness?"])
        self.assertEqual(words.unknown_names({"target": "x", "startOffset-input": "required"}, ["SeekToAction"]), [])

    def test_validator_reports_unknown_names(self):
        def found(context):
            record = html_record(SITE + "/", page("x", head=jsonld({"@context": context, "@type": "Organization", "name": "x", "adress": "y"})))
            return analyze_structured_data([record])[1]
        issue = next(item for item in found("https://schema.org") if item["code"] == "schema_unknown_term")
        self.assertIn("did you mean address?", issue["evidence"][0]["observed"])
        self.assertNotIn("schema_unknown_term", codes(found({"@vocab": "https://schema.org/", "adress": "https://example.com/adress"})))

    def test_all_business_types_follow_the_business_rules(self):
        self.assertEqual((rule_type("Casino"), rule_type("Airline"), rule_type("Hotel"), rule_type("TechArticle")), ("LocalBusiness", "Organization", "LocalBusiness", None))


class ValueTests(unittest.TestCase):
    def refuses(self, function, *arguments):
        with self.assertRaises(ValueError) as caught:
            function(*arguments)
        return str(caught.exception)

    def test_numbers(self):
        for text, value in {"1299": 1299, "1,299.00": 1299, "1.299,00": 1299, "12,5": 12.5, "0.999": 0.999, "1\u00a0299,00": 1299, "1'299.00": 1299, "1.299.000": 1299000, "-3": -3}.items():
            self.assertEqual(parse_number(text), value, text)
        self.assertIn("1299 or 1.299", self.refuses(parse_number, "1.299"))
        for text in ("abc", "1,2,3.4.5", "", "12 EUR", True):
            self.refuses(parse_number, text)

    def test_currencies(self):
        self.assertEqual(split_currency("189,00 \u20ac"), ("189,00", "EUR"))
        self.assertEqual(split_currency("GBP 20"), ("20", "GBP"))
        self.assertEqual(split_currency("$20"), ("$20", None))

    def test_durations(self):
        for text, value in {"45 min": "PT45M", "1 h 30 min": "PT1H30M", "1 hour and 5 minutes": "PT1H5M", "2 days": "P2D", "PT4M12S": "PT4M12S"}.items():
            self.assertEqual(parse_duration(text), value)
        for text in ("90", "4:12", "1.5 h", "soon"):
            self.refuses(parse_duration, text)

    def test_dates(self):
        zone = read_zone("+01:00")
        self.assertEqual(parse_moment("2026-12-31", None), "2026-12-31")
        self.assertEqual(parse_moment("2026-12-31 18:00", zone), "2026-12-31T18:00:00+01:00")
        self.assertEqual(parse_moment("2026-12-31T18:00:00Z", None), "2026-12-31T18:00:00+00:00")
        self.assertEqual(parse_moment("2026-12-31T18:00+0530", None), "2026-12-31T18:00:00+05:30")
        self.assertEqual((parse_moment("4 March 2026", None), parse_moment("31.12.2026", None)), ("2026-03-04", "2026-12-31"))
        self.assertIn("no UTC offset", self.refuses(parse_moment, "2026-12-31 18:00", None))
        self.assertIn("two different days", self.refuses(parse_moment, "05/08/2027", zone))
        self.refuses(parse_moment, "2026-02-30", zone)
        with self.assertRaises(InputError):
            read_zone("Atlantis/Capital")

    def test_opening_hours(self):
        self.assertEqual(parse_hours("Mon-Fri 10:00-19:00")[0], {"dayOfWeek": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"], "opens": "10:00", "closes": "19:00"})
        self.assertEqual([(entry["opens"], entry["closes"]) for entry in parse_hours("Sat 9-12, 14-18")], [("09:00", "12:00"), ("14:00", "18:00")])
        self.assertEqual(parse_hours("Sun closed")[0]["closes"], "00:00")
        self.assertEqual(parse_hours("Fri-Mon 9am to 5:30pm")[0]["dayOfWeek"], ["Friday", "Saturday", "Sunday", "Monday"])
        for text in ("Mon-Fri", "Mon-Fry 9-17", "Mon 25:00-26:00", "always"):
            self.refuses(parse_hours, text)

    def test_enumerations(self):
        for text, enumeration, value in (("in stock", "ItemAvailability", "InStock"), ("https://schema.org/PreOrder", "ItemAvailability", "PreOrder"), ("new", "OfferItemCondition", "NewCondition"),
                                         ("scheduled", "EventStatusType", "EventScheduled"), ("rescheduled", "EventStatusType", "EventRescheduled"), ("by mail", "ReturnMethodEnumeration", "ReturnByMail"),
                                         ("free", "ReturnFeesEnumeration", "FreeReturn"), ("offline", "EventAttendanceModeEnumeration", "OfflineEventAttendanceMode")):
            self.assertEqual(match_member(text, enumeration), value, text)
        self.assertIsNone(match_member("maybe", "ItemAvailability"))
        self.assertIsNone(match_member("order", "ItemAvailability"), "matches several values")


class BuildTests(unittest.TestCase):
    def test_every_type_meets_the_requirements(self):
        """Complete facts give markup without gaps, wrong values or unknown names, for each type with a fact sheet."""
        self.assertEqual([kind for kind in SHEETS if not any(words.is_a(sample, kind) for sample in SAMPLES)], [])
        for kind, facts in SAMPLES.items():
            with self.subTest(kind):
                draft = draft_of(kind, facts)
                result = result_of(draft)
                self.assertEqual((draft.problems, result["missing"], result["faults"], result["refused"]), ([], [], [], []))
                self.assertEqual({value for value in result["features"].values()} - {"requirements met", "ok"}, set())
                self.assertEqual(bool(result["features"]), rule_type(kind) is not None)

    def test_values_are_in_the_documented_form(self):
        product = draft_of("Product", SAMPLES["Product"]).node
        offer = product["offers"]
        self.assertEqual((offer["price"], offer["priceCurrency"], offer["availability"], offer["itemCondition"]), (189, "EUR", "https://schema.org/InStock", "https://schema.org/NewCondition"))
        self.assertEqual(offer["shippingDetails"]["deliveryTime"]["transitTime"], {"@type": "QuantitativeValue", "minValue": 3, "maxValue": 3, "unitCode": "DAY"})
        self.assertEqual((offer["hasMerchantReturnPolicy"]["merchantReturnDays"], offer["hasMerchantReturnPolicy"]["returnFees"]), (30, "https://schema.org/FreeReturn"))
        self.assertEqual((product["image"][0], offer["url"], product["aggregateRating"]["ratingValue"]), (SITE + "/front.jpg", SITE + "/x2", 4.6))
        job = draft_of("JobPosting", SAMPLES["JobPosting"]).node
        self.assertEqual((job["employmentType"], job["directApply"], job["description"]), (["FULL_TIME", "PART_TIME"], True, "<p>You repair boots.</p>"))
        self.assertEqual(job["identifier"], {"@type": "PropertyValue", "name": "Example Workshop", "value": "007"})
        self.assertEqual(job["baseSalary"]["value"]["unitText"], "MONTH")
        post = draft_of("BlogPosting", SAMPLES["BlogPosting"]).node
        self.assertEqual((post["datePublished"], post["author"], post["mainEntityOfPage"]),
                         ("2026-03-04T09:00:00+01:00", {"@type": "Person", "name": "Maya Lind", "url": SITE + "/team/maya"}, SITE + "/blog/wax"))
        store = draft_of("ShoeStore", SAMPLES["ShoeStore"]).node
        self.assertEqual(store["openingHoursSpecification"][-1], {"@type": "OpeningHoursSpecification", "opens": "00:00", "closes": "00:00", "validFrom": "2026-12-25", "validThrough": "2026-12-26"})
        self.assertEqual(draft_of("Recipe", SAMPLES["Recipe"]).node["nutrition"]["calories"], "390 calories")
        self.assertEqual(draft_of("Person", SAMPLES["Person"]).node["worksFor"], {"@type": "Organization", "name": "Example Workshop"})

    def test_schema_names_and_paths_work_as_well(self):
        long = draft_of("Product", {"name": "Boot", "url": SITE + "/x", "offers": {"@type": "Offer", "price": "20.00", "priceCurrency": "EUR"}, "date_modified": None}).node
        path = draft_of("Product", {"name": "Boot", "url": SITE + "/x", "offers.price": 20, "offers.priceCurrency": "EUR"}).node
        self.assertEqual(long["offers"], path["offers"])
        several = draft_of("Product", {"name": "Boot", "url": SITE + "/x", "offers": {"low_price": 10, "high_price": 20, "currency": "EUR", "offer_count": 3}}).node
        self.assertEqual((several["offers"]["@type"], several["offers"]["lowPrice"]), ("AggregateOffer", 10))
        self.assertEqual(draft_of("Vehicle", {"name": "Van", "url": SITE + "/van", "fuel_type": "Diesel"}).node["fuelType"], "Diesel")

    def test_unreadable_facts_are_named_and_left_out(self):
        for facts, message in (({"price": "1.299", "currency": "EUR"}, "can mean 1299 or 1.299"), ({"price": "$20"}, "several currencies"), ({"prise": 3}, "did you mean price?"),
                               ({"priceCurrency": "EUR"}, "does not define priceCurrency for Product"), ({"availability": "maybe"}, "use one of BackOrder"), ({"price": "20 EUR", "currency": "USD"}, "given twice"),
                               ({"image": "ftp://x/a.jpg"}, "not a complete web address"), ({"brand": "TBD"}, "placeholder"), ({"brand": "<insert brand>"}, "placeholder"),
                               ({"offers": {"type": "Ofer", "price": 1}}, "did you mean Offer?"), ({"brand": {"type": "Person", "name": "x"}}, "does not fit"),
                               ({"varies_by": "color"}, "only for ProductGroup"), ({"returns": {"days": 3, "land": "DE"}}, "unknown: land"), ({"currency": "Euro"}, "not a currency code")):
            with self.subTest(facts):
                draft = draft_of("Product", {"name": "Boot", "url": SITE + "/x", **facts})
                self.assertTrue(any(message in text for text in draft.problems), draft.problems)
        self.assertIn("did you mean Product?", str(self.failure("Produkt", {"name": "x"})))
        self.assertIn("relative addresses need", draft_of("Product", {"name": "Boot", "image": "a.jpg"}).problems[0])
        self.assertIn("separate facts", draft_of("Dentist", {"name": "x", "url": SITE, "address": "Musterstrasse 12, Berlin"}).problems[0])

    def failure(self, kind, facts):
        with self.assertRaises(InputError) as caught:
            draft_of(kind, facts)
        return caught.exception

    def test_nothing_is_invented(self):
        """Every value in the markup comes from a fact, the address of the page or the vocabulary."""
        draft = draft_of("Product", {"name": "Boot", "url": SITE + "/x"})
        self.assertEqual(draft.node, {"@type": "Product", "name": "Boot", "url": SITE + "/x"})
        self.assertEqual([ask_for(kind, gap) for kind, gap in result_of(draft)["missing"]], ["(price, currency) or (rating, review_count) or reviews"])
        self.assertEqual(draft_of("Event", {"name": None, "start": ""}).node, {"@type": "Event"})

    def test_assumptions_are_stated(self):
        self.assertTrue(any("taken as Person" in text for text in draft_of("Article", {"headline": "x", "url": SITE + "/a", "author": "The Editors"}).notes))
        self.assertEqual(draft_of("Article", {"headline": "x", "url": SITE + "/a", "author": {"type": "Organization", "name": "The Editors"}}).notes, [])
        self.assertTrue(any("daylight saving" in text for text in draft_of("Event", {"name": "x", "start": "2027-05-08 10:00"}).notes))
        self.assertTrue(any("ends on the next day" in text for text in draft_of("Dentist", {"name": "x", "opening_hours": "Mon 9-5"}).notes))
        self.assertTrue(any("country code" in text for text in draft_of("Dentist", {"name": "x", "phone": "030 23125014"}).notes))
        self.assertTrue(any("only the name" in text for text in draft_of("Article", {"headline": "x", "author": "by Maya Lind"}).notes))

    def test_policies(self):
        rated = draft_of("Dentist", {"name": "x", "url": SITE, **ADDRESS, "rating": 5, "review_count": 200})
        self.assertIn("about itself", result_of(rated)["refused"][0])
        self.assertEqual(result_of(rated, reviews_of_others=True)["refused"], [])
        self.assertIn("expired", result_of(draft_of("JobPosting", {**SAMPLES["JobPosting"], "valid_until": "2024-02-01"}))["refused"][0])
        self.assertTrue(any("no stars for Service" in text for text in draft_of("Service", {"name": "x", "rating": 5, "review_count": 3}).notes))
        self.assertTrue(any("2026-05-07" in text for text in draft_of("FAQPage", SAMPLES["FAQPage"]).notes))
        self.assertTrue(any("most specific type" in text for text in draft_of("LocalBusiness", {"name": "x"}).notes))
        self.assertTrue(any("at least three courses" in text for text in draft_of("ItemList", {"items": SAMPLES["ItemList"]["items"][:2]}).problems))
        self.assertIn("at least two", result_of(draft_of("BreadcrumbList", {"breadcrumbs": ["Home"]}))["faults"][0])
        self.assertTrue(result_of(draft_of("Product", {"name": "x", "url": SITE, "rating": 4.9, "review_count": 0}))["faults"])
        self.assertTrue(result_of(draft_of("Product", {"name": "x", "url": SITE, "rating": 4.9}))["missing"])

    def test_variants(self):
        self.assertTrue(any("Google supports color" in text for text in draft_of("ProductGroup", {"name": "x", "varies_by": "smell"}).problems))
        self.assertEqual(draft_of("ProductGroup", SAMPLES["ProductGroup"]).node["variesBy"], ["https://schema.org/color", "https://schema.org/size"])

    def test_remote_jobs(self):
        node = draft_of("JobPosting", {"title": "x", "description": "x", "posted": "2026-12-01", "company": "x", "remote": "yes", "applicant_country": "Germany"}).node
        self.assertEqual((node["jobLocationType"], node["applicantLocationRequirements"]), ("TELECOMMUTE", {"@type": "Country", "name": "Germany"}))
        self.assertNotIn("jobLocationType", draft_of("JobPosting", {"title": "x", "remote": "no"}).node)


class GraphTests(unittest.TestCase):
    def test_objects_of_one_page_refer_to_each_other(self):
        kinds = ("BlogPosting", "BreadcrumbList", "WebPage", "WebSite", "Organization")
        markup = assemble([draft_of(kind, {**SAMPLES[kind], "url": SITE + "/blog/wax"}) for kind in kinds])
        nodes = {node["@type"]: node for node in markup["@graph"]}
        self.assertEqual(list(nodes), ["Organization", "WebSite", "WebPage", "BreadcrumbList", "BlogPosting"])
        self.assertEqual(nodes["Organization"]["@id"], SITE + "/#organization")
        self.assertEqual(nodes["WebSite"]["publisher"], {"@id": SITE + "/#organization"})
        self.assertEqual((nodes["WebPage"]["breadcrumb"], nodes["WebPage"]["isPartOf"]), ({"@id": SITE + "/blog/wax#breadcrumblist"}, {"@id": SITE + "/#website"}))
        self.assertEqual(nodes["BlogPosting"]["publisher"], {"@id": SITE + "/#organization"}, "the same name becomes a reference")
        result = check(markup, SITE + "/blog/wax")
        self.assertEqual((result["missing"], result["faults"]), ([], []))

    def test_another_publisher_is_kept(self):
        markup = assemble([draft_of("Article", {"headline": "x", "url": SITE + "/a", "publisher": "Partner Ltd"}), draft_of("Organization", SAMPLES["Organization"])])
        self.assertEqual(markup["@graph"][1]["publisher"]["name"], "Partner Ltd")

    def test_text_cannot_leave_the_script_element(self):
        block = script(assemble([draft_of("Product", {"name": "</script><script>alert(1)</script>", "url": SITE + "/x", "description": "a < b & \"c\""})]))
        self.assertEqual(block.count("</script>"), 1)
        self.assertEqual(json.loads(re.search(r"\n(\{.*\})\n", block, re.S)[1])["description"], 'a < b & "c"')

    def test_gaps_name_the_object(self):
        markup = assemble([draft_of("Event", {"name": "x", "url": SITE + "/e"}), draft_of("Product", {"name": "x", "url": SITE + "/e", "reviews": [{"rating": 5}]})])
        gaps = [f"{kind}: {ask_for(kind, gap)}" for kind, gap in check(markup, SITE + "/e")["missing"]]
        self.assertIn("Event: start", gaps)
        self.assertIn("Product: author in reviews", gaps)


class PageTests(unittest.TestCase):
    PRODUCT = page("Trail Boot X2", head='<meta property="og:image" content="/front.jpg"><meta property="og:image" content="/second.jpg"><meta property="product:price:amount" content="189.00">'
                   '<meta property="product:price:currency" content="EUR"><meta property="product:availability" content="instock">',
                   body='<ul class="breadcrumb"><li><a href="/">Home</a></li><li><a href="/boots/">Boots</a></li><li>Trail Boot X2</li></ul><p>189,00 \u20ac, 4,6 of 5 from 1.250 ratings</p>')

    def test_facts_of_a_product_page(self):
        record = html_record(SITE + "/boots/x2", self.PRODUCT)
        facts = page_facts(record, "Product")
        self.assertEqual({name: facts[name] for name in ("name", "image", "price", "currency", "availability", "url")},
                         {"name": "Trail Boot X2", "image": "/front.jpg", "price": "189.00", "currency": "EUR", "availability": "instock", "url": SITE + "/boots/x2"})
        self.assertNotIn("description", facts, "the meta description is not visible on the page")
        self.assertEqual(page_facts(record, "BreadcrumbList"), {"breadcrumbs": [["Home", SITE + "/"], ["Boots", SITE + "/boots/"], ["Trail Boot X2", None]]})

    def test_facts_of_other_pages(self):
        home = html_record(SITE + "/about", page("About us", head='<meta property="og:site_name" content="Example Workshop"><meta property="article:published_time" content="2026-03-04T09:00:00+01:00">',
                                                body='<a href="tel:+493023125014">Call</a><a href="mailto:service@example.com?subject=x">Mail</a><a href="https://www.instagram.com/example">I</a>'
                                                '<a href="https://www.facebook.com/sharer?u=x">Share</a>'))
        self.assertEqual(page_facts(home, "Organization"), {"name": "Example Workshop", "url": SITE + "/", "telephone": "+493023125014", "email": "service@example.com",
                                                            "sameAs": ["https://www.instagram.com/example"]})
        self.assertEqual(page_facts(home, "WebSite"), {"name": "Example Workshop", "url": SITE + "/"})
        self.assertEqual(page_facts(home, "NewsArticle")["datePublished"], "2026-03-04T09:00:00+01:00")
        self.assertEqual(page_facts(html_record(SITE + "/", page("Home")), "BreadcrumbList"), {})

    def test_existing_markup_is_repaired(self):
        broken = {"@context": "https://schema.org", "@type": "Product", "name": "Trail Boot X2", "colour": "brown", "image": "/front.jpg",
                  "offers": {"@type": "Offer", "price": "189,00", "priceCurrency": "EUR", "availability": "InStock", "potentialAction": {"@type": "SearchAction", "target": "x"}}}
        record = html_record(SITE + "/boots/x2", page("Trail Boot X2", head=jsonld(broken)))
        draft = build("Product", [("page", page_facts(record, "Product")), ("existing markup", existing_facts(record, "Product")), ("data", {})], url=record["url"])
        self.assertEqual((draft.node["offers"]["price"], draft.node["image"], draft.problems), (189, SITE + "/front.jpg", []))
        self.assertNotIn("potentialAction", draft.node["offers"])
        self.assertTrue(any("colour" in text for text in draft.notes) and any("SearchAction" in text for text in draft.notes), draft.notes)

    def test_data_wins_over_the_page(self):
        record = html_record(SITE + "/boots/x2", self.PRODUCT)
        draft = build("Product", [("page", page_facts(record, "Product")), ("data", {"price": 179, "brand": "Example Workshop"})], url=record["url"])
        self.assertEqual((draft.node["offers"]["price"], draft.node["offers"]["priceCurrency"], draft.sources["brand"], draft.sources["name"]), (179, "EUR", "data", "page"))

    def test_values_visitors_cannot_see(self):
        text = html_record(SITE + "/boots/x2", self.PRODUCT)["visible_text"]
        facts = {"name": "Trail Boot X2", "url": SITE + "/boots/x2", "price": 189, "currency": "EUR", "rating": 4.6, "rating_count": 1250, "brand": "Hidden Brand"}
        self.assertEqual(unseen(assemble([draft_of("Product", facts)]), text), [])
        wrong = unseen(assemble([draft_of("Product", {**facts, "price": 179, "rating": 4.9, "name": "Winter Boot"})]), text)
        self.assertEqual(wrong, ["name 'Winter Boot'", "offers.price '179'", "aggregateRating.ratingValue '4.9'"])


class SheetTests(unittest.TestCase):
    def test_every_key_has_a_place(self):
        for kind, keys in SHEETS.items():
            self.assertEqual([key for key in keys if not find_path(kind, key)], [], kind)
        self.assertEqual([key for key in HINTS if not any(key in keys for keys in SHEETS.values())], [])
        self.assertEqual([kind for kind in SHORT if not words.is_type(kind)], [])

    def test_short_names_lead_to_real_properties(self):
        for kind, names in SHORT.items():
            for path in names.values():
                with self.subTest(f"{kind}: {path}"):
                    self.assertIn(path.split(".")[0], words.properties_of(kind))
                    self.assertTrue(all(words.is_property(name) for name in path.split(".")))

    def test_required_facts_are_enough(self):
        """The facts that a sheet marks as required fill every gap for Google's main feature."""
        for kind, sample in SAMPLES.items():
            sheet = fact_sheet(kind)
            needed = [key for key, text in sheet["_help"].items() if text.startswith("required")]
            facts = {key: value for key, value in sample.items() if key in needed or key == "url"}
            if "price" in facts:
                facts["currency"] = "EUR"
            with self.subTest(kind):
                self.assertEqual(result_of(draft_of(kind, facts))["missing"], [])

    def test_empty_sheet_gives_no_markup_values(self):
        for kind in SHEETS:
            self.assertEqual(set(draft_of(kind, fact_sheet(kind)).node), {"@type"}, kind)
        with self.assertRaises(InputError):
            fact_sheet("Volcano")
        self.assertEqual({row["type"] for row in overview()}, set(SHEETS))

    def test_cells(self):
        self.assertEqual(read_cell("image", "/a.jpg | /b.jpg"), ["/a.jpg", "/b.jpg"])
        self.assertEqual(read_cell("name", "Boots | Shop"), "Boots | Shop")
        self.assertEqual(read_cell("breadcrumbs", '[["Boots", "/boots/"], ["X2"]]'), [["Boots", "/boots/"], ["X2"]])
        with self.assertRaises(InputError):
            read_cell("shipping", "{cost: 3}")
        with self.assertRaises(InputError):
            entities([{"name": "x"}], None)


class ScriptTests(unittest.TestCase):
    """The command line, in this process."""

    def setUp(self):
        self.folder, self.home = tempfile.TemporaryDirectory(), os.getcwd()
        os.chdir(self.folder.name)

    def tearDown(self):
        os.chdir(self.home)
        self.folder.cleanup()

    def run_script(self, *arguments):
        """Return exit code, standard output and error message."""
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
            try:
                return load_script(SCRIPT).main([str(value) for value in arguments]), output.getvalue(), ""
            except InputError as error:
                return 2, output.getvalue(), str(error)

    def report(self, *arguments):
        code, output, error = self.run_script(*arguments, "--format", "json")
        self.assertEqual(error, "")
        return code, json.loads(output)

    def test_facts_from_a_file(self):
        code, output, _ = self.run_script("--data", DATA / "schema-product.json")
        self.assertEqual(code, 0)
        self.assertTrue(output.startswith('<script type="application/ld+json">'))
        self.assertIn("Merchant listing: requirements met", output)
        self.assertIn("No page was read, so nobody checked that visitors can see", output)
        code, data = self.report("--data", DATA / "schema-site.json")
        self.assertEqual((code, [node["@type"] for node in data["rows"][0]["markup"]["@graph"]]), (0, ["OnlineStore", "WebSite", "WebPage"]))

    def test_generated_markup_passes_the_validator(self):
        for number, (kind, facts) in enumerate(SAMPLES.items()):
            Path(f"{number}.json").write_text(json.dumps({"type": kind, **facts}), encoding="utf-8")
            code, output, error = self.run_script("--data", f"{number}.json", "--timezone", "+01:00", "--out-dir", f"out{number}")
            self.assertEqual((code, error), (0, ""), output)
            block = next(Path(f"out{number}").glob("*.html")).read_text(encoding="utf-8")
            record = html_record(facts.get("url") or SITE + "/", page("x", head=block, body=f"<p>{json.dumps(facts, ensure_ascii=False)}</p>"))
            faults = codes(analyze_structured_data([record])[1]) - {"schema_missing_recommended", "schema_retired_feature", "schema_policy_risk"}
            self.assertEqual(faults, set(), kind)

    def test_table_with_many_pages(self):
        code, data = self.report("--data", DATA / "schema-products.csv", "--out-dir", "schema")
        self.assertEqual((code, [row["result"] for row in data["rows"]]), (1, ["ready", "ready", "incomplete"]))
        self.assertEqual(sorted(path.name for path in Path("schema").iterdir()), ["001-boots-trail-boot.html", "002-boots-city-boot.html"])
        self.assertEqual(data["rows"][1]["markup"]["offers"]["price"], 149)
        self.assertIn("1299 or 1.299", data["rows"][2]["problems"][0])
        code, _, error = self.run_script("--data", DATA / "schema-products.csv", "--out-dir", "schema")
        self.assertEqual((code, "--force" in error), (2, True))
        code, _, _ = self.run_script("--data", DATA / "schema-products.csv", "--out-dir", "schema", "--force", "--allow-incomplete", "--json-only")
        self.assertEqual((code, len(list(Path("schema").glob("*.json")))), (1, 3))

    def test_refused_markup_is_not_written(self):
        Path("dentist.json").write_text(json.dumps({"type": "Dentist", "name": "Example Dental", "url": SITE + "/", **ADDRESS, "rating": 4.9, "review_count": 200}), encoding="utf-8")
        code, output, _ = self.run_script("--data", "dentist.json", "--allow-incomplete")
        self.assertEqual((code, "<script" in output), (1, False))
        self.assertIn("Leave out ratings and reviews", output)
        self.assertEqual(self.run_script("--data", "dentist.json", "--reviews-of-others")[0], 0)

    def test_fact_sheets(self):
        code, output, _ = self.run_script("--fact-sheet", "Dentist")
        self.assertEqual((code, json.loads(output)["type"], json.loads(output)["name"]), (0, "Dentist", None))
        self.run_script("--fact-sheet", "Product", "--out", "products.csv")
        with open("products.csv", encoding="utf-8", newline="") as handle:
            self.assertEqual(next(csv.reader(handle))[:4], ["type", "name", "url", "image"])
        self.assertIn("ProductGroup", self.run_script("--list-types")[1])

    def test_wrong_use(self):
        for arguments, message in (([], "name what to generate"), (["--type", "Product"], "give facts"), (["--type", "Produkt", "--set", "name=x"], "did you mean Product?"),
                                   (["--set", "name=x"], "name what to generate"), (["--type", "Product", "--set", "name"], "NAME=VALUE"), (["--fact-sheet", "Volcano"], "no fact sheet"),
                                   (["--data", DATA / "schema-products.csv", "--set", "price=3"], "applies to one page")):
            with self.subTest(arguments):
                code, _, error = self.run_script(*arguments)
                self.assertEqual(code, 2)
                self.assertIn(message, error)

    def test_live_pages(self):
        routes = {"/boots/x2": html(PageTests.PRODUCT), "/boots/": html(page("Boots", head='<meta name="robots" content="noindex">')), "/front.jpg": (200, {"Content-Type": "image/jpeg"}, b"x"),
                  "/robots.txt": (200, {"Content-Type": "text/plain"}, b"User-agent: *\nDisallow: /private/")}
        with FixtureSite(routes) as site:
            polite = ("--allow-private", "--delay", "0")
            code, data = self.report("--type", "Product", "--type", "BreadcrumbList", "--url", site.url("/boots/x2"), "--set", "sku=TBX2", "--check-images", *polite)
            row = data["rows"][0]
            self.assertEqual((code, row["result"], row["problems"]), (0, "ready", []))
            nodes = {node["@type"]: node for node in row["markup"]["@graph"]}
            self.assertEqual((nodes["Product"]["sku"], nodes["Product"]["offers"]["price"], len(nodes["BreadcrumbList"]["itemListElement"])), ("TBX2", 189, 3))
            # A price that the page does not show, and an image that does not exist.
            code, data = self.report("--type", "Product", "--url", site.url("/boots/x2"), "--set", "price=99", "--set", "image=/gone.jpg", "--check-images", *polite)
            self.assertEqual((code, data["rows"][0]["result"], data["rows"][0]["not_visible"]), (1, "incomplete", ["offers.price '99'"]))
            self.assertIn("HTTP 404", data["rows"][0]["problems"][0])
            code, data = self.report("--type", "Product", "--url", site.url("/boots/x2"), "--set", "price=99", *polite)
            self.assertEqual((code, data["rows"][0]["result"]), (0, "check"))
            # Facts of a table meet their page by address.
            Path("facts.csv").write_text(f"type,url,sku\nProduct,{site.url('/boots/x2')},FROM-TABLE\n", encoding="utf-8")
            code, data = self.report("--data", "facts.csv", "--type", "WebPage", "--url", site.url("/boots/x2"), "--url", site.url("/boots/"), *polite)
            self.assertEqual([row["type"] for row in data["rows"]], ["Product + WebPage", "WebPage"])
            self.assertIn("FROM-TABLE", json.dumps(data["rows"][0]["markup"]))
            self.assertTrue(any("noindex" in text for text in data["rows"][1]["notes"]))
            # Facts for the live site are compared with the page on another host, here the test server.
            Path("live.json").write_text(json.dumps({"type": "Product", "url": SITE + "/boots/x2", "price": 99}), encoding="utf-8")
            code, data = self.report("--data", "live.json", "--url", site.url("/boots/x2"), "--url", site.url("/boots/"), *polite)
            row = data["rows"][0]
            self.assertEqual((len(data["rows"]), row["url"], row["result"], row["not_visible"]), (1, SITE + "/boots/x2", "check", ["offers.price '99'"]))
            self.assertIn("compared with " + site.url("/boots/x2"), row["notes"][0])
            self.assertEqual(row["markup"]["url"], SITE + "/boots/x2")
            Path("nameless.json").write_text('{"type": "Product", "sku": "x"}', encoding="utf-8")
            self.assertIn("unclear which of the 2 pages", self.run_script("--data", "nameless.json", "--url", site.url("/boots/x2"), "--url", site.url("/boots/"), *polite)[2])

    def test_from_a_crawl(self):
        code, data = self.report("--type", "WebPage", "--type", "BreadcrumbList", "--crawl", ROOT / "examples" / "sample-audit" / "before", "--out-dir", "schema")
        self.assertGreater(len(data["rows"]), 10)
        self.assertIn(code, (0, 1))


if __name__ == "__main__":
    unittest.main()
