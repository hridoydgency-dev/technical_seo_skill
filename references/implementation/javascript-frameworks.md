# Implementation: JavaScript frameworks

Read this to write a correction for React, Next.js, Vue, Nuxt, Angular or Gatsby. Background and diagnosis: [javascript-seo.md](../javascript-seo.md). The examples follow the documentation of Next.js 16, Nuxt 4, Angular 22 and React 19. Read `package.json` first and check the syntax for the version in use.

## Contents

- [Before any change](#before-any-change)
- [Recipe: choose the rendering mode per route](#recipe-choose-the-rendering-mode-per-route)
- [Recipe: title, canonical and hreflang in Next.js](#recipe-title-canonical-and-hreflang-in-nextjs)
- [Recipe: real 404 and redirects in Next.js](#recipe-real-404-and-redirects-in-nextjs)
- [Recipe: content and head of a React single-page app](#recipe-content-and-head-of-a-react-single-page-app)
- [Recipe: head data and status codes in Vue and Nuxt](#recipe-head-data-and-status-codes-in-vue-and-nuxt)
- [Recipe: head data and status codes in Angular](#recipe-head-data-and-status-codes-in-angular)
- [Recipe: links that crawlers can follow](#recipe-links-that-crawlers-can-follow)
- [Recipe: JSON-LD in the server response](#recipe-json-ld-in-the-server-response)
- [Recipe: main image without delay](#recipe-main-image-without-delay)

## Before any change

1. Save what the server sends and what the browser makes of it for one URL per template: `compare_rendered.py --url-file templates.txt --save-dom before`.
2. Find the place in the code that produces the element. In most projects one layout or one helper serves many routes.
3. Change one template, deploy to staging, compare, then the others.
4. Note the caches: build output, server cache, CDN. A correct code change can stay invisible for hours.

## Recipe: choose the rendering mode per route

**Problem.** The main content, links or head data appear only after scripts ran. Issue codes: `content_requires_js`, `render_content_dependent`, `render_metadata_changed`.

**Root cause.** All routes use the same mode, usually rendering in the browser, although only some need it.

**Affected URLs.** Templates whose raw HTML lacks the main content.

**Implementation.** Decide per route, not for the whole application:

| Route | Mode | Reason |
|---|---|---|
| Home, guides, landing pages | Prerendered at build time | Same for all visitors, changes rarely |
| Categories, products | Prerendered and renewed, or on the server with a cache | Many pages, prices and stock change |
| Internal search, filters | Server or browser, noindex | No search target |
| Cart, account, configurator | Browser | Personal, not indexed |

Next.js, renewed at most every ten minutes, in the page file:

```tsx
export const revalidate = 600

export async function generateStaticParams() {
  const products = await getBestsellers() // the others are rendered at the first request
  return products.map((product) => ({ slug: product.slug }))
}
```

Nuxt, `nuxt.config.ts`:

```ts
export default defineNuxtConfig({
  routeRules: {
    '/': { prerender: true },
    '/guides/**': { prerender: true },
    '/products/**': { swr: 600 },
    '/account/**': { ssr: false },
  },
})
```

Angular, `app.routes.server.ts`:

```ts
import { RenderMode, ServerRoute } from '@angular/ssr'

export const serverRoutes: ServerRoute[] = [
  { path: '', renderMode: RenderMode.Prerender },
  { path: 'products/:slug', renderMode: RenderMode.Server },
  { path: 'account/**', renderMode: RenderMode.Client },
  { path: '**', renderMode: RenderMode.Server },
]
```

**CMS notes.** Content from a headless CMS needs a signal to renew pages, for example a webhook that calls `revalidatePath`. Without it editors see old content until the time is over. A prerendering service for bots only is a stopgap: Google calls dynamic rendering a workaround, and two outputs drift apart.

**Expected result.** Main content, title, canonical and links are in the raw HTML of all search-relevant routes.

**Test.** `compare_rendered.py --url-file templates.txt --fail-on high`. Watch response time as well: `check_status.py --url-file templates.txt`.

**Rollback.** Previous release. Modes are set per route, so one route can go back alone.

## Recipe: title, canonical and hreflang in Next.js

**Problem.** All pages carry the canonical or title of the layout, or relative addresses point to a wrong host. Issue codes: `canonical_many_to_one`, `title_duplicate`, `hreflang_no_self`.

**Root cause.** `alternates` in the root layout is inherited by every page that sets none. Nested objects are replaced as a whole, not merged.

**Affected URLs.** All routes below that layout.

**Implementation.** In `app/layout.tsx` only what holds for all pages:

```tsx
import type { Metadata } from 'next'

export const metadata: Metadata = {
  metadataBase: new URL('https://www.example.com'),
  title: { template: '%s | Example', default: 'Example' },
  // no alternates here: every page would inherit them
}
```

In `app/[lang]/products/[slug]/page.tsx` the rest:

```tsx
import type { Metadata } from 'next'
import { notFound } from 'next/navigation'
import { getProduct } from '@/lib/products'

type Props = { params: Promise<{ lang: string; slug: string }> }

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { lang, slug } = await params
  const product = await getProduct(lang, slug)
  if (!product) notFound()
  return {
    title: product.name,
    description: product.summary,
    alternates: {
      canonical: product.path,       // stored path, never the requested address with its parameters
      languages: product.languages,  // for example { 'en-GB': '/uk/…', de: '/de/…', 'x-default': '/…' }
    },
    robots: product.visible ? undefined : { index: false, follow: true },
  }
}
```

**CMS notes.** Newer versions can send metadata late, at the end of the body, to browsers and to crawlers that run scripts, such as Googlebot. Crawlers that run no scripts get it in the head. The vendor considers this sufficient for most cases. If the rendered page has the canonical outside the head, set `htmlLimitedBots: /.*/` in `next.config.ts` and measure the response time again. Pages Router: `<Head>` from `next/head` with a `key` per tag.

**Expected result.** Each page names itself with an absolute address. Every language lists the complete set.

**Test.**

```
scripts/canonical/check_canonicals.py --url-file templates.txt --fetch-targets 20
scripts/hreflang/check_hreflang.py --url-file templates.txt --fetch-targets 20
```

**Rollback.** Previous release. Clear the page cache, because old pages stay stored.

## Recipe: real 404 and redirects in Next.js

**Problem.** Unknown products answer 200 with "Not found", or moved pages are redirected in the browser. Issue codes: `soft_404`, `missing_page_not_404`, `redirect_temporary`.

**Root cause.** The status is fixed as soon as the first part of the page is sent. A `loading.tsx` or a `<Suspense>` fallback above the check sends it too early. `router.push` changes the page only in the browser.

**Affected URLs.** Dynamic routes with a loading state.

**Implementation.** Check in `generateMetadata` or at the start of the page, before anything waits:

```tsx
import { notFound, permanentRedirect } from 'next/navigation'

export default async function ProductPage({ params }: Props) {
  const { lang, slug } = await params
  const product = await getProduct(lang, slug)
  if (!product) notFound()
  if (product.slug !== slug) permanentRedirect(product.path) // 308
  return <Product product={product} />
}
```

Known moves belong into `next.config.ts`, because they are answered before rendering:

```ts
import type { NextConfig } from 'next'

const config: NextConfig = {
  async redirects() {
    return [
      { source: '/shop/:slug', destination: '/products/:slug', permanent: true },
      { source: '/sale', destination: '/products', permanent: false },
    ]
  },
}

export default config
```

**CMS notes.** `permanent: true` sends 308 and `false` sends 307. Google treats 308 like 301. Hosts limit the number of rules. Put thousands of old addresses into the CDN or the web server.

**Expected result.** Unknown address 404, moved address one permanent redirect, both visible without JavaScript.

**Test.** `check_status.py --url https://www.example.com/products/no-such-product` and `trace_redirects.py --url https://www.example.com/shop/trail-boot`, against the production build. The development server behaves differently.

**Rollback.** Previous release. Browsers remember permanent redirects, so test with `permanent: false` on staging first.

## Recipe: content and head of a React single-page app

**Problem.** The server sends the same empty `index.html` for every address, also for unknown ones. Issue codes: `content_requires_js`, `title_duplicate`, `missing_page_not_404`.

**Root cause.** The build produces one file, and the host answers every path with it.

**Affected URLs.** The whole application.

**Implementation.** In this order:

1. **Prerender the known routes.** React Router in framework mode, `react-router.config.ts`:

```ts
import type { Config } from '@react-router/dev/config'

export default {
  ssr: false,
  async prerender() {
    return ['/', '/guides', ...(await listProductPaths())]
  },
} satisfies Config
```

2. **One title and canonical per route.** React 19 moves these tags into the head by itself. Remove the fixed ones from `index.html`, otherwise there are two:

```jsx
export function ProductPage({ product }) {
  return (
    <>
      <title>{`${product.name} | Example`}</title>
      <meta name="description" content={product.summary} />
      <link rel="canonical" href={`https://www.example.com${product.path}`} />
      <h1>{product.name}</h1>
    </>
  )
}
```

3. **Real 404 at the host.** Serve files that exist, the application only for its private area, and a 404 for the rest:

```nginx
location /account/ {
    try_files $uri /app.html;
}
location / {
    try_files $uri $uri/index.html =404;
}
error_page 404 /404.html;
```

**CMS notes.** Without prerendering a new product needs no build, with it every new product does. If content changes many times a day, choose server rendering instead. A smaller step for an old application: put marketing pages and products on a server-rendered system and keep the application under `/account/`.

**Expected result.** Raw HTML with content for all public routes, 404 for unknown addresses.

**Test.** `compare_rendered.py --url https://www.example.com/products/trail-boot` and `check_status.py --url https://www.example.com/no-such-page`

**Rollback.** Deploy the previous build and the previous host rules together. One without the other gives 404 for all routes.

## Recipe: head data and status codes in Vue and Nuxt

**Problem.** Titles change only after navigation in the browser, or missing products answer 200. Issue codes: `render_metadata_changed`, `soft_404`, `canonical_missing`.

**Root cause.** Head data is set in `onMounted`, which never runs on the server, or an error is shown as a component without a status.

**Affected URLs.** Pages with data from an interface.

**Implementation.** Nuxt, `app/pages/products/[slug].vue`:

```vue
<script setup lang="ts">
const route = useRoute()
const { data: product, error } = await useFetch(`/api/products/${route.params.slug}`)

if (error.value && (error.value.status ?? error.value.statusCode) !== 404) {
  throw createError({ status: 503, statusText: 'Service Unavailable', fatal: true })
}
if (!product.value) {
  throw createError({ status: 404, statusText: 'Page Not Found', fatal: true })
}

useSeoMeta({
  title: () => product.value.name,
  description: () => product.value.summary,
})
useHead({
  link: [{ rel: 'canonical', href: () => `https://www.example.com${product.value.path}` }],
})
</script>
```

**CMS notes.** Vue without Nuxt: `@unhead/vue` offers the same functions, but content and status still need server rendering or prerendering, as in the React recipe. The Nuxt modules for sitemap, robots and i18n are add-ons: check their output like any other.

**Expected result.** Title, description and canonical are in the raw HTML. Unknown product 404, failed interface 503.

**Test.** `compare_rendered.py --url https://www.example.com/products/trail-boot` and `check_status.py --url https://www.example.com/products/no-such-product`

**Rollback.** Previous release and cleared `routeRules` cache.

## Recipe: head data and status codes in Angular

**Problem.** Every route carries the title of `index.html`, no canonical, or 200 for unknown addresses. Issue codes: `title_duplicate`, `canonical_missing`, `missing_page_not_404`.

**Root cause.** Angular has services for title and meta tags, but none for the canonical. Without server routes every address answers 200.

**Affected URLs.** All routes, mostly those with data.

**Implementation.** One service that all pages use:

```ts
import { DOCUMENT, Injectable, inject } from '@angular/core'
import { Meta, Title } from '@angular/platform-browser'

@Injectable({ providedIn: 'root' })
export class HeadService {
  private readonly document = inject(DOCUMENT)
  private readonly title = inject(Title)
  private readonly meta = inject(Meta)

  set(page: { title: string; description: string; path: string }): void {
    this.title.setTitle(page.title)
    this.meta.updateTag({ name: 'description', content: page.description })
    let link = this.document.querySelector<HTMLLinkElement>('link[rel="canonical"]')
    if (!link) {
      link = this.document.createElement('link')
      link.setAttribute('rel', 'canonical')
      this.document.head.appendChild(link)
    }
    link.setAttribute('href', `https://www.example.com${page.path}`)
  }
}
```

Unknown routes, at the end of `app.routes.server.ts`:

```ts
{ path: '**', renderMode: RenderMode.Server, status: 404 }
```

Unknown data on a known route: set the status of the response during server rendering. The token is `null` in the browser and while prerendering:

```ts
import { RESPONSE_INIT, inject } from '@angular/core'

const response = inject(RESPONSE_INIT, { optional: true })
if (!product && response) {
  response.status = 404
}
```

**CMS notes.** `inject` works only while a component or service is created. Store the token in a field and use it when the data has arrived. Older versions import `DOCUMENT` from `@angular/common`. Redirects of the router are 301 or 302 with server rendering, but a meta refresh when prerendered: set permanent moves at the host.

**Expected result.** Each route has its own title and canonical in the raw HTML. Unknown addresses answer 404.

**Test.** `extract_metadata.py --url-file templates.txt` and `check_status.py --url https://www.example.com/no-such-page`

**Rollback.** Previous release.

## Recipe: links that crawlers can follow

**Problem.** Products or pages cannot be discovered, because elements react to clicks but are no links. Issue codes: `link_uncrawlable`, `orphan_candidate`, `deep_page`.

**Root cause.** `onClick` with `navigate()`, buttons used as links, lists that load more items only while scrolling.

**Affected URLs.** Navigation, cards, pagination, footers.

**Implementation.**

| Framework | Instead of | Use |
|---|---|---|
| React Router | `<div onClick={() => navigate('/a')}>` | `<Link to="/a">` |
| Next.js | `router.push('/a')` in a card | `<Link href="/a">` |
| Vue, Nuxt | `@click="router.push('/a')"` | `<RouterLink to="/a">`, `<NuxtLink to="/a">` |
| Angular | `(click)="open(a)"` | `<a [routerLink]="['/a']">` |
| Gatsby | `navigate('/a/')` | `<Link to="/a/">` |

"Load more" keeps its behaviour for visitors and becomes a link for everybody else:

```jsx
<a
  href={`/boots?page=${page + 1}`}
  onClick={(event) => {
    event.preventDefault()
    loadMore()
  }}
>
  More boots
</a>
```

The address `/boots?page=2` must answer with the items of page 2 from the server.

**CMS notes.** Addresses with `#/` are one single page for Google. Switch the router to history mode and redirect old addresses in the browser, because the server never sees the part after `#`.

**Expected result.** All products are reachable through `<a href>` in the raw HTML.

**Test.** `extract_links.py --url https://www.example.com/boots --uncrawlable`, then a new crawl and `find_orphans.py --crawl crawl-after --site https://www.example.com`

**Rollback.** Previous release.

## Recipe: JSON-LD in the server response

**Problem.** Structured data appears late, twice, or breaks the page. Issue codes: `schema_invalid_json`, `schema_conflict`, `render_metadata_changed`.

**Root cause.** A tag manager adds it, both layout and page add it, or text from users contains `</script>`.

**Affected URLs.** Templates with structured data.

**Implementation.** One function, used once per page, that replaces `<`:

```jsx
export function JsonLd({ data }) {
  const json = JSON.stringify(data).replace(/</g, '\\u003c')
  return <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: json }} />
}
```

Nuxt:

```ts
useHead({
  script: [{ type: 'application/ld+json', innerHTML: JSON.stringify(data).replace(/</g, '\\u003c') }],
})
```

Properties and complete examples per type: [structured-data-examples.md](structured-data-examples.md).

**CMS notes.** Fill it from the same object as the visible page. Google can read data that scripts add, but for prices and stock it recommends the first HTML.

**Expected result.** One block per fact, in the raw HTML, equal to the visible content.

**Test.** `validate_structured_data.py --url https://www.example.com/products/trail-boot` reads the raw HTML. If it finds nothing and the Rich Results Test does, the data still comes from a script.

**Rollback.** Previous release. If a tag manager supplied the data before, switch it off only after the new version is live, and in the same hour.

## Recipe: main image without delay

**Problem.** Slow Largest Contentful Paint, although the image itself is small. Issue codes: `cwv_poor`, `lab_performance`.

**Root cause.** The image component loads lazily by default, the image is a CSS background, or it appears after a request in the browser.

**Affected URLs.** Templates with a large image at the top.

**Implementation.** Next.js 16. One image per page gets this, all others stay lazy:

```tsx
import Image from 'next/image'

<Image src={product.image} alt={product.imageText} width={1200} height={800}
       sizes="(max-width: 768px) 100vw, 50vw" loading="eager" fetchPriority="high" />
```

Angular:

```html
<img ngSrc="/images/trail-boot.webp" alt="Brown leather trail boot" width="1200" height="800" priority>
```

Nuxt with its image module:

```html
<NuxtImg src="/images/trail-boot.webp" alt="Brown leather trail boot" width="1200" height="800" loading="eager" fetchpriority="high" />
```

**CMS notes.** Next.js up to version 15 uses `priority`. Version 16 marks it as outdated and offers `preload`. Sliders: only the first picture. Details for plain HTML are in [html-head.md](html-head.md).

**Expected result.** The browser requests the image right after the HTML. The field value moves only after weeks, because it covers 28 days.

**Test.** `psi_report.py --url https://www.example.com/products/trail-boot`, three times before and after, because laboratory values vary.

**Rollback.** Previous release.
