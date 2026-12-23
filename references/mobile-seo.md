# Mobile SEO

Read this for mobile-first indexing, parity between mobile and desktop, separate mobile sites, viewport and mobile navigation.

## Contents

- [Concept](#concept)
- [How it works](#how-it-works): three configurations, parity, hidden content
- [SEO implications](#seo-implications)
- [Common problems](#common-problems)
- [Diagnostic method](#diagnostic-method)
- [Tools](#tools)
- [Implementation](#implementation)
- [Validation](#validation)
- [Troubleshooting](#troubleshooting)
- [Prevention](#prevention)

## Concept

Google indexes what the smartphone crawler gets. Content, links, directives and markup that exist only on desktop do not count, for desktop searches either. The question is therefore not "is there a mobile version" but "is the mobile version complete".

## How it works

### Three configurations

| Configuration | URL | HTML | Risk | Needs |
|---|---|---|---|---|
| Responsive | Same | Same, layout through CSS | Low. Recommended | Viewport tag |
| Dynamic serving | Same | Different per user agent | Parity, caches | `Vary: User-Agent`, correct detection |
| Separate URLs (`m.`) | Different | Different | Highest | Annotations in both directions, redirects per device, two sets of everything |

For separate URLs: the desktop page carries `rel="alternate" media="only screen and (max-width: 640px)"` to the mobile one, the mobile page carries `rel="canonical"` to the desktop one, and hreflang links mobile to mobile and desktop to desktop. Moving to responsive removes this whole class of faults, and is a migration with redirects.

### Parity

| Element | Must be equal on mobile |
|---|---|
| Main text and headings | Same meaning, may be arranged differently |
| Title, description, robots, canonical logic | Same |
| Structured data | Same types, URLs of the version it is on |
| Internal links | Especially category navigation, breadcrumbs, related pages |
| Images and videos | Same quality, stable URLs, same alt texts |
| hreflang | Present on both |

### Hidden content

Text in accordions, tabs and "read more" areas counts in full, if it is in the DOM on load. Text that is fetched after a tap does not.

## SEO implications

- A shortened mobile version removes text and links from the index, regardless of what the desktop shows.
- The viewport tag has no ranking value in itself. Without it, phones show a tiny desktop page and visitors leave.
- Overlays that cover the page after arriving from search can harm. Small banners are fine. Where the law demands a consent or age check, show it above the content without redirecting: if every URL redirects to one consent page, only that page remains in search.
- Core Web Vitals are judged separately for mobile and desktop. The mobile values are usually the weaker ones.

## Common problems

| Problem | Signal | Root causes to test |
|---|---|---|
| No viewport tag | `viewport_missing` | Old template, print or landing page |
| Text or links missing on mobile | Comparison of user agents | "Load on demand" for phones, other template |
| Burger menu without links | `link_uncrawlable` | Menu created on tap by JavaScript |
| Mobile page carries noindex | Classification with a mobile user agent | Separate template |
| Device redirect to the wrong page | All to the mobile home page | Rule without path |
| Crawler gets the desktop version | Detection by an old list | Cache without variant |

## Diagnostic method

1. **Determine the configuration.** Same HTML for both user agents means responsive.
   ```
   scripts/rendering/compare_user_agents.py --url https://example.com/services/ --agent browser-desktop --agent browser-mobile
   ```
2. **Compare the rendered mobile page with the rendered desktop page:** word count, headings, links, markup, robots, canonical. In DevTools, switch the device mode on *before* loading.
3. **Check the menu in the HTML.** Are the category links there before the menu is opened?
   ```
   scripts/links/extract_links.py --url https://example.com/ --user-agent browser-mobile
   ```
4. **Look at Google's view:** screenshot and HTML in URL Inspection come from the smartphone crawler.
5. **Separate URLs:** test annotations and redirects in both directions, for one page of each template.
6. **Operate it once:** one hand, mid-range phone, slow network. Navigation, filter, form, purchase.

## Tools

`compare_user_agents.py`, `compare_rendered.py`, URL Inspection, Chrome DevTools device mode, Lighthouse on mobile. Google's separate mobile-friendly test was retired in 2023, use Lighthouse instead.

## Implementation

```html
<meta name="viewport" content="width=device-width, initial-scale=1">
```

Do not add `maximum-scale=1` or `user-scalable=no`. Both prevent zooming, which people with impaired sight need.

A menu that is in the HTML and only shown by the button:

```html
<nav aria-label="Main">
  <button type="button" aria-expanded="false" aria-controls="menu">Menu</button>
  <ul id="menu" hidden>
    <li><a href="/boots/">Boots</a></li>
    <li><a href="/repairs/">Repairs</a></li>
  </ul>
</nav>
<script>
  const button = document.querySelector('[aria-controls="menu"]');
  button.addEventListener("click", () => {
    const open = button.getAttribute("aria-expanded") === "true";
    button.setAttribute("aria-expanded", String(!open));
    document.getElementById("menu").hidden = open;
  });
</script>
```

Dynamic serving needs the header, or caches deliver the wrong version:

```http
Vary: User-Agent
```

Responsive images: [core-web-vitals.md](core-web-vitals.md).

## Validation

- Both user agents receive the same directives, main text and links.
- Rendered HTML in URL Inspection contains the menu links and the full text.
- `viewport_missing` no longer appears in a new crawl.
- For separate URLs: each mobile page is canonicalized to its own desktop partner.

## Troubleshooting

| Observation | Likely cause | Check |
|---|---|---|
| Text appears on the phone, not in the index | Loaded after a tap | Source and rendered HTML without interaction |
| Google shows the `m.` address on desktop | Annotation missing in one direction | Both heads |
| Desktop page in the cache of phones | `Vary` missing | Response headers, CDN settings |
| Horizontal scrolling | Fixed widths, tables, embeds | Device mode at 360 px |

## Prevention

- Review and test designs in the mobile view first.
- Add a parity check for each template to the release test.

Sources: [sources.md](sources.md), section "International and mobile".
