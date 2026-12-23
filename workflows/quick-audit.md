# Workflow: quick technical audit

Read this when the user wants a fast check, a first impression, or a review before a meeting. Goal: find everything that could block a site, in a few minutes, and say clearly what was not checked.

## Checklist

```
- [ ] 1 Host variants, robots.txt and sitemap
- [ ] 2 Small crawl of 50 pages
- [ ] 3 One URL per template: raw against rendered
- [ ] 4 Field data of the origin
- [ ] 5 Three to five findings, each with evidence
- [ ] 6 List of what was not checked
```

## Steps

1. Run the audit with a small limit. This covers steps 1 and 2.

   ```
   scripts/run_audit.py --url https://example.com --out-dir quick --max-pages 50 --audit-type quick
   ```

2. Check rendering for the home page and one page of the most important template.

   ```
   scripts/rendering/compare_rendered.py --url https://example.com/ --url https://example.com/products/trail-boot-x2
   ```

3. Look at real user data for the origin. The history shows whether something got worse.

   ```
   scripts/performance/crux_report.py --origin https://example.com --history
   ```

   No key: open pagespeed.web.dev, or name it as not checked.

4. Decide in this order. Stop at the first point that is broken, because everything below depends on it:

| Question | Where to look |
|---|---|
| Does the site answer reliably at one address? | `tables/host_checks.csv`, errors in the report |
| May Google crawl and index the key pages? | `robots_blocks_site`, `noindex_present`, states in the report |
| Do key pages have links, content and a self-referencing canonical? | `inventory.csv` |
| Is content in the raw HTML? | `compare_rendered.py` |
| Do many URLs carry the same content? | `content_duplicate`, parameter findings |
| Is the experience good enough? | Field data |

5. Answer in the chat. Pattern:

   > **Result:** one sentence. Is anything blocking the site?
   >
   > **Found** (3 to 5): what, where (number of checked URLs), evidence, first step.
   >
   > **Not checked:** crawl limited to 50 pages, no Search Console, no logs.
   >
   > **Next:** the one step that brings the most information.

## Limits

- 50 pages show template faults, not single faults. Never extrapolate numbers to the whole site.
- Orphan pages, index bloat and crawl budget cannot be judged this way.
- Priorities rest on assumed importance unless `--important` is supplied.

If the check finds something serious, continue with the matching playbook. If the user needs a complete picture: [full-audit.md](full-audit.md).
