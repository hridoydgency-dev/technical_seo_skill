# Implementation: structured data examples

Read this to write or check JSON-LD for a certain type. Concept, integrity rules and diagnosis: [structured-data.md](../structured-data.md). Faults: [invalid-structured-data.md](../troubleshooting/invalid-structured-data.md). Values in the examples are invented. Print only what the page shows.

## Contents

- [Before writing markup](#before-writing-markup)
- [Generate instead of typing](#generate-instead-of-typing)
- [Validate every type](#validate-every-type)
- Company and site: [Organization](#organization) · [LocalBusiness](#localbusiness) · [WebSite and WebPage](#website-and-webpage) · [BreadcrumbList](#breadcrumblist) · [Service](#service)
- Content: [Article and BlogPosting](#article-and-blogposting) · [Person and ProfilePage](#person-and-profilepage) · [VideoObject](#videoobject) · [ImageObject](#imageobject) · [Recipe](#recipe) · [Course](#course)
- Selling: [Product and Offer](#product-and-offer) · [ProductGroup](#productgroup) · [AggregateRating and Review](#aggregaterating-and-review) · [SoftwareApplication](#softwareapplication)
- Dates: [Event](#event) · [JobPosting](#jobposting)
- [Types without a display today](#types-without-a-display-today)

## Before writing markup

1. **One generator per entity.** Look at what theme, plugins and tag manager print already.
2. **One data source for page and markup.** A price that is typed twice is wrong sooner or later.
3. **Encoder, not text assembly.** Build an object, print it with the JSON function of the language, and replace `<` by `\u003c`.
4. **Leave out what is unknown.** An empty property is worse than none.
5. **Special cases first:** sold out, no reviews, no image, quotes in the title, cancelled, expired.

"Required" and "recommended" below mean Google's documentation for the feature, checked on 2026-12-22. Meeting them makes a page eligible. It never guarantees a display.

## Generate instead of typing

The examples below show the target. This script produces it from facts, for these types and their subtypes:

```
scripts/structured-data/generate_jsonld.py --fact-sheet LocalBusiness --out branch.json
scripts/structured-data/generate_jsonld.py --data branch.json
```

It accepts simple values (`"price": "189,00 €"`, `"opening_hours": "Mon-Fri 10:00-19:00"`), writes the documented form, and leaves gaps open. Steps, limits and requests to decline: [schema-generation.md](../../workflows/schema-generation.md).

## Validate every type

```
scripts/structured-data/validate_structured_data.py --url-file templates.txt
scripts/structured-data/extract_jsonld.py --url-file templates.txt --out markup.csv
```

| Question | Tool |
|---|---|
| Is the JSON readable, are Google's properties there, do two blocks contradict each other? | `validate_structured_data.py`, many pages at once |
| Does Google accept the live page for the feature? | Rich Results Test |
| Does the type have no Google feature (WebSite, WebPage, Service, Person)? | Schema Markup Validator |
| Has Google read it on the indexed page? | URL Inspection and the rich result reports |

No tool notices invented or invisible values. Compare price, rating, date and author with the page by eye.

## Organization

**Use it for.** The company behind the site, once, on the home page or the about page. Choose the most specific type that is true, such as `OnlineStore` or `NewsMediaOrganization`.

**Google shows.** Logo and company details in the knowledge panel and in some results.

**Required.** Nothing. **Recommended.** `name`, `url`, `logo` (at least 112 × 112 pixels, fetchable), `address`, `telephone` or `email` or `contactPoint`, `sameAs`, `description`.

```json
{
  "@context": "https://schema.org",
  "@type": "OnlineStore",
  "@id": "https://www.example.com/#organization",
  "name": "Example Workshop",
  "legalName": "Example Workshop GmbH",
  "url": "https://www.example.com/",
  "logo": "https://www.example.com/img/logo-512.png",
  "description": "Handmade leather boots and a repair service.",
  "telephone": "+49 30 23125 014",
  "email": "service@example.com",
  "address": {
    "@type": "PostalAddress",
    "streetAddress": "Musterstrasse 12",
    "postalCode": "10115",
    "addressLocality": "Berlin",
    "addressCountry": "DE"
  },
  "sameAs": ["https://www.linkedin.com/company/example-workshop"]
}
```

**Common errors.** Different names or logos from theme and plugin. The logo is blocked by robots.txt. `sameAs` lists partners or share links instead of the company's own profiles. A rating of the own company.

**Troubleshooting.** The wrong logo appears: check which block Google reads with the Rich Results Test, then whether the home page was crawled after the change.

## LocalBusiness

**Use it for.** One place that customers can visit, on the page of that place. A chain has one page and one entity per branch. Choose the subtype, such as `ShoeStore` or `Dentist`.

**Google shows.** Business details in some results. The Google Business Profile is maintained separately, and both should agree.

**Required.** `name`, `address`. **Recommended.** `geo` with at least five decimals, `openingHoursSpecification`, `telephone`, `url`, `priceRange` with fewer than 100 characters.

```json
{
  "@context": "https://schema.org",
  "@type": "ShoeStore",
  "@id": "https://www.example.com/stores/berlin/#store",
  "name": "Example Workshop Berlin",
  "url": "https://www.example.com/stores/berlin/",
  "image": "https://www.example.com/img/store-berlin.jpg",
  "telephone": "+49 30 23125 014",
  "priceRange": "€€",
  "address": {
    "@type": "PostalAddress",
    "streetAddress": "Musterstrasse 12",
    "postalCode": "10115",
    "addressLocality": "Berlin",
    "addressCountry": "DE"
  },
  "geo": { "@type": "GeoCoordinates", "latitude": 52.53041, "longitude": 13.38432 },
  "openingHoursSpecification": [
    { "@type": "OpeningHoursSpecification", "dayOfWeek": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"], "opens": "10:00", "closes": "19:00" },
    { "@type": "OpeningHoursSpecification", "dayOfWeek": "Saturday", "opens": "10:00", "closes": "16:00" },
    { "@type": "OpeningHoursSpecification", "opens": "00:00", "closes": "00:00", "validFrom": "2026-12-25", "validThrough": "2026-12-26" }
  ],
  "parentOrganization": { "@id": "https://www.example.com/#organization" }
}
```

`opens` and `closes` both at `00:00` with dates mean closed on these days.

**Common errors.** The address of the head office on every branch page. Opening hours that differ from the text. Stars for the own business: Google does not show them, because they are self-serving. `additionalType` instead of a list in `@type`.

**Troubleshooting.** Google shows old opening hours: correct the Business Profile first, then page and markup.

## WebSite and WebPage

**Use it for.** `WebSite` on the home page only, to name the site. `WebPage` to connect the parts of a graph, if the generator offers it.

**Google shows.** The site name comes from `WebSite`, together with title, headings and other signals. `WebPage` has no display.

**Required.** `WebSite`: `name`, `url`. **Recommended.** `alternateName` for a short form or abbreviation.

```json
{
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "WebSite",
      "@id": "https://www.example.com/#website",
      "name": "Example Workshop",
      "alternateName": ["EW", "example.com"],
      "url": "https://www.example.com/",
      "publisher": { "@id": "https://www.example.com/#organization" }
    },
    {
      "@type": "WebPage",
      "@id": "https://www.example.com/",
      "url": "https://www.example.com/",
      "name": "Handmade leather boots",
      "isPartOf": { "@id": "https://www.example.com/#website" },
      "inLanguage": "en"
    }
  ]
}
```

**Common errors.** `WebSite` for a directory such as `/uk/`: site names exist per domain and subdomain only. Keywords in `name`. A `SearchAction`: the search box in results is gone since November 2024.

**Troubleshooting.** The domain is shown instead of the name: the home page must be crawlable, `url` must be its canonical, and title, `og:site_name` and `name` should agree. The Rich Results Test does not cover site names. Changes take days to weeks.

## BreadcrumbList

**Use it for.** The way from a higher page to this one, as visitors see it.

**Google shows.** The path instead of the URL, on desktop only.

**Required.** `itemListElement` with at least two `ListItem` entries, each with `position`, `name` and, except for the last, `item`.

```json
{
  "@context": "https://schema.org",
  "@type": "BreadcrumbList",
  "itemListElement": [
    { "@type": "ListItem", "position": 1, "name": "Boots", "item": "https://www.example.com/boots/" },
    { "@type": "ListItem", "position": 2, "name": "Hiking boots", "item": "https://www.example.com/boots/hiking/" },
    { "@type": "ListItem", "position": 3, "name": "Trail Boot X2" }
  ]
}
```

**Common errors.** Positions that start at 0 or repeat. Links to redirects or to filtered lists. Theme and SEO plugin print two different paths. Several paths are allowed, if visitors can reach the page in several ways.

**Troubleshooting.** "Missing field item": an entry before the last has no address, often a category without its own page.

## Service

**Use it for.** Describing a service, its provider and its area, for systems that read schema.org.

**Google shows.** Nothing. Say so before somebody pays for it.

**Required.** Nothing. **Useful.** `name`, `serviceType`, `provider`, `areaServed`, `offers`.

```json
{
  "@context": "https://schema.org",
  "@type": "Service",
  "@id": "https://www.example.com/services/boot-repair/#service",
  "name": "Boot repair",
  "serviceType": "Shoe repair",
  "description": "New soles, seams and zips within five working days.",
  "url": "https://www.example.com/services/boot-repair/",
  "provider": { "@type": "Organization", "@id": "https://www.example.com/#organization", "name": "Example Workshop" },
  "areaServed": { "@type": "City", "name": "Berlin" }
}
```

**Common errors.** Stars on a `Service`: the type is not among those that Google supports for review snippets. `Product` for a service, in order to obtain stars.

**Troubleshooting.** The Rich Results Test finds no items: expected. Use the Schema Markup Validator.

## Article and BlogPosting

**Use it for.** Editorial content. `NewsArticle` for news, `BlogPosting` for blog posts, `Article` for the rest. The properties are the same.

**Google shows.** Better chosen title, image and date in results. No special frame.

**Required.** Nothing. **Recommended.** `headline`, `image`, `datePublished`, `dateModified`, `author.name`, `author.url`.

```json
{
  "@context": "https://schema.org",
  "@type": "BlogPosting",
  "mainEntityOfPage": "https://www.example.com/blog/waxing-boots/",
  "headline": "How often should leather boots be waxed?",
  "image": [
    "https://www.example.com/img/waxing-1x1.jpg",
    "https://www.example.com/img/waxing-4x3.jpg",
    "https://www.example.com/img/waxing-16x9.jpg"
  ],
  "datePublished": "2026-03-04T09:00:00+01:00",
  "dateModified": "2026-11-18T10:30:00+01:00",
  "author": [
    { "@type": "Person", "name": "Maya Lind", "jobTitle": "Shoemaker", "url": "https://www.example.com/team/maya-lind/" },
    { "@type": "Person", "name": "Jonas Weber", "url": "https://www.example.com/team/jonas-weber/" }
  ],
  "publisher": { "@type": "Organization", "name": "Example Workshop", "url": "https://www.example.com/" }
}
```

**Common errors.** Two authors in one `name`. Titles or "by" inside `author.name`. `dateModified` set by every build, although nothing changed. The logo as article image. Dates without time zone.

**Troubleshooting.** Google shows a wrong date: visible date, `datePublished`, `dateModified` and `lastmod` in the sitemap must tell the same story. Remove other dates near the headline.

## Person and ProfilePage

**Use it for.** `ProfilePage` for a page about one person or account: author page, employee page, forum profile. `Person` alone as author, employee or performer inside other types.

**Google shows.** `ProfilePage` can help Google to understand and show creators, for example in discussions. `Person` alone has no display.

**Required.** `mainEntity` with `name` or `alternateName`. **Recommended.** `dateCreated`, `dateModified`, and for the person `image`, `sameAs`, `description`, `identifier`, `interactionStatistic`.

```json
{
  "@context": "https://schema.org",
  "@type": "ProfilePage",
  "dateCreated": "2024-02-12T08:00:00+01:00",
  "dateModified": "2026-10-02T14:20:00+02:00",
  "mainEntity": {
    "@type": "Person",
    "@id": "https://www.example.com/team/maya-lind/#person",
    "name": "Maya Lind",
    "jobTitle": "Master shoemaker",
    "description": "Repairs boots since 2009 and writes about leather care.",
    "image": "https://www.example.com/img/maya-lind.jpg",
    "worksFor": { "@id": "https://www.example.com/#organization" },
    "sameAs": ["https://www.linkedin.com/in/maya-lind-example"]
  }
}
```

**Common errors.** Invented authors or qualifications. This is deception, not optimisation. One `ProfilePage` for a list of the whole team. A company home page marked as profile.

**Troubleshooting.** The author link in `Article` leads to a 404 or to an archive with noindex: give the author a real page, or name the person without `url`.

## VideoObject

**Use it for.** A video that visitors can play on this page.

**Google shows.** Video results, key moments and a live badge. The video tab and video mode need a page whose main purpose is the video.

**Required.** `name`, `thumbnailUrl`, `uploadDate`. **Recommended.** `contentUrl` (or `embedUrl`), `description`, `duration`, `hasPart` for key moments, `expires` for videos that end.

```json
{
  "@context": "https://schema.org",
  "@type": "VideoObject",
  "name": "How to wax leather boots",
  "description": "Cleaning, waxing and polishing in four minutes.",
  "thumbnailUrl": ["https://www.example.com/video/boot-care-16x9.jpg"],
  "uploadDate": "2026-03-04T09:00:00+01:00",
  "duration": "PT4M12S",
  "contentUrl": "https://www.example.com/video/boot-care.mp4",
  "embedUrl": "https://www.example.com/embed/boot-care",
  "hasPart": [
    { "@type": "Clip", "name": "Cleaning", "startOffset": 15, "endOffset": 80, "url": "https://www.example.com/guides/boot-care?t=15" },
    { "@type": "Clip", "name": "Waxing", "startOffset": 80, "endOffset": 190, "url": "https://www.example.com/guides/boot-care?t=80" }
  ]
}
```

**Common errors.** Thumbnail or file with an address that expires. The same thumbnail for all videos. The player appears only after a click or a consent, so Google sees no video. Markup on a page without the video.

**Troubleshooting.** "Video isn't on a watch page" in the report: normal for articles with a video. Build a separate page only if the video deserves one.

## ImageObject

**Use it for.** Rights and credit of own photos and graphics. As logo or image inside other types, a URL is enough.

**Google shows.** Creator, credit and the badge "Licensable" in Google Images.

**Required.** `contentUrl` and at least one of `creator`, `creditText`, `copyrightNotice`, `license`. **Recommended.** `license`, `acquireLicensePage`.

```json
{
  "@context": "https://schema.org",
  "@type": "ImageObject",
  "contentUrl": "https://www.example.com/img/workshop-berlin.jpg",
  "license": "https://www.example.com/image-licence/",
  "acquireLicensePage": "https://www.example.com/image-licence/#request",
  "creditText": "Example Workshop",
  "creator": { "@type": "Person", "name": "Jonas Weber" },
  "copyrightNotice": "Example Workshop"
}
```

**Common errors.** Markup on one page only, although several pages use the image. `contentUrl` names a small preview. Licence data for stock photos of others.

**Troubleshooting.** IPTC data in the file does the same job and travels with it. If an optimiser removes it, use the markup.

## Recipe

**Use it for.** One dish on one page. Not for cosmetics, crafts or lists.

**Google shows.** Image, rating, time and calories in results, carousels for lists of recipes.

**Required.** `name`, `image`. **Recommended.** `author`, `datePublished`, `description`, `prepTime`, `cookTime`, `totalTime`, `recipeYield`, `recipeIngredient`, `recipeInstructions`, `recipeCategory`, `recipeCuisine`, `nutrition.calories`, `aggregateRating`.

```json
{
  "@context": "https://schema.org",
  "@type": "Recipe",
  "name": "Lentil stew with carrots",
  "image": ["https://www.example.com/img/lentil-stew-16x9.jpg"],
  "author": { "@type": "Person", "name": "Maya Lind", "url": "https://www.example.com/team/maya-lind/" },
  "datePublished": "2026-01-15",
  "description": "A stew for cold days that is better on the second day.",
  "recipeCuisine": "German",
  "recipeCategory": "Main course",
  "prepTime": "PT15M",
  "cookTime": "PT40M",
  "totalTime": "PT55M",
  "recipeYield": "4 servings",
  "nutrition": { "@type": "NutritionInformation", "calories": "390 calories" },
  "recipeIngredient": ["300 g brown lentils", "3 carrots", "1 onion", "1.2 l vegetable stock"],
  "recipeInstructions": [
    { "@type": "HowToStep", "name": "Fry", "text": "Fry the chopped onion and carrots for five minutes.", "url": "https://www.example.com/recipes/lentil-stew/#step1" },
    { "@type": "HowToStep", "name": "Simmer", "text": "Add lentils and stock and simmer for 35 minutes.", "url": "https://www.example.com/recipes/lentil-stew/#step2" }
  ]
}
```

**Common errors.** Times without `PT`. All ingredients in one text. Calories without `recipeYield`. Ratings that the page does not show.

**Troubleshooting.** Warnings for missing recommended properties do not prevent the display. Fill them if the information exists, never with invented values.

## Course

**Use it for.** Lists of at least three courses, on one page or as an overview with detail pages.

**Google shows.** A course list, in English only. The richer "course info" display was withdrawn in 2025.

**Required.** Per course `name` and `description` (about 60 characters are shown). `ItemList` around them with `position` and `url`. **Recommended.** `provider`.

```json
{
  "@context": "https://schema.org",
  "@type": "ItemList",
  "itemListElement": [
    {
      "@type": "ListItem",
      "position": 1,
      "item": {
        "@type": "Course",
        "url": "https://www.example.com/courses/#repair-basics",
        "name": "Repair basics",
        "description": "Change soles and heels in one weekend.",
        "provider": { "@type": "Organization", "name": "Example Workshop", "sameAs": "https://www.example.com/" }
      }
    },
    {
      "@type": "ListItem",
      "position": 2,
      "item": {
        "@type": "Course",
        "url": "https://www.example.com/courses/#leather-care",
        "name": "Leather care",
        "description": "Clean, wax and store leather correctly.",
        "provider": { "@type": "Organization", "name": "Example Workshop", "sameAs": "https://www.example.com/" }
      }
    },
    {
      "@type": "ListItem",
      "position": 3,
      "item": {
        "@type": "Course",
        "url": "https://www.example.com/courses/#boot-making",
        "name": "Boot making",
        "description": "Build a pair of boots in five days.",
        "provider": { "@type": "Organization", "name": "Example Workshop", "sameAs": "https://www.example.com/" }
      }
    }
  ]
}
```

On an overview page, each `ListItem` has only `position` and `url`, and each detail page carries its own `Course`.

**Common errors.** One course only. Price or slogans in the name. Mixed form: links to other pages together with full details.

**Troubleshooting.** Valid but invisible on a site in another language: the display exists in English only.

## Product and Offer

**Use it for.** One product on one page. Not for categories, and not for "similar products" below.

**Google shows.** Two features with different demands. **Required.** Depends on the feature:

| Feature | Page | Required |
|---|---|---|
| Product snippet: price, rating, availability in results | Any page about one product, also tests and comparisons | `name` and at least one of `offers`, `review`, `aggregateRating` |
| Merchant listing: Shopping surfaces, shipping, returns | Page where the product can be bought | `name`, `image`, `offers.price` above 0, `offers.priceCurrency` |

**Recommended.** `brand.name`, `description`, `gtin` or `mpn`, `sku`, `offers.availability`, `offers.itemCondition`, `offers.url`, `offers.shippingDetails`, `offers.hasMerchantReturnPolicy`.

```json
{
  "@context": "https://schema.org",
  "@type": "Product",
  "@id": "https://www.example.com/products/trail-boot-x2#product",
  "name": "Trail Boot X2",
  "description": "Waterproof hiking boot made of nubuck leather, 620 g per boot.",
  "image": ["https://www.example.com/img/trail-boot-x2-front.jpg", "https://www.example.com/img/trail-boot-x2-sole.jpg"],
  "sku": "TBX2-42-BR",
  "gtin13": "9521234543213",
  "brand": { "@type": "Brand", "name": "Example Workshop" },
  "offers": {
    "@type": "Offer",
    "url": "https://www.example.com/products/trail-boot-x2",
    "price": 189.00,
    "priceCurrency": "EUR",
    "availability": "https://schema.org/InStock",
    "itemCondition": "https://schema.org/NewCondition",
    "shippingDetails": {
      "@type": "OfferShippingDetails",
      "shippingRate": { "@type": "MonetaryAmount", "value": 4.90, "currency": "EUR" },
      "shippingDestination": { "@type": "DefinedRegion", "addressCountry": "DE" },
      "deliveryTime": {
        "@type": "ShippingDeliveryTime",
        "handlingTime": { "@type": "QuantitativeValue", "minValue": 0, "maxValue": 1, "unitCode": "DAY" },
        "transitTime": { "@type": "QuantitativeValue", "minValue": 1, "maxValue": 3, "unitCode": "DAY" }
      }
    },
    "hasMerchantReturnPolicy": {
      "@type": "MerchantReturnPolicy",
      "applicableCountry": "DE",
      "returnPolicyCategory": "https://schema.org/MerchantReturnFiniteReturnWindow",
      "merchantReturnDays": 30,
      "returnMethod": "https://schema.org/ReturnByMail",
      "returnFees": "https://schema.org/FreeReturn"
    }
  }
}
```

If shipping and returns are the same for all products, describe them once: in Merchant Center or at the `Organization`.

**Common errors.** `"price": "189,00 €"` instead of a number with a dot. `InStock` for everything. A price that scripts change after loading. An invented GTIN. `AggregateOffer` for sizes: it means several sellers of the same product.

**Troubleshooting.** "Price mismatch" in Merchant Center: compare feed, markup and visible price for the same country, currency and variant, without cookies. No `Product` found by Google: the markup must be in the first HTML, because Shopping crawls depend on it.

## ProductGroup

**Use it for.** Variants of one product, such as colour and size. If all variants share one page, nest them. If each has its own page, repeat the group there and name the variant with `inProductGroupWithID`.

**Google shows.** Variants together with product results.

**Required.** `name`. **Recommended.** `productGroupID`, `variesBy` with full addresses, `hasVariant`, `brand`, `description`. Each variant needs what a `Product` needs, and its own `sku` or `gtin`.

```json
{
  "@context": "https://schema.org",
  "@type": "ProductGroup",
  "@id": "https://www.example.com/products/trail-boot-x2#group",
  "name": "Trail Boot X2",
  "description": "Waterproof hiking boot made of nubuck leather.",
  "url": "https://www.example.com/products/trail-boot-x2",
  "brand": { "@type": "Brand", "name": "Example Workshop" },
  "productGroupID": "TBX2",
  "variesBy": ["https://schema.org/size", "https://schema.org/color"],
  "hasVariant": [
    {
      "@type": "Product",
      "name": "Trail Boot X2, brown, 42",
      "sku": "TBX2-42-BR",
      "color": "brown",
      "size": "42",
      "image": "https://www.example.com/img/trail-boot-x2-brown.jpg",
      "offers": { "@type": "Offer", "url": "https://www.example.com/products/trail-boot-x2?color=brown&size=42", "price": 189.00, "priceCurrency": "EUR", "availability": "https://schema.org/InStock" }
    },
    {
      "@type": "Product",
      "name": "Trail Boot X2, black, 43",
      "sku": "TBX2-43-BL",
      "color": "black",
      "size": "43",
      "image": "https://www.example.com/img/trail-boot-x2-black.jpg",
      "offers": { "@type": "Offer", "url": "https://www.example.com/products/trail-boot-x2?color=black&size=43", "price": 179.00, "priceCurrency": "EUR", "availability": "https://schema.org/OutOfStock" }
    }
  ]
}
```

**Common errors.** `variesBy` with free text such as "colour". The same `sku` twice. Addresses of variants that do not preselect the variant.

**Troubleshooting.** All variants show the price of the first: the address must lead to a page that shows exactly this variant and price without a click.

## AggregateRating and Review

**Use it for.** Ratings of a product, book, recipe, event, app, film, course or a business reviewed by a different site. Nest them in the rated item.

**Google shows.** Stars, number of ratings, sometimes a sentence from a review.

**Required.** `AggregateRating`: `ratingValue` and `ratingCount` or `reviewCount`. `Review`: `author` with fewer than 100 characters and `reviewRating.ratingValue`. If not nested, `itemReviewed` with `name`. **Recommended.** `bestRating` and `worstRating` for scales other than 1 to 5, `datePublished`.

```json
{
  "@context": "https://schema.org",
  "@type": "Product",
  "name": "Trail Boot X2",
  "image": "https://www.example.com/img/trail-boot-x2-front.jpg",
  "aggregateRating": { "@type": "AggregateRating", "ratingValue": 4.6, "reviewCount": 87 },
  "review": [
    {
      "@type": "Review",
      "author": { "@type": "Person", "name": "Lena K." },
      "datePublished": "2026-10-19",
      "reviewBody": "Dry feet after three days of rain. Runs half a size small.",
      "reviewRating": { "@type": "Rating", "ratingValue": 5, "bestRating": 5 }
    }
  ],
  "offers": { "@type": "Offer", "price": 189.00, "priceCurrency": "EUR", "availability": "https://schema.org/InStock" }
}
```

**Common errors.** Ratings that cannot be seen on the page. Ratings of the own company on the own site, also through a widget of a review portal. Values copied from other platforms. A count of 0. Product ratings repeated on category pages.

**Troubleshooting.** Stars vanished: look at the Manual actions report, then whether the item type is still supported and the ratings are visible without a click. Do not try another type to get them back.

## SoftwareApplication

**Use it for.** An app or web application on its own page. `MobileApplication` and `WebApplication` are supported as well.

**Google shows.** Rating and price in results.

**Required.** `name`, `offers.price` (0 if free), and `aggregateRating` or `review`. **Recommended.** `applicationCategory`, `operatingSystem`.

```json
{
  "@context": "https://schema.org",
  "@type": "MobileApplication",
  "name": "Boot Size Finder",
  "operatingSystem": "Android, iOS",
  "applicationCategory": "UtilitiesApplication",
  "offers": { "@type": "Offer", "price": 0, "priceCurrency": "EUR" },
  "aggregateRating": { "@type": "AggregateRating", "ratingValue": 4.3, "ratingCount": 1250 }
}
```

**Common errors.** No ratings, but the type is used in the hope of a display. `VideoGame` alone: combine it with another application type. The price of the smallest plan although the page shows no price.

**Troubleshooting.** Without honest ratings on the page the feature is out of reach. Leave the type out or accept that it only describes the app.

## Event

**Use it for.** One event at a place people can go to, on its own page. Not for opening hours, offers or courses without a date.

**Google shows.** Event listings with date and place.

**Required.** `name`, `startDate` with UTC offset, `location` with `address`. **Recommended.** `endDate`, `eventStatus`, `location.name`, `image`, `description`, `offers`, `organizer`, `performer`.

```json
{
  "@context": "https://schema.org",
  "@type": "Event",
  "name": "Boot repair workshop",
  "description": "Repair your own boots together with two shoemakers.",
  "image": "https://www.example.com/img/workshop-16x9.jpg",
  "startDate": "2027-05-08T10:00:00+02:00",
  "endDate": "2027-05-08T16:00:00+02:00",
  "eventStatus": "https://schema.org/EventScheduled",
  "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
  "location": {
    "@type": "Place",
    "name": "Example Workshop Berlin",
    "address": { "@type": "PostalAddress", "streetAddress": "Musterstrasse 12", "postalCode": "10115", "addressLocality": "Berlin", "addressCountry": "DE" }
  },
  "offers": {
    "@type": "Offer",
    "url": "https://www.example.com/events/boot-repair-workshop/",
    "price": 45.00,
    "priceCurrency": "EUR",
    "availability": "https://schema.org/InStock",
    "validFrom": "2027-02-01T09:00:00+01:00"
  },
  "organizer": { "@type": "Organization", "name": "Example Workshop", "url": "https://www.example.com/" }
}
```

A changed date keeps all other values:

| Situation | Change |
|---|---|
| Cancelled | `eventStatus` to `EventCancelled`, keep `startDate` |
| Postponed, new date unknown | `EventPostponed`, keep `startDate` |
| New date known | `EventRescheduled`, new `startDate`, old one in `previousStartDate` |

**Common errors.** Time without offset, or winter offset for a summer date. Online-only events. One page with twenty events and one address. Voucher campaigns as events.

**Troubleshooting.** Past dates remain in results: keep the page, but let `endDate` be correct. The listing ends by itself.

## JobPosting

**Use it for.** One open position on one page with the full description and a way to apply.

**Google shows.** The job search in results.

**Required.** `title`, `description` (complete, as HTML), `datePosted`, `hiringOrganization`, `jobLocation`. For fully remote work `applicantLocationRequirements` and `jobLocationType`. **Recommended.** `validThrough`, `employmentType`, `baseSalary`, `identifier`, `directApply`.

```json
{
  "@context": "https://schema.org",
  "@type": "JobPosting",
  "title": "Shoemaker",
  "description": "<p>You repair boots and advise customers in our Berlin workshop.</p><ul><li>Completed apprenticeship</li><li>38 hours per week</li></ul>",
  "identifier": { "@type": "PropertyValue", "name": "Example Workshop", "value": "BER-2027-03" },
  "datePosted": "2027-01-11",
  "validThrough": "2027-03-31T23:59:59+02:00",
  "employmentType": "FULL_TIME",
  "directApply": true,
  "hiringOrganization": { "@type": "Organization", "name": "Example Workshop", "sameAs": "https://www.example.com/", "logo": "https://www.example.com/img/logo-512.png" },
  "jobLocation": {
    "@type": "Place",
    "address": { "@type": "PostalAddress", "streetAddress": "Musterstrasse 12", "postalCode": "10115", "addressLocality": "Berlin", "addressCountry": "DE" }
  },
  "baseSalary": {
    "@type": "MonetaryAmount",
    "currency": "EUR",
    "value": { "@type": "QuantitativeValue", "minValue": 2900, "maxValue": 3400, "unitText": "MONTH" }
  }
}
```

Fully remote, instead of `jobLocation`:

```json
{
  "jobLocationType": "TELECOMMUTE",
  "applicantLocationRequirements": { "@type": "Country", "name": "Germany" }
}
```

**Common errors.** Markup on the list of jobs instead of the single job. Only a teaser as `description`. `TELECOMMUTE` for hybrid work. A salary that the page does not show.

**Troubleshooting.** Filled positions still appear, which can lead to a manual action: answer 404 or 410, remove the markup, or set `validThrough` to the past, on the same day. `validate_structured_data.py` reports `schema_expired_job` for markup whose date has passed.

## Types without a display today

`FAQPage`, `HowTo`, `SpecialAnnouncement`, `ClaimReview`, `LearningResource` and the `SearchAction` of `WebSite` no longer lead to a display in Google Search. The issue code is `schema_retired_feature`. Existing markup does no harm. Do not sell it as an improvement, and do not spend a release on removing it. The full list with dates is in [sources.md](../sources.md).
