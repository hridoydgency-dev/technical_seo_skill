"""Build examples/sample-audit: real tool output for an invented shop, before and after a release.

Usage: python tests/make_samples.py [folder]

The shop exists only in this file. Requests are answered from the route table, so nothing is sent
to the network. Times are fixed afterwards, which makes the result the same on every run;
test_samples.py compares it with the files in the package.
"""
import contextlib
import io
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit

from support import ROOT, html, jsonld, links, redirect
from test_package import load_script
from tseo.net import FetchResult, HttpClient, Throttle

DATA = ROOT / "examples" / "data"
TARGET = ROOT / "examples" / "sample-audit"
SHOP = "https://shop.example.com"
BEFORE, AFTER = "2026-12-01T09:00:00+00:00", "2026-12-22T09:00:00+00:00"
BOOTS = {
    "trail-boot": ("Trail boot", 129, "Waterproof boot with a stitched sole for forest paths and wet grass.",
                   "The shaft ends just above the ankle, so the foot stays free on steep ground. A membrane between leather and lining keeps rain out for a full day. The tread is five "
                   "millimetres deep and releases mud after a few steps. We tested the model for two seasons with a mountain rescue team, who asked for a wider toe box and a second pair of "
                   "hooks. Both are part of the current version. After about 900 kilometres the sole can be replaced in our workshop. Weight: 540 grams in size 42. Sizes 36 to 48."),
    "city-boot": ("City boot", 149, "Smooth black leather boot for the office, with a thin rubber sole.",
                  "At first glance it looks like a dress shoe, yet it survives cobblestones, puddles and winter salt. The leather comes from a tannery in Tuscany and is dyed right through, "
                  "so scratches hardly show. Inside there is a cork footbed that takes the shape of the foot within two weeks. A zip on the inner side makes the morning quicker, and the laces "
                  "stay tied. People who stand a lot choose the version with a cushioned heel. Polish it once a week with colourless cream. Weight: 460 grams in size 42."),
    "winter-boot": ("Winter boot", 169, "Lined with lambswool, warm to minus twenty degrees, with a deep tread for snow.",
                    "Cold comes from below, which is why this model has a layer of felt between footbed and sole. The lining reaches up to the edge of the shaft and dries over night when it is "
                    "taken out. Rubber covers the lower part, so slush stays outside. On ice the soft compound grips better than spikes on asphalt, and metal cleats can be screwed in for the "
                    "mountains. Order one size larger if you wear thick socks. Our customers in northern Norway have worn it since 2009. Weight: 780 grams in size 42."),
    "kids-boot": ("Kids boot", 79, "Light boot with two straps that children can close without help.",
                  "Children grow, therefore the insole shows a line: when the big toe reaches it, the next size is due. The toe cap is made of rubber and withstands braking on a scooter. "
                  "Reflecting strips at the heel make the way to school safer in the dark. The straps can be adjusted for high and low insteps. Everything can be washed at thirty degrees "
                  "except the insole, which should dry in the air. Outgrown pairs in good condition can be returned to us for a voucher, and we pass them on. Sizes 24 to 35."),
    "work-boot": ("Work boot", 139, "Steel toe cap, oil-resistant sole and a high shaft that protects the ankle.",
                  "Carpenters, gardeners and mechanics helped to develop this model. The cap withstands two hundred joules, and a steel plate below the foot stops nails. Loops at the shaft "
                  "make it easier to get in with cold hands. The seams at the bend are sewn three times, because that is where other boots tear first. For electricians there is a version "
                  "without metal parts. Companies receive an invoice with thirty days to pay and a spare pair on loan while theirs is being repaired. Certified for class S3."),
    "hiking-boot": ("Hiking boot", 189, "Stiff sole and high shaft for long tours with a heavy backpack.",
                    "On scree a flexible sole tires the feet, hence the insert of glass fibre that spreads the pressure. The heel holder is moulded and prevents slipping on the way down. Eleven "
                    "pairs of hooks let you lace the instep tightly and the shaft loosely. Break them in on three short walks before the first long tour. The rubber edge protects the leather "
                    "from rock. Hut wardens in the Alps receive a discount, and their experience flows into every new series. Weight: 890 grams in size 42.")}
RAIN_BOOT = ("Rain boot", 89, "Natural rubber boot, glued by hand, with a cotton lining that dries over night.",
             "Rubber from trees in Malaysia is softer than plastic and stays elastic in the cold. The boot is built from twenty-eight parts on a wooden last and then heated for an hour. A buckle at the "
             "side adjusts the width for trousers or for bare legs in summer. Rinse it with clear water after a walk on the beach, since salt makes rubber brittle. White traces after storage are "
             "natural wax and disappear with a few drops of oil. Holes can be patched like a bicycle tube, and we do it for free. Sizes 36 to 47.")
