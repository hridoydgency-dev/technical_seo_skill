# International SEO

Read this for hreflang, multilingual and multi-regional sites, country domains, language redirects and duplicate regional pages.

## Contents

- [Concept](#concept)
- [How it works](#how-it-works): hreflang rules, codes, canonical interaction, site structures, redirects by location
- [SEO implications](#seo-implications)
- [Common problems](#common-problems)
- [Diagnostic method](#diagnostic-method)
- [Tools](#tools)
- [Implementation](#implementation)
- [Validation](#validation)
- [Troubleshooting](#troubleshooting)
- [Prevention](#prevention)

## Concept

A *multilingual* site offers several languages. A *multi-regional* site addresses several countries. Many sites do both. Two tasks must be kept apart:

- **Being indexed:** each version has its own URL, can be crawled and is indexable.
- **Being swapped:** hreflang tells Google which version to show to whom. It does not translate, does not make a page rank, and does not tell Google the language. Google reads that from the visible text.

## How it works

### Rules for hreflang

1. Each version lists **itself and all other versions**. The set of links is the same on every page of the cluster.
2. References must be **mutual**. If two pages do not point to each other, Google ignores that pair. The other pairs still work.
3. URLs are absolute and point to pages that return 200, are indexable and are their own canonical.
4. HTML, HTTP header and sitemap are equivalent. Choose one. Two methods mean two places to forget.
5. In HTML, the links must be in the `head`, without additional attributes such as `media`.
6. `x-default` names the page for everyone else, typically a language selector or the main language. Optional, recommended.

### Codes

Format: language, optionally script, optionally region. `de`, `de-AT`, `zh-Hant`, `zh-Hant-HK`.

| Written | Problem | Correct |
|---|---|---|
| `en-UK` | UK is not the ISO code | `en-GB` |
| `en-EU`, `es-419`, `es-LA` | Regions of several countries are not supported | `en`, `es`, or one entry per country |
| `us`, `gb` | Region without language | `en-US`, `en-GB` |
| `se` for Swedish | `se` is Northern Sami | `sv`, `sv-SE` |
| `br` for Brazil | `br` is Breton | `pt-BR` |
| `jp`, `cn`, `kr`, `dk`, `cz` | Country codes, no languages | `ja`, `zh`, `ko`, `da`, `cs` |
| `en_US` | Underscore | `en-US` |

`br` and `se` are valid codes for other languages, so validators accept them. Check what was meant.

One URL may serve several codes. For several countries with one language, add an entry for the language alone (`en`) to catch the rest.

### Canonical and hreflang

- Every version carries a canonical **to itself**. A canonical to another language version removes the page from its cluster.
- hreflang does not prevent Google from merging identical pages. `en-GB` and `en-IE` with the same text form one duplicate cluster. Google then indexes one and may still show the right URL through hreflang. In Search Console the others appear as duplicates. That can be acceptable. If each needs its own place in the index, they need real differences.
- Translated pages are not duplicates of each other. Pages with a translated template around untranslated main content are.

### Site structures

| Structure | Strengths | Weaknesses | Suits |
|---|---|---|---|
| Country domain `example.de` | Clear country signal, trusted locally | Cost per country, one country only, separate reputation | Separate companies or ranges per country |
| Subdirectory `example.com/de/` | One host, simple operation | Country signal only through hreflang and content | Most companies |
| Subdomain `de.example.com` | Separate hosting possible | Users may not see whether it means language or country | Separate technical platforms |
| Parameter `?lang=de` | None | Hard to segment, not recommended by Google | Nothing |

Changing between them is a migration with its full risk. A ccTLD such as `.io`, `.tv` or `.me` counts as generic for Google.

### Redirects and content by location or language

- Googlebot crawls mostly from the US and sends no `Accept-Language`. A forced redirect by IP hides every version except the US one.
- Do not redirect automatically. Show a dismissible hint: "Looks like you are in Austria. Go to the Austrian shop?" with a link.
- If the root URL must route, use 302, only on the root, and mark it as `x-default`.
- Different currency under one URL, chosen by IP, means Google sees US prices. Give each currency its own URL.

## SEO implications

- Faulty hreflang rarely costs indexing. It costs the *right* page: British visitors see dollars, conversion falls, while total clicks look normal.
- Hundreds of thin country copies raise the number of URLs without adding value.
- Machine-translated pages without review can count as scaled content abuse, if they exist for rankings rather than for people.

## Common problems

| Problem | Code | Root causes to test |
|---|---|---|
| Return link missing | `hreflang_no_return` | Page does not exist in that language, the other system does not know this one |
| No reference to itself | `hreflang_no_self` | Template prints only "other languages" |
| Target redirects, fails, is noindex | `hreflang_bad_target` | Old URLs, slash or protocol variant, unpublished translation |
| Canonical to another version | `hreflang_canonical_conflict` | SEO plugin copies the canonical during translation |
| Invalid code | `hreflang_invalid_code` | Country used as language |
| Two URLs for one code | `hreflang_conflict` | HTML and sitemap disagree, two plugins |
| Links outside the head | `hreflang_outside_head` | Broken head, tag manager |
| No `x-default` | `hreflang_no_x_default` | Low priority. Helpful for selectors |

## Diagnostic method

1. **Write down the intent:** which languages, which countries, which differences. Without it, no annotation can be judged.
2. **Check the clusters**, including targets outside the crawl.
   ```
   scripts/hreflang/check_hreflang.py --crawl crawl --fetch-targets 100
   scripts/hreflang/check_hreflang.py --sitemap https://example.com/sitemap.xml --fetch-targets 100
   ```
3. **Test one cluster by hand:** open every version, compare the sets, follow each URL to a 200 with a self-canonical.
4. **Look at Google's behaviour.** Performance report, filter by country, then by page: which version do visitors of that country get?
5. **Read the canonicals.** URL Inspection for the version that is missing. If the Google-selected canonical is another region, the text is too similar.
6. **Rule out redirects.** Request without cookies and without `Accept-Language`, then from another country if possible.
   ```
   scripts/redirects/check_status.py --url https://example.com/ --url https://example.com/de/
   ```
7. **Find the generator:** plugin, template, sitemap job or a connection between separate systems. Large sites usually fail where two systems meet.

## Tools

| Tool | Use |
|---|---|
| `check_hreflang.py` | Codes, return links, targets, canonicals, conflicts, HTML and sitemap |
| Search Console Performance by country | Which version Google shows. The old International Targeting report no longer exists |
| URL Inspection | Google-selected canonical per version |
| Browser with a cleared profile | Language hints and redirects |

## Implementation

HTML, identical on all four pages:

```html
<link rel="alternate" hreflang="en" href="https://www.example.com/guides/boot-care/">
<link rel="alternate" hreflang="en-GB" href="https://www.example.com/en-gb/guides/boot-care/">
<link rel="alternate" hreflang="de" href="https://www.example.com/de/ratgeber/stiefelpflege/">
<link rel="alternate" hreflang="fr" href="https://www.example.com/fr/guides/entretien-bottes/">
<link rel="alternate" hreflang="x-default" href="https://www.example.com/guides/boot-care/">
```

PDF or other files, as HTTP header:

```http
Link: <https://www.example.com/manual-en.pdf>; rel="alternate"; hreflang="en",
      <https://www.example.com/manual-de.pdf>; rel="alternate"; hreflang="de"
```

Sitemap, the best choice for large sites, because the annotations live in one place. Every version needs its own `url` element with the complete set. Example in [implementation/robots-and-sitemaps.md](implementation/robots-and-sitemaps.md).

**Order of work on a faulty site:** targets (status, canonical) first, then codes, then return links. The later checks give false results while targets redirect.

**When a translation does not exist**, leave it out of the cluster. Do not point to the home page of that language.

## Validation

- `check_hreflang.py` shows no issue for the changed templates.
- The set is identical on all pages of a sample cluster.
- After recrawling, which takes weeks for large clusters, the Performance report by country shows the right pages. Google needs to crawl *both* sides of a pair before the link counts.

## Troubleshooting

| Observation | Likely cause | Check |
|---|---|---|
| Annotations are right, wrong country shown | Not recrawled, pages identical, or the local page is much weaker | Last crawl date of both, Google-selected canonical |
| Local pages reported as duplicates | Same language and text | Add real differences, or accept it |
| Only the English version is indexed | IP redirect, or versions reachable only through a script | Request without cookies, `extract_links.py --uncrawlable` |
| Snippet shows the wrong currency | Prices chosen by IP | Fetch from another country, own URL per currency |
| Return link error although both pages are linked | Slash, http or parameter variant of the URL | Compare character by character |
| Hreflang of the sitemap ignored | Missing `xhtml` namespace, or the page itself is not listed | `validate_sitemap.py` |

## Prevention

- Generate all annotations from one table that knows every version of a page and its publication state.
- Remove a version from the whole cluster when it is unpublished.
- Run `check_hreflang.py --crawl crawl --fail-on medium` after each release and after each new country.

Sources: [sources.md](sources.md), section "International and mobile".
