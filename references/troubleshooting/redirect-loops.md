# Redirect loops

Issue codes: `redirect_loop`, `redirect_bad_location`, `redirect_https_to_http`. Background: [http-status-redirects.md](../http-status-redirects.md).

## Contents

[Definition](#definition) · [Common symptoms](#common-symptoms) · [Potential root causes](#potential-root-causes) · [Data required](#data-required) · [Diagnostic steps](#diagnostic-steps) · [Tools](#tools) · [Evidence to collect](#evidence-to-collect) · [Confirming the root cause](#confirming-the-root-cause) · [Recommended solution](#recommended-solution) · [Developer implementation](#developer-implementation) · [Validation procedure](#validation-procedure) · [Potential risks](#potential-risks) · [Rollback procedure](#rollback-procedure) · [Prevention strategy](#prevention-strategy)

## Definition

A URL redirects to itself directly or through others, so that nobody reaches a page. Browsers show "too many redirects", Google reports a redirect error and drops the URL.

## Common symptoms

- "Redirect error" in the page indexing report.
- The page fails only for new visitors, only when logged out, only on http, or only through the CDN.
- The problem starts after activating HTTPS, a CDN, a language plugin or a slash rule.

## Potential root causes

| Hypothesis | Typical evidence | Test that decides |
|---|---|---|
| CDN speaks http to the server, server forces https | Endless hop to the same https URL | Ask the origin directly, CDN encryption mode |
| Application does not know the original protocol | `Location` with `http://` | Header `X-Forwarded-Proto` |
| Two layers with opposite slash or www rules | A → A/ → A | Trace, name the layer per hop |
| Site address in the CMS contradicts the server | CMS address without www, server adds it | CMS setting |
| Language or country rule | Loop only from some countries or without cookies | Request without cookies |
| Cookie is set and checked | Works after a reload | Cookie in the response |
| Redirect map contains both directions | A → B and B → A | `validate_redirect_map.py --offline` |
| Cached redirect | Only in one browser or at the CDN | Private window, cache purge |

## Data required

An affected URL with all details: protocol, host, slash, with or without cookies. Read access to the server, CDN and CMS configuration.

## Diagnostic steps

1. Trace each variant.
   ```
   scripts/redirects/trace_redirects.py --url http://example.com/page --url https://www.example.com/page
   scripts/redirects/check_host_variants.py --site https://example.com
   ```
2. Find out which layer answers each hop, by its headers. Ask the origin directly:
   ```
   curl -sI --resolve example.com:443:203.0.113.10 https://example.com/page
   ```
3. Repeat with and without cookies, and with another user agent.
4. Collect all rules in the order in which they act: CDN, load balancer, web server, `.htaccess`, application, plugin.
5. Mark the two rules that contradict each other.

## Tools

`trace_redirects.py`, `check_host_variants.py`, `validate_redirect_map.py`, `curl`, DevTools with "Preserve log".

## Evidence to collect

Complete list of hops with status, `Location` and answering layer. The two rules in their wording. Time of the last change.

## Confirming the root cause

On staging or at the origin without the suspected layer, the loop disappears. The rule is named with file and line or menu item.

## Recommended solution

| Cause | Solution |
|---|---|
| CDN and server disagree | Encrypt CDN to origin ("Full (strict)" at Cloudflare). Never switch off HTTPS |
| Protocol unknown | Pass `X-Forwarded-Proto`, configure the application to trust the proxy |
| Slash or host rules | Keep one rule in one layer |
| Language rule | Remove the automatic redirect, or exclude URLs that already have a language |
| Map | Delete the wrong direction, shorten chains |

## Developer implementation

Nginx behind a proxy that ends TLS: redirect only when the visitor really used http.

```nginx
if ($http_x_forwarded_proto = "http") {
    return 301 https://$host$request_uri;
}
```

Apache, WordPress and application settings: [server-config.md](../implementation/server-config.md), [php-wordpress.md](../implementation/php-wordpress.md).

## Validation procedure

1. All host variants reach a 200 page in at most one hop.
2. One inner page per template, with and without slash, works.
3. Login, checkout and administration still work.
4. "Redirect error" in Search Console: start validation.

## Potential risks

Wrong protocol settings can open http again or lock out the administration. Broad rules hit API and payment callbacks. Test with 302 first, because browsers store 301 for a long time.

## Rollback procedure

Restore the previous configuration, reload the server, purge the CDN. If the administration is locked, set the address in the configuration file instead of the interface.

## Prevention strategy

Redirects for host, protocol and slash in exactly one layer. Automatic check of the four host variants after each change of server, CDN or certificate.