COLORS = ("red", "blue", "green", "black")
GUIDES = {
    "boot-care": ("How to care for leather boots",
                  "Brush off dry mud, wash with cold water, and let the boots dry slowly away from the heater. Stuff them with newspaper and change it after an hour. When the leather is dry, rub in a "
                  "thin layer of wax with a cloth, also along the seam between shaft and sole, because water enters there first. Wait ten minutes and polish. In winter do this every four weeks, in "
                  "summer every eight. Salt stains disappear with a little vinegar in water. Never use kitchen oil: it goes rancid and rots the thread. Laces and insoles go into the washing machine "
                  "in a small bag. Store boots upright with a wooden shoe tree, in a place where air can circulate."),
    "resoling": ("When a boot needs a new sole",
                 "Turn the boot over and look at the heel. If the tread is flat or the lighter layer below becomes visible, it is time. Do not wait until the leather touches the ground, since then the "
                 "frame has to be renewed as well. A cobbler removes the old sole, sands the edge, glues a layer of cork and sews on the new one with waxed thread. That costs less than half of a new "
                 "pair and takes about a week. Glued soles from a mould cannot be exchanged, which is why we do not sell them. A pair that is resoled three times lasts fifteen years on average, "
                 "according to our repair book."),
    "leather-types": ("Smooth leather, suede and nubuck compared",
                      "Smooth leather is the easiest to clean and lasts longest, because the dense outer side of the hide remains. Suede is the inner side: soft, but thirsty for water and stains. Nubuck "
                      "looks similar and is sanded on the outside, so it is firmer. Spray both before the first walk and clean them only with a brush of crepe. Oiled leather changes its colour when "
                      "bent, which some people love and others return. For daily use in rain we recommend smooth leather, for dry summers nubuck. Vegetable tanning takes six weeks and smells of "
                      "bark, chrome tanning takes one day and is more resistant to heat.")}


def document(title, path, text, *, canonical=None, robots=None, head="", body="", description=None):
    """One page of the shop with navigation and footer, as a template would build it."""
    parts = [f'<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<title>{title}</title>', '<meta name="viewport" content="width=device-width, initial-scale=1">',
             f'<link rel="canonical" href="{SHOP}{canonical or path}">']
    if description:
        parts.append(f'<meta name="description" content="{description}">')
    if robots:
        parts.append(f'<meta name="robots" content="{robots}">')
    navigation = '<nav><a href="/">Home</a> <a href="/boots/">Boots</a> <a href="/guides/">Guides</a> <a href="/sale">Sale</a></nav>'
    footer = '<footer><a href="/about">About us</a> <a href="/contact">Contact</a> <a href="/size-guide">Size guide</a></footer>'
    return html("\n".join(parts) + f"\n{head}</head>\n<body>\n{navigation}\n<main>\n<h1>{title.split(' | ')[0]}</h1>\n<p>{text}</p>\n{body}\n</main>\n{footer}\n</body>\n</html>")


def routes(after):
    """The shop. Faults of the first state are repaired in the second, which has one of its own."""
    table = {
        "/robots.txt": (200, {"Content-Type": "text/plain"}, f"User-agent: *\nDisallow: /cart\nDisallow: /search\n\nSitemap: {SHOP}/sitemap.xml\n".encode()),
        "/sale": redirect("/summer-sale", 302), "/summer-sale": redirect("/boots/"), "/boots/old-boot": redirect("/boots/"),
        "/": document("Leather boots and repairs | Shop", "/", "We sell boots that can be repaired. Every model has a stitched sole, spare parts for ten years, and a workshop that answers questions.",
                      body=links("/boots/trail-boot", "/guides/boot-care"), description="Boots with stitched soles, spare parts for ten years and our own workshop."),
        "/about": document("Shop", "/about", "Two cobblers opened the workshop in 1998. Today nine people make, sell and repair boots in the same building."),
        "/contact": document("Shop", "/contact", "Call the workshop on weekdays from nine to five, or visit us in the yard behind the old mill."),
        "/guides/": document("Guides | Shop", "/guides/", "Practical knowledge from the workshop about care, repair and materials.", body=links("/guides/boot-care", "/guides/resoling"))}
    products = {**BOOTS, "rain-boot": RAIN_BOOT} if after else BOOTS
    listed = links(*(f"/boots/{slug}" for slug in products))
    filters = "".join(f'<a href="/boots/?color={color}">{color}</a> <a href="/boots/?color={color}&amp;sort=price">{color}, by price</a> ' for color in COLORS)
    intro = "All boots with stitched soles. Choose by colour, compare the shafts, and read which sole suits which ground."
    table["/boots/"] = document("Boots | Shop", "/boots/", intro, body=listed + filters, description="Six boots with stitched soles, from the trail to the office.")
    for color in COLORS:
        for query in (f"?color={color}", f"?color={color}&sort=price"):
            table[f"/boots/{query}"] = document("Boots | Shop", f"/boots/{query}", intro, body=listed + filters)
    for slug, (name, price, text, details) in products.items():
        path = f"/boots/{slug}"
        markup = {"@context": "https://schema.org", "@type": "Product", "name": name, "image": f"{SHOP}/images/{slug}.jpg", "sku": slug.upper(), "description": text,
                  "offers": {"@type": "Offer", "price": f"{price}.00" if after else f"{price},00", "priceCurrency": "EUR", "availability": "https://schema.org/InStock", "url": SHOP + path}}
        table[path] = document(f"{name} | Shop", path, f"{text} {details} Price: {price}.00 EUR, in stock. Article {slug.upper()}.", canonical=None if after else "/boots/",
                               head=jsonld(markup) + "\n",
                               body=f'<img src="/images/{slug}.jpg" alt="{name}" width="800" height="600">', description=text)
    for slug, (title, text) in GUIDES.items():
        table[f"/guides/{slug}"] = document(f"{title} | Shop", f"/guides/{slug}", text, robots="noindex" if after else None, body=links("/boots/"), description=text.split(". ", maxsplit=1)[0] + ".")
    if after:
        table["/size-guide"] = document("Size guide | Shop", "/size-guide", "Stand on a sheet of paper, mark heel and longest toe, and add one centimetre to the distance.")
    listed_urls = ["/", "/boots/", *(f"/boots/{slug}" for slug in products), "/boots/old-boot", "/boots/summer-boot", "/guides/", *(f"/guides/{slug}" for slug in GUIDES), "/about", "/contact"]
    table["/sitemap.xml"] = (200, {"Content-Type": "application/xml"}, ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                                                       + "".join(f"<url><loc>{SHOP}{path}</loc></url>\n" for path in listed_urls) + "</urlset>\n").encode())
    return table


