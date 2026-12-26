# Maintenance

Read this to keep facts current, to add a check or to publish a version.

## Contents

- [Routine](#routine)
- [Where knowledge lives](#where-knowledge-lives)
- [Update a fact](#update-a-fact)
- [Change or add a check](#change-or-add-a-check)
- [Add a script](#add-a-script)
- [Add a playbook, a recipe or a tool](#add-a-playbook-a-recipe-or-a-tool)
- [Tests](#tests)
- [Publish a version](#publish-a-version)

## Routine

| When | What |
|---|---|
| Monthly | Read Google's list of documentation changes: https://developers.google.com/search/updates |
| Every six months | Check the rows in [sources.md](../references/sources.md) that hold numbers, limits, prices or names of features |
| After a release of Schema.org, several times a year | `python tests/make_vocabulary.py`, look at the difference, run the tests |
| After a new major version of a CMS or framework | Check [php-wordpress.md](../references/implementation/php-wordpress.md) or [javascript-frameworks.md](../references/implementation/javascript-frameworks.md) |
| After every audit that surprised somebody | Was a cause missing in the playbook? Was a warning useless? Change it |

## Where knowledge lives

| Data | File |
|---|---|
| Facts with source, date and limits | `references/sources.md` |
| Text, impact, effort, risk, causes and repair of every issue code | `scripts/lib/tseo/data/issue_catalog.json` |
| Required and recommended properties per schema type, retired features | `scripts/lib/tseo/data/schema_rules.json` |
| Types, properties and values of Schema.org | `scripts/lib/tseo/data/schema_vocabulary.json`, written by `tests/make_vocabulary.py`. Never edit it by hand |
| Fact sheets, short names and hints of the markup generator | `SHEETS`, `SHORT` and `HINTS` in `scripts/lib/tseo/schema_builder.py` |
| Crawlers with vendor and purpose | `DOCUMENTED_CRAWLERS` in `scripts/lib/tseo/robots.py`, names in logs and IP ranges in `scripts/lib/tseo/logs.py` |
| Core Web Vitals and Lighthouse thresholds | `scripts/lib/tseo/performance.py` |
| Weights and limits of the score | `scripts/lib/tseo/issues.py`, explained in `references/evidence-and-prioritization.md` |
| Version | `scripts/lib/tseo/__init__.py`, `SKILL.md`, `CHANGELOG.md`. A test compares them |

## Update a fact

1. Read the primary source again. Vendor documentation comes before blogs.
2. Change the row in `sources.md`: finding, link, limits. Add the date if it differs from the date at the top of the file.
3. Search for the old statement in all Markdown files and in the two JSON files.
4. If the fact is part of a check, change the check and its test.
5. Move outdated advice to the section "Retired features and outdated advice", because users will still ask about it.

In `schema_rules.json`, `a.b` checks property `b` on every value of `a`, and `a|b` needs at least one of both. A new requirement of Google also changes what the generator demands: the tests report a fact sheet that no longer covers all required properties.

## Change or add a check

A check reports an issue code. An entry in `issue_catalog.json`:

| Key | Meaning |
|---|---|
| `title` | One sentence that states the fault |
| `category` | Group in the reports |
| `impact` | Three numbers from 1 to 5: search visibility, crawling and indexing, severity |
| `effort`, `risk` | `low`, `medium` or `high`, for the repair |
| `evidence_class` | Strongest class the script alone can prove |
| `max_priority` | Optional upper limit, for faults that are often reported too loudly |
| `why`, `causes`, `fix`, `validate` | Texts for reports and tickets. `causes` are hypotheses |
| `reference`, `playbook` | Files that explain the code. At least one must contain it in backticks |

Be careful with `verified_issue`: use it only for what the script has observed itself. Write a test with a page that has the fault and one that must not be reported.

## Add a script

1. Put logic into `scripts/lib/tseo/` and keep the script thin. `make_parser` provides the common options, `Report` and `emit` the output, `run` the exit codes.
2. Use `add_source_args`, `add_http_args` and `add_priority_args` instead of own options with the same meaning.
3. Never skip a failure silently: `report.add_error(...)`. Say in `limitations` what the result does not cover.
4. Write `EXAMPLES`. The tests run each line.
5. Name the script in the table of `SKILL.md`, then rebuild the reference: `python tests/make_docs.py`.

## Add a playbook, a recipe or a tool

Copy an existing file of the same kind. The tests require the same sections or labels, a table of contents above 100 lines, and a link from `SKILL.md`. Commands in the text must be real, because the tests run them.

## Tests

```bash
python tests/run_tests.py                  # everything, about one minute
python tests/run_tests.py robots sitemap   # modules whose name contains a word
python tests/run_tests.py live --live      # with public websites
```

After an intended change of the output, rebuild the example and look at the difference before you keep it:

```bash
python tests/make_samples.py
python tests/make_docs.py
```

Claude Code can check the format of the skill. Give it the folder that contains the installed skill:

```bash
claude plugin validate --strict ~/.claude/skills
```

The behaviour of Claude with this skill is described in [evals/evals.json](../evals/evals.json): requests, files that should be opened, and expectations for the answer. Repeat these after changes to `SKILL.md`, each in a new session.

## Publish a version

1. All tests pass, including `--live`.
2. Raise the version in the three places. Patch for corrections, minor for new checks, major for changed formats or options.
3. Write into `CHANGELOG.md` what changes in results, not only in code. A new check raises the number of issues without any change on the site.
4. Commit, tag `v1.2.3`, push.
