# Accessibility and technical SEO

Read this when a finding concerns headings, links, alt text, language attributes, forms or ARIA, or when someone claims that accessibility is a ranking factor.

## Contents

- [Concept](#concept)
- [How it works](#how-it-works): what both sides need
- [SEO implications](#seo-implications): requirement or ranking factor?
- [Common problems](#common-problems)
- [Diagnostic method](#diagnostic-method)
- [Tools](#tools)
- [Implementation](#implementation)
- [Validation](#validation)
- [Troubleshooting](#troubleshooting)
- [Prevention](#prevention)

## Concept

Screen readers and crawlers both work with the structure of the HTML instead of its appearance. Many repairs therefore help both. But they are two different obligations: accessibility is about people being able to use the site, and in many countries it is law (in the EU, the European Accessibility Act has applied since 28 June 2025 and covers online shops, among others). It does not need an SEO argument, and it must not be sold with a false one.

This module covers the overlap. It is not an accessibility audit and does not replace a WCAG evaluation with real users and assistive technology.

## How it works

| Element | People need it because | Search engines use it to |
|---|---|---|
| `<a href>` with text | Links are announced and operated by keyboard | Find pages, understand the topic of the target |
| Headings | Screen reader users jump from heading to heading | Understand the structure, sometimes for the title link |
| `alt` | Replaces the image | Understand images, anchor text of image links |
| `lang` attribute | Pronunciation of the screen reader | Not used by Google. It reads the text itself |
| `<nav>`, `<main>`, `<header>` | Jump marks | Little documented use. Harmless |
| `<title>` | First announcement of the page | Title link |
| Labels in forms | Purpose of a field | None |
| Contrast, focus, target size | Seeing and operating | None directly |
| Transcripts, captions | Deaf people, silent situations | Text that can be indexed |

## SEO implications

| Statement | Assessment |
|---|---|
| "Accessibility is a Google ranking factor" | Not documented. Do not claim it |
| "A page needs exactly one H1" | Not a Google requirement. Several do not harm. No H1 makes the main title harder to find |
| "Heading levels in the wrong order hurt rankings" | No. For screen reader users the order matters |
| "Missing alt texts hurt" | Relevant for image search and for linked images. Not a general ranking problem |
| "ARIA helps SEO" | No. Wrong ARIA harms people |
| "Invalid HTML hurts rankings" | Only if it changes how the page is read, such as a broken head or an unclosed comment |

Consequence for reports: give such findings their own section or the label "accessibility". Priority for people can be high while search impact is low. Say both.

## Common problems

| Problem | Code | Root causes to test |
|---|---|---|
| No H1 | `h1_missing` | Title as an image or a `div`, page builder |
| No `lang` | `lang_missing` | Own theme |
| Images without `alt` | `image_alt_missing` | Field not filled, or missing in the template |
| Links without text | `link_without_text` | Icon links, image links without alt |
| Elements that behave like links | `link_uncrawlable` | `div` with a click handler |
| Focus is invisible | Manual test | `outline: none` |
| Menu cannot be opened by keyboard | Manual test | Opens on hover only |

## Diagnostic method

1. **Automatic part** for all pages. It finds a minority of the problems.
   ```
   scripts/metadata/find_missing.py --crawl crawl
   scripts/metadata/check_image_alt.py --crawl crawl
   ```
2. **Distinguish** a missing `alt` from an empty one. `alt=""` is correct for decoration. In a link that contains only an image, it is a fault.
3. **Keyboard:** Tab through the page. Is the focus visible, the order logical, everything reachable, nothing a trap?
4. **Structure:** list the headings. Do they work as a table of contents?
5. **Template or content?** Forty thousand images without `alt` are usually one missing line in one template.
6. **Refer** a complete assessment to specialists when legal conformity is at stake.

## Tools

| Tool | Use |
|---|---|
| `find_missing.py`, `check_image_alt.py`, `extract_links.py` | Titles, H1, lang, alt and link texts across many pages |
| Lighthouse, axe DevTools, WAVE | Automatic checks of single pages |
| Accessibility tree in Chrome DevTools | What a screen reader gets |
| W3C HTML validator | Structure faults |
| NVDA (Windows), VoiceOver (macOS, iOS) | Real test |

## Implementation

```html
<!-- Icon link: hidden from the screen reader, text for everyone else -->
<a href="/cart/"><svg aria-hidden="true" focusable="false"></svg><span class="visually-hidden">Shopping cart</span></a>

<!-- Image that informs, image that decorates -->
<img src="/img/sole-worn.jpg" alt="Boot sole with worn heel edge" width="800" height="600">
<img src="/img/divider.svg" alt="" width="600" height="20">
```

```css
.visually-hidden {
  position: absolute; width: 1px; height: 1px; margin: -1px; padding: 0;
  overflow: hidden; clip-path: inset(50%); white-space: nowrap; border: 0;
}
:focus-visible { outline: 3px solid currentColor; outline-offset: 2px; }
```

**First rule of ARIA:** a native element is better than a role. `<button>` instead of `<div role="button">`, `<a href>` instead of `<span role="link">`.

**Writing alt texts:** what does the image say at this place? No keyword lists, no "image of". In links, name the target. Large collections: write them for the important templates and products first. Generated texts need a review by a person.

## Validation

- New crawl without the codes for the template.
- Keyboard test repeated, focus visible.
- For linked images, `extract_links.py` shows a meaningful anchor.

## Troubleshooting

| Observation | Likely cause | Check |
|---|---|---|
| Script reports a missing alt, CMS has one | Theme does not print the field | Source of the template |
| Screen reader reads file names | `alt` missing completely | `alt=""` for decoration |
| Lighthouse 100, users complain | Automatic tests cover only part | Keyboard and screen reader test |
| Overlay widget installed, faults remain | Widgets do not repair the source | Correct the templates |

## Prevention

- Components with built-in labels, focus and alt fields, so that editors cannot forget them.
- Automatic checks (axe or Lighthouse) in the build, one manual keyboard test per release.

Sources: [sources.md](sources.md), sections "Titles, snippets, images and accessibility" and "Security and spam".
