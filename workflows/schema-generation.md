# Workflow: generate structured data

Read this when the user wants schema markup written, completed or repaired: "create Product schema", "add breadcrumbs markup", "our JSON-LD is broken, write a new one". Goal: markup that follows Google Search Central and Schema.org, contains only true and visible facts, and is ready for a developer.

Google's documentation decides what Google shows. Schema.org decides which names exist. The generator checks both.

## Contents

- [Rules without exceptions](#rules-without-exceptions)
- [Checklist](#checklist)
- [1 Look at the page first](#1-look-at-the-page-first)
- [2 Choose the type](#2-choose-the-type)
- [3 Collect facts](#3-collect-facts)
- [4 Generate](#4-generate)
- [5 Read the result](#5-read-the-result)
- [6 Validate](#6-validate)
- [7 Hand over](#7-hand-over)
- [Many pages](#many-pages)
- [When the user asks for something else](#when-the-user-asks-for-something-else)

## Rules without exceptions

- **No invented facts.** Ratings, review counts, prices, authors, dates, GTINs, awards: ask, or leave them out. The generator leaves gaps open and says so. Never close them with examples.
- **Only what visitors see on this page.** Markup for a fact that the page does not show breaks Google's guidelines, even if the fact is true.
- **No stars for the own business.** Ratings of a company or shop on its own website are not eligible, also through a widget.
- **One generator per entity.** Before adding markup, find out which theme, plugin or tag manager prints some already.
- **No promise.** Correct markup makes a page eligible. Google decides about the display.
- **No change on the website without approval.** The result is a file or a ticket: [approved-implementation.md](approved-implementation.md).

## Checklist

```
- [ ] 1 Page read: content, existing markup, who prints it
- [ ] 2 Type chosen, Google feature named or "none"
- [ ] 3 Facts collected from page and system, gaps asked
- [ ] 4 Markup generated, result "ready"
- [ ] 5 Values compared with the page
- [ ] 6 Rich Results Test and Schema Markup Validator
- [ ] 7 Ticket or template with test and rollback
```

## 1 Look at the page first

```
scripts/structured-data/validate_structured_data.py --url https://example.com/shop/boot/
scripts/structured-data/extract_jsonld.py --url https://example.com/shop/boot/
```

| Found | Do |
|---|---|
| Correct markup already there | Say so. Add only what is missing, at the same generator |
| Faulty markup | Repair it at its source. The generator reads the old block and proposes a corrected one |
| Two blocks for one entity | Switch one off first, otherwise the new one is a third |
| Microdata in the theme | Same: decide for one source |
| Nothing | Continue |

If the page is blocked, answers with an error or carries noindex, repair that first. Google shows nothing for pages it cannot index.

## 2 Choose the type

The most specific type that is true. The main content of the page decides, not the wish for a certain display.

| Page | Types | Google feature |
|---|---|---|
| Home page | `Organization` (or `OnlineStore`), `WebSite` | Company details, site name |
| Branch, practice, restaurant | Subtype of `LocalBusiness` | Business details |
| One product | `Product`, with variants `ProductGroup` | Product snippet, merchant listing |
| Category | `BreadcrumbList`. No `Product` for the list | Breadcrumb |
| Article, news, blog post | `NewsArticle`, `BlogPosting` or `Article` | Article |
| Author or employee page | `ProfilePage` | Profile page |
| Event with a place | `Event` or a subtype | Event |
| One open position | `JobPosting` | Job posting |
| Recipe, video, app | `Recipe`, `VideoObject`, `SoftwareApplication` | One each |
| List of at least three courses | `ItemList` with `Course` | Course list, English only |
| Service page | `Service` | None |
| Questions and answers | `FAQPage` | None since 7 May 2026 |
| Every page below the home page | also `BreadcrumbList` | Breadcrumb, desktop only |

```
scripts/structured-data/generate_jsonld.py --list-types
```

All types with details and examples: [structured-data-examples.md](../references/implementation/structured-data-examples.md). Say it plainly when a type has no display: the work then helps other systems at most.

## 3 Collect facts

An empty sheet names every fact, says what Google requires, and how to write it:

```
scripts/structured-data/generate_jsonld.py --fact-sheet Product --out product.json
```

Fill it in this order: visible page, then CMS, shop or feed, then the user. Leave the rest `null`. Ask once, with a complete list of the open questions, required facts first.

| Fact | Accepted | Refused, because it is unclear |
|---|---|---|
| Price | `189`, `189.00`, `1.299,00 €` | `1.299` (1299 or 1.299?), `$20` (which dollar?) |
| Date and time | `2027-05-08T10:00+02:00`, `8 May 2027` | `05/08/2027`, a time without offset |
| Duration | `45 min`, `1 h 30 min`, `PT45M` | `4:12` |
| Opening hours | `Mon-Fri 10:00-19:00`, `Sat 9-12, 14-18`, `24/7` | `always` |
| Availability, condition, event status | `in stock`, `new`, `cancelled` | Everything Schema.org does not know |
| Address | `street`, `postal_code`, `city`, `country` | One line of text |

Keys are short names from the sheet (`price`), Schema.org names (`datePublished`) or paths (`offers.priceValidUntil`). Any type of Schema.org works in a data file, also those without a sheet.

## 4 Generate

From a filled sheet:

```
scripts/structured-data/generate_jsonld.py --data product.json
```

From the page, with single facts added. Headings, breadcrumbs, images, Open Graph and product metadata, contact links and existing markup are read automatically:

```
scripts/structured-data/generate_jsonld.py --type Product --type BreadcrumbList --url https://example.com/shop/boot/ --set price=189.00 --set currency=EUR --set "availability=in stock"
```

From both. The page is used to compare what visitors see, and `--check-images` tests whether Google may fetch the pictures:

```
scripts/structured-data/generate_jsonld.py --data product.json --url https://example.com/shop/boot/ --check-images --out-dir schema
```

If the facts name another address than the page, for example the live site while the page is on staging, the values are compared all the same and a note says so.

Several objects of one page become one connected graph with `@id` references. A home page with company, website and page: [schema-site.json](../examples/data/schema-site.json).

## 5 Read the result

| Result | Meaning | Next |
|---|---|---|
| `ready` | Requirements met, values found on the page | Validate |
| `check` | Values are not in the visible text of the raw HTML | Look at the page. Correct the fact, show it to visitors, or remove it. Text added by scripts or inside pictures is a false alarm |
| `incomplete` | Required facts are missing or unreadable. No markup is written | Supply the named facts |
| `refused` | Breaks a guideline: own ratings, expired job | Explain why. Do not work around it |

Read the notes too. They name assumptions, for example that an author is a person and not a company.

`--allow-incomplete` writes a draft for discussion. Never hand it over as finished.

## 6 Validate

1. The generator has already checked required properties, value formats and all names.
2. **Rich Results Test** (https://search.google.com/test/rich-results): paste the code, or test the live page. It decides about eligibility.
3. **Schema Markup Validator** (https://validator.schema.org): for types without a Google feature.
4. **By eye:** price, rating, date, author and address against the page. No tool sees an untrue value.

## 7 Hand over

Give the user the block, the list of open facts and a ticket ([developer-ticket.md](../templates/developer-ticket.md)) with:

- **Place:** in the HTML of the page it describes, in the head or body, on all duplicates of the page as well. For products in the first HTML, not added by scripts.
- **Source of each value.** Values that change (price, stock, rating, date) must come from the database. A pasted block is right for a static page only.
- **Old markup** that has to be switched off in the same release.
- **Test:** `validate_structured_data.py` and the Rich Results Test for a normal page and for the special cases sold out, no reviews, missing picture.
- **Rollback:** remove the block, switch the previous generator on again.

| System | How |
|---|---|
| WordPress, WooCommerce | Correct the plugin or its settings first. Code: [php-wordpress.md](../references/implementation/php-wordpress.md) |
| Next.js, React, Vue, Nuxt, Angular | Function that escapes `<`: [javascript-frameworks.md](../references/implementation/javascript-frameworks.md#recipe-json-ld-in-the-server-response) |
| Own PHP | JSON encoder with real data: [invalid-structured-data.md](../references/troubleshooting/invalid-structured-data.md#developer-implementation) |
| Static pages | Put the block from `--out-dir` into the page |

After the release: validate the live page, then watch the rich result reports in Search Console for some weeks.

## Many pages

One row per page, one file per page. The table needs the column `url`; an empty one comes from `--fact-sheet Product --out facts.csv`:

```
scripts/structured-data/generate_jsonld.py --type Product --data products.csv --base-url https://shop.example.com --out-dir schema --out schema-report.csv
```

Without a table, from a saved crawl. Useful for breadcrumbs and page data:

```
scripts/structured-data/generate_jsonld.py --type WebPage --type BreadcrumbList --crawl audit --out-dir schema
```

More than a few dozen pages are a case for the template. Then the files are the specification and the test data: the template must print the same as the generator.

## When the user asks for something else

| Request | Answer |
|---|---|
| "Add 4.9 stars, we have no reviews yet" | Decline. Invented ratings can lead to a manual action. Offer a way to collect real reviews |
| "Give our company page stars" | Not eligible on the own site. Reviews of products are |
| "FAQ schema for more space in Google" | The display ended on 7 May 2026. The text can stay, the markup brings nothing in Google |
| "Mark up content that only scripts or tabs show" | Allowed if visitors can open it on this page. Not allowed if it is hidden for good |
| "Use Product for our service" | Wrong type. Use `Service` and say that it has no display |
| "Schema will bring us to position one" | It does not change the ranking. It can change how a result looks |