def answer(table):
    """Replacement for the method that sends one request."""
    def respond(_client, requested, url, method, _headers):
        parts = urlsplit(url)
        if (parts.scheme, parts.netloc) != ("https", urlsplit(SHOP).netloc):
            status, headers, body = redirect(f"{SHOP}{parts.path}" + (f"?{parts.query}" if parts.query else ""))
        else:
            missing = document("Page not found | Shop", parts.path, "This page does not exist.")
            status, headers, body = table.get(parts.path + (f"?{parts.query}" if parts.query else ""), (404, *missing[1:]))
        return FetchResult(requested, url, status=status, headers=list(headers.items()), body=b"" if method == "HEAD" else body, elapsed_ms=140)
    return respond


def run_script(script, *arguments):
    output = io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
        code = load_script(script).main([str(value) for value in arguments])
    if code != 0:
        raise RuntimeError(f"{script} returned {code}\n{output.getvalue()}")


def fix_times(folder, moment):
    for file in folder.rglob("*"):
        if file.is_file():
            text = re.sub(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00", lambda match: match[0] if match[0] in (BEFORE, AFTER) else moment, file.read_text(encoding="utf-8"))
            with file.open("w", encoding="utf-8", newline="") as handle:
                handle.write(re.sub(r'"duration_seconds": [\d.]+', '"duration_seconds": 14.0', text))


def build(folder):
    """Create the sample in ``folder``, with the same commands a user would type."""
    folder = Path(folder)
    home = os.getcwd()
    with tempfile.TemporaryDirectory() as name:
        try:
            os.chdir(name)
            with mock.patch.object(HttpClient, "address_problem", return_value=None), mock.patch.object(Throttle, "wait"):
                for state, moment, table in (("before", BEFORE, routes(False)), ("after", AFTER, routes(True))):
                    with mock.patch.object(HttpClient, "_request_once", answer(table)):
                        run_script("run_audit.py", "--url", SHOP, "--out-dir", state, "--important", DATA / "important-pages.csv", "--performance", DATA / "gsc-performance-pages.csv", "--concurrency", "1")
                    fix_times(Path(state), moment)
            shutil.copy(TARGET / "causes.json", "causes.json")
            run_script("reporting/score_issues.py", "--findings", "before/findings.json", "--update", "causes.json", "--save", "final.json", "--register", "issue-register.csv")
            fix_times(Path("."), BEFORE)
            for kind, file in (("executive", "executive-summary.md"), ("detailed", "report.md"), ("developer", "developer-tickets.md")):
                run_script("reporting/generate_report.py", "--findings", "final.json", "--type", kind, "--out", file, *(["--min-priority", "medium"] if kind == "developer" else []))
            run_script("reporting/compare_crawls.py", "--before", "before", "--after", "after", "--out", "changes.csv")
            run_script("reporting/generate_report.py", "--findings", "after/findings.json", "--previous", "final.json", "--type", "validation", "--changes", "changes.csv", "--out", "validation.md")
            run_script("reporting/generate_report.py", "--findings", "after/findings.json", "--previous", "final.json", "--type", "monthly", "--changes", "changes.csv", "--out", "monthly.md")
            for state in ("before", "after"):
                for file in ("report.md", "executive-summary.md", "developer-tickets.md", "issues.csv", "tables"):
                    path = Path(state) / file
                    if path.is_dir():
                        shutil.rmtree(path)
                    else:
                        path.unlink(missing_ok=True)
            shutil.copytree(".", folder, dirs_exist_ok=True)
        finally:
            os.chdir(home)


if __name__ == "__main__":
    build(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else TARGET)
