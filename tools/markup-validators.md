# Structured data validators

Read this to test markup by hand and to understand why two validators disagree. Concepts and rules per type: [structured-data.md](../references/structured-data.md).

## Which one to use

| Question | Tool |
|---|---|
| Can this page get a rich result in Google? | Rich Results Test |
| Is the vocabulary correct, also for types Google does not use? | Schema Markup Validator |
| Are hundreds of pages correct? | `validate_structured_data.py` on a crawl, then samples in the Rich Results Test |
| Does Google see errors in the real index? | Rich result reports in [Search Console](google-search-console.md) |

They disagree by design. Markup can be valid (Schema Markup Validator) and still not eligible (Rich Results Test), and a retired feature such as FAQ is valid without any effect in Google Search.

## Rich Results Test

**Purpose.** Google's test of whether the markup on a page can produce a rich result. Address: `search.google.com/test/rich-results`.

**Best for.** The final check of a template before and after release, and markup that is written by JavaScript, because the page is rendered.

**Key features.** Test by URL or by pasted code, smartphone or desktop Googlebot, detected items with errors and warnings, rendered HTML, screenshot, page resources, console messages, preview for some features.

**Data.** Eligible items per type, missing required and recommended properties, crawl and page fetch details.

**Limits.** One page at a time. Only types with a Google feature. Site names (WebSite markup) are not tested, although Google uses them. A URL that robots.txt blocks, that needs a login or has an invalid certificate cannot be tested. "Eligible" does not mean that Google will show it.

**Access.** Public URL or code. No account needed.

**Workflow.**
1. Test one URL per template. If the URL is not public, paste the *rendered* HTML.
2. Fix errors (required properties). Judge warnings: fill them only with information the page really shows.
3. Compare the detected items with the visible page: price, availability, rating, author.
4. After the release: test the live URL, then watch the report in Search Console for one to two weeks.

**Export.** A result link that stays valid for about 90 days and works for anyone who has it, and screenshots. Save the tested HTML with the report, because the page will change.

**Automation.** There is no public API for this test. Use `scripts/structured-data/validate_structured_data.py --crawl crawl` in a pipeline: it checks Google's documented properties for the types in `scripts/lib/tseo/data/schema_rules.json`.

## Schema Markup Validator

**Purpose.** Checks schema.org markup against the vocabulary, without Google's rules. Address: `validator.schema.org`.

**Best for.** Types without a rich result (Service, Person, WebPage), nested graphs, `@id` references, misspelled properties, markup in Microdata or RDFa.

**Key features.** Test by URL or code, display of the parsed graph for JSON-LD, Microdata and RDFa.

**Data.** Every item with its properties and with unknown types or properties.

**Limits.** Says nothing about rich results, visible content or policies. Does not know whether an `@id` points to something on another page.

**Access.** Public URL or code. No account needed.

**Workflow.**
1. Paste the code or enter the URL.
2. Check that the graph has the shape you intended: one main entity, others connected by `@id`.
3. Correct unknown properties. A typo such as `adress` is silently ignored by consumers.
4. Continue with the Rich Results Test if the type has a Google feature.

**Export.** None. Copy the result or take a screenshot.

**Automation.** No official API. `scripts/structured-data/extract_jsonld.py --url https://example.com/ --format json` extracts the same items for own checks.

## Never do this to make a validator green

- Add ratings, reviews, prices or authors that the page does not show, or that do not exist.
- Mark up a list of offers from somewhere else.
- Add a type only because it has a rich result.

These are violations of Google's structured data policies and can lead to a manual action. The remedy for a missing required property is real content on the page, or no markup.
