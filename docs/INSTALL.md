# Installation and first steps

## Contents

- [Requirements](#requirements)
- [Install for all projects](#install-for-all-projects)
- [Install without Git](#install-without-git)
- [Install for one project](#install-for-one-project)
- [Check the installation](#check-the-installation)
- [First use](#first-use)
- [Optional: API keys and browser](#optional-api-keys-and-browser)
- [Update and remove](#update-and-remove)
- [If something does not work](#if-something-does-not-work)

## Requirements

| Needed | For |
|---|---|
| Claude Code in the terminal, the desktop app or an editor | Everything |
| Python 3.9 or newer | The scripts. No packages |
| Chrome, Edge or Chromium | Optional: comparing raw and rendered HTML |
| Free API keys from Google | Optional: PageSpeed Insights, Chrome UX Report |
| Access to a Search Console property | Optional: index status and search performance |

## Install for all projects

Skills in the personal folder work in every project on this computer. macOS and Linux:

```bash
git clone https://github.com/hridoydgency-dev/technical_seo_skill.git ~/.claude/skills/technical-seo-architect
```

Windows, in PowerShell:

```powershell
git clone https://github.com/hridoydgency-dev/technical_seo_skill.git "$HOME\.claude\skills\technical-seo-architect"
```

If the repository is private, sign in to GitHub first, for example with `gh auth login`.

## Install without Git

1. On the GitHub page choose "Code", then "Download ZIP".
2. Unpack the file. GitHub names the folder `technical_seo_skill-main`.
3. Rename it to `technical-seo-architect` and move it to the folder `.claude/skills` in the home directory. Create that folder if it does not exist.

The result must be `.claude/skills/technical-seo-architect/SKILL.md`. One folder too many in between is the most common mistake.

## Install for one project

Copy the folder to `.claude/skills/technical-seo-architect` inside the project. Everybody who works in that repository then has the skill. This is also the way for cloud sessions, because they do not read the personal folder.

If the same skill exists in both places, Claude Code uses the personal one.

## Check the installation

1. Type `/technical-seo-architect` in Claude Code. The skill appears in the list. If not, run `/reload-skills`.
2. Check Python, here for the personal folder:

   ```bash
   python3 ~/.claude/skills/technical-seo-architect/scripts/run_audit.py --version
   ```

   On Windows:

   ```powershell
   python "$HOME\.claude\skills\technical-seo-architect\scripts\run_audit.py" --version
   ```

3. Optional: run the tests. They need about a minute and no internet access: `python tests/run_tests.py` in the folder of the skill.

## First use

Describe the task, or call the skill by name:

```
/technical-seo-architect Perform a comprehensive technical SEO audit of https://example.com.
```

More requests, guidelines and commands are in the [usage guide](USAGE.md).

Claude Code asks before it runs a script. The scripts send requests to the website you name and write files to the folder you name. They change nothing on websites.

These details make the first answer better:

- The goal and the ten to twenty most important pages.
- What changed recently: release, theme, migration, new filters.
- Exports from Search Console: Pages report, and "Page indexing" with one file per reason.
- Access logs of at least two weeks, for questions about Googlebot.

If another SEO skill is installed, calling this one by name avoids confusion.

## Optional: API keys and browser

Keys are read from environment variables. Never write them into files of a project.

| Variable | Used by | Where it comes from |
|---|---|---|
| `PSI_API_KEY` | `performance/psi_report.py` | Google Cloud console, API "PageSpeed Insights API" |
| `CRUX_API_KEY` | `performance/crux_report.py` | Google Cloud console, API "Chrome UX Report API" |
| `GSC_ACCESS_TOKEN` | `gsc/inspect_urls.py`, `gsc/fetch_search_analytics.py` | Short-lived token with the scope `webmasters.readonly`, see [google-search-console.md](../tools/google-search-console.md) |
| `TSEO_BROWSER` | `rendering/compare_rendered.py` | Path of the browser, only if it is not found by itself |

PageSpeed Insights also answers without a key, but all such requests share one quota that is often used up.

## Update and remove

```bash
git -C ~/.claude/skills/technical-seo-architect pull
```

Read [CHANGELOG.md](../CHANGELOG.md) before comparing new audits with old ones, because a new check can find more without the site having changed. To remove the skill, delete its folder.

## If something does not work

| Observation | Cause and solution |
|---|---|
| The skill is not listed | Folder one level too deep, or a session that was already open. Check the path, then `/reload-skills` |
| `python` is not found | Use `python3`, or `py` on Windows |
| `tls_unverified` for every site | Python does not find the root certificates of the system. `pip install certifi`, or set `SSL_CERT_FILE`. On macOS, run "Install Certificates" from the Python folder |
| `blocked_address` for a local or staging site | Private addresses are refused by default. Use `--allow-private` |
| 429 or 403 after a few pages | The site limits requests. Use a larger `--delay`, or ask its operator to allow the crawl |
| "No browser found" | Install a Chromium-based browser, set `TSEO_BROWSER`, or save the rendered DOM and pass it with `--rendered-file` |
