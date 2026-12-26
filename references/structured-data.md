# Structured data

Read this to audit, plan or repair schema.org markup. Properties and complete examples per type are in [implementation/structured-data-examples.md](implementation/structured-data-examples.md).

## Contents

- [Concept](#concept)
- [How it works](#how-it-works): syntax, entities, references, eligibility
- [SEO implications](#seo-implications)
- [Types at a glance](#types-at-a-glance)
- [Common problems](#common-problems)
- [Diagnostic method](#diagnostic-method)
- [Tools](#tools)
- [Implementation](#implementation)
- [Validation](#validation)
- [Troubleshooting](#troubleshooting)
- [Prevention](#prevention)

## Concept

Structured data repeats, in machine-readable form, what a page already shows. It makes a page *eligible* for certain displays. Four statements are often confused:

| Statement | Decided by |
|---|---|
| The JSON is well formed | Any JSON parser |
| The types and properties exist in schema.org | Schema Markup Validator |
| The page meets Google's requirements for a feature | Rich Results Test |
| The feature is shown | Google, per query. Never guaranteed |

**Integrity rules, without exceptions.** Mark up only what visitors can see on the page. Never invent ratings, reviews, prices, authors, dates or awards. Never mark up reviews that a business wrote or selected about itself in order to obtain stars. If a client asks for this, explain the risk of a manual action and decline to write it.

## How it works

### Syntax

Google reads JSON-LD, Microdata and RDFa and recommends JSON-LD, because it stays separate from the layout. Use one syntax per entity. The same product in Microdata (theme) and JSON-LD (plugin) is a frequent source of conflicts.

| Keyword | Role | Typical fault |
|---|---|---|
| `@context` | `https://schema.org` | Missing or misspelled, so nothing is understood |
| `@type` | What the thing is. Case-sensitive | `Localbusiness`, or a general type where a specific one exists |
| `@id` | Name of the entity, an IRI such as `https://example.com/#organization` | Used for two different things, or changed per page |
| `@graph` | List of entities in one block | Entities without connections |

### Entities and references

An entity described once can be referred to by its `@id`. This keeps the publisher, the author and the product from being described five times with small differences.

- Nest when an entity belongs to one parent only: an `Offer` inside its `Product`.
- Refer by `@id` when several entities share it: the `Organization` as publisher of article and website.
- Google documents no resolution of `@id` *across* pages. Properties that a feature requires must therefore be present on the page itself.

### Eligibility

- The page must be indexable, and the marked-up content must be visible and its main topic.
- Each feature has required and recommended properties. A missing required property ends eligibility for that feature. A missing recommended property does not.
- Values count, too: ISO 8601 dates with offset, prices with a dot and without currency signs, full URLs, enumerations such as `https://schema.org/InStock`.
- Product markup should be in the initial HTML, because shopping crawls depend on it.

## SEO implications

- Structured data is not a general ranking factor. It can change how a result looks, and through that the clicks.
- For Google's AI features no special markup is needed.
- A manual action for structured data removes rich results. According to Google it does not change the ranking of the page.
- Several displays are gone: FAQ (May 2026), How-to, sitelinks search box and others. Markup for them does no harm and brings nothing. Do not recommend adding it, and do not raise its removal above low priority.

## Types at a glance

"Google feature" says what the type can achieve in Google Search today.

| Type | Use it for | Google feature | Minimum |
|---|---|---|---|
| Organization | The company, on the home or about page | Logo and knowledge panel details | None required. Name, url, logo, address, contact |
| LocalBusiness (subtype) | One physical location, on its own page | Business details | name, address |
| WebSite | Home page of the domain or subdomain | Site name | name, url |
| WebPage | Page metadata in a graph | None of its own | |
| BreadcrumbList | Position in the hierarchy | Breadcrumb, desktop only | itemListElement with at least 2 entries |
| Article, BlogPosting, NewsArticle | Editorial content | Article | None required. headline, image, dates, author |
| Product with Offer | One product | Product snippet. With purchase on the page: merchant listing | name and offers, review or aggregateRating |
| ProductGroup | Variants | Product variants | name, variants with own sku or gtin |
| AggregateRating, Review | Ratings of one of the supported types | Review snippet | ratingValue plus count, or author plus rating |
| Service | A service offer | None. Describes the offer | |
| Event | An event with a physical place | Event | name, startDate, location with address |
| JobPosting | One open position | Job posting | title, description, datePosted, hiringOrganization, jobLocation |
| Person | Author or team member | None of its own | |
| ProfilePage | Page about one person or account | Profile page | mainEntity with name |
| VideoObject | A watchable video on the page | Video | name, thumbnailUrl, uploadDate |
| ImageObject | Licence data of images | Image metadata | contentUrl plus creator or licence data |
| Course | List of at least three courses | Course list, English only | name, description |
| Recipe | One recipe | Recipe | name, image |
| SoftwareApplication | An app | Software app | name, offers.price, rating or review |

## Common problems

| Problem | Code | Root causes to test |
|---|---|---|
| JSON does not parse | `schema_invalid_json` | Unescaped quotes from a text field, trailing comma, HTML entities added by an editor or optimiser |
| Required property missing | `schema_missing_required` | Field empty in the CMS, theme without price for sold-out products |
| Wrong format | `schema_invalid_value` | Formatted price `1.299,00 €`, date without offset, relative URL |
| Name that Schema.org does not define | `schema_unknown_term` | Typing mistake, wrong letter case, property on the wrong object, such as `price` on `Product` instead of `Offer` |
| Two descriptions of one entity | `schema_conflict` | Theme and plugin both print markup |
| Possible policy breach | `schema_policy_risk` | Ratings that are not visible, self-serving reviews |
| Expired job still marked up | `schema_expired_job` | No end date logic |
| Markup for a retired feature | `schema_retired_feature` | Old checklist |
| Markup disappeared | `regression_schema` | Theme update, plugin removed, tag manager consent |

## Diagnostic method

1. **Take one URL per template**, plus the special cases: sold out, no reviews, several variants, expired.
2. **Validate from the raw HTML.**
   ```
   scripts/structured-data/validate_structured_data.py --crawl crawl
   scripts/structured-data/validate_structured_data.py --url https://example.com/products/trail-boot-x2
   ```
3. **Look for duplicates of an entity.** How many `Product` nodes are there, from which source (JSON-LD, Microdata), with which values?
   ```
   scripts/structured-data/extract_jsonld.py --url https://example.com/products/trail-boot-x2 --type Product
   ```
4. **Compare with the visible page:** price, currency, availability, rating, author, date. A difference is a policy problem even if the syntax is perfect.
5. **Confirm with Google's tool.** The Rich Results Test decides on eligibility. The toolkit covers JSON-LD. Pages with Microdata or RDFa need the Rich Results Test or the Schema Markup Validator.
6. **Check whether Google has it:** URL Inspection, section "Enhancements", and the rich result reports.
7. **Trace the source:** view the HTML around the block. Comments, ids and class names usually name the plugin or theme.

## Tools

| Tool | Answers | Limits |
|---|---|---|
| `validate_structured_data.py` | Syntax, Google's required and recommended properties, formats, names of Schema.org, conflicts, policy risks, many pages | JSON-LD only. Visibility needs a person |
| `extract_jsonld.py` | What is there, as a list | |
| `generate_jsonld.py` | Writes markup from facts and pages, lists gaps and invisible values | Uses only facts that are supplied or found on the page |
| Rich Results Test | Official eligibility, rendered page | One page at a time, Google features only |
| Schema Markup Validator | Every schema.org type, JSON-LD, Microdata and RDFa | Does not know Google's requirements |
| Search Console rich result reports | Site-wide status over time | Only indexed pages, sampled |

## Implementation

A connected graph for an article page. Every value is visible on the page or identifies an entity:

```json
{
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "Organization",
      "@id": "https://www.example.com/#organization",
      "name": "Example Workshop",
      "url": "https://www.example.com/",
      "logo": "https://www.example.com/img/logo-512.png"
    },
    {
      "@type": "WebPage",
      "@id": "https://www.example.com/guides/boot-care/",
      "url": "https://www.example.com/guides/boot-care/",
      "name": "How to care for leather boots",
      "breadcrumb": { "@id": "https://www.example.com/guides/boot-care/#breadcrumb" }
    },
    {
      "@type": "BreadcrumbList",
      "@id": "https://www.example.com/guides/boot-care/#breadcrumb",
      "itemListElement": [
        { "@type": "ListItem", "position": 1, "name": "Guides", "item": "https://www.example.com/guides/" },
        { "@type": "ListItem", "position": 2, "name": "Boot care" }
      ]
    },
    {
      "@type": "Article",
      "@id": "https://www.example.com/guides/boot-care/#article",
      "mainEntityOfPage": { "@id": "https://www.example.com/guides/boot-care/" },
      "headline": "How to care for leather boots",
      "image": ["https://www.example.com/img/boot-care-1200x675.jpg"],
      "datePublished": "2026-03-04T09:00:00+01:00",
      "dateModified": "2026-11-18T10:30:00+01:00",
      "author": { "@type": "Person", "name": "Maya Lind", "url": "https://www.example.com/team/maya-lind/" },
      "publisher": { "@id": "https://www.example.com/#organization" }
    }
  ]
}
```

Rules for generating it:

- Build an object from data and let a JSON encoder print it. Never assemble JSON from strings.
- Escape `<` as `\u003c` in the output, so that text from a database cannot close the script element.
- Leave a property out when the data is missing. An empty string or `null` is worse than nothing.
- One component is responsible for each entity. Switch the output off in the theme or in the plugin.

Do not type markup by hand. The generator brings values into the right form, checks every name, and refuses to fill gaps:

```
scripts/structured-data/generate_jsonld.py --fact-sheet Product --out product.json
scripts/structured-data/generate_jsonld.py --data product.json --url https://example.com/products/trail-boot-x2
```

The whole way from the page to the ticket: [schema-generation.md](../workflows/schema-generation.md). Examples for all types: [implementation/structured-data-examples.md](implementation/structured-data-examples.md).

## Validation

1. `validate_structured_data.py` reports no error for the special cases either.
2. The Rich Results Test shows the feature as eligible for the live URL.
3. Values in the markup equal the visible values, checked for at least three pages per template.
4. The rich result report in Search Console shows valid items rising over the following weeks. The display itself stays Google's decision.

## Troubleshooting

| Observation | Likely cause | Check |
|---|---|---|
| Valid, but no rich result | Not guaranteed, new page, retired feature, low overall quality, query without that display | Is the page indexed? Is the feature still in the gallery? |
| Test sees nothing, the source has it | Type unknown to that test (WebSite, Service), wrong `@context`, script type misspelled | Schema Markup Validator |
| Test sees it, source does not | Added by JavaScript or a tag manager | Move it into the HTML, above all for products |
| Price in the result is outdated | Cache, or different values in feed and page | Compare feed, markup and page |
| Stars vanished | Self-serving reviews, change of type, manual action | Manual actions report |
| Errors for hidden template parts | Related products carry incomplete `Product` markup | Remove markup from teasers |

## Prevention

- Validate one page per special case in the build, and stop the release on parse errors.
- Watch the rich result reports after every theme or plugin update.
- Keep a list of which component prints which type.

Sources: [sources.md](sources.md), section "Structured data".
