"""Command-line plumbing shared by every script: errors, logging, input files and output.

Exit codes used across the toolkit:

    0  the run completed (issues may have been found; read the output)
    1  the run completed and a --fail-on threshold was reached
    2  invalid input or usage
    3  the run could not be completed (network, permission or internal error)
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import logging
import os
import re
import sys
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence

from . import __version__

EXIT_OK = 0
EXIT_THRESHOLD = 1
EXIT_INPUT = 2
EXIT_RUNTIME = 3

# Highest first. issues.py adds "needs_data" for findings that cannot be ranked yet.
PRIORITY_ORDER = ("critical", "high", "medium", "low")

# Text output is read by a person or a language model. Fifty rows is enough to
# see a pattern; complete data belongs in a file written with --out.
DEFAULT_TEXT_ROWS = 50
# Examples printed under each issue in text output, and stored per issue in JSON.
EVIDENCE_LINES = 2
MAX_EVIDENCE = 25

log = logging.getLogger("tseo")


class ToolError(Exception):
    """A problem the user can act on. The message is printed without a traceback."""

    exit_code = EXIT_RUNTIME


class InputError(ToolError):
    """Bad arguments, unreadable files or malformed input data."""

    exit_code = EXIT_INPUT


def utc_now() -> str:
    """Return the current UTC time as an ISO 8601 string without microseconds."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


# --------------------------------------------------------------------------- output

_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
_PLAIN_NUMBER = re.compile(r"^[+-]?\d+(\.\d+)?%?$")


def csv_safe(value: Any) -> Any:
    """Neutralise spreadsheet formulas in text taken from crawled pages.

    A page title such as ``=HYPERLINK(...)`` would execute when the CSV is opened
    in a spreadsheet, so text starting with a formula character gets a leading
    apostrophe. Numbers are left alone.
    """
    if isinstance(value, (list, tuple, set)):
        value = " | ".join(str(item) for item in value)
    elif isinstance(value, dict):
        value = json.dumps(value, ensure_ascii=False, sort_keys=True)
    if isinstance(value, str) and value.startswith(_FORMULA_START) and not _PLAIN_NUMBER.match(value):
        return "'" + value
    return "" if value is None else value


def write_csv(rows: Sequence[Dict[str, Any]], handle: Any, columns: Optional[Sequence[str]] = None) -> None:
    """Write dictionaries as CSV. Column order follows ``columns`` or first appearance."""
    if columns is None:
        seen: Dict[str, None] = {}
        for row in rows:
            for key in row:
                seen.setdefault(key, None)
        columns = list(seen)
    writer = csv.DictWriter(handle, fieldnames=list(columns), extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: csv_safe(row.get(key)) for key in columns})


def _cell(value: Any, width: int) -> str:
    if value is None:
        text = "-"
    elif isinstance(value, bool):
        text = "yes" if value else "no"
    elif isinstance(value, (list, tuple)):
        text = " | ".join(str(item) for item in value) or "-"
    else:
        text = str(value)
    text = re.sub(r"\s+", " ", text)
    return text if len(text) <= width else text[: width - 3] + "..."


def text_table(rows: Sequence[Dict[str, Any]], columns: Sequence[str], max_width: int = 70) -> str:
    """Format rows as a fixed-width table."""
    if not rows:
        return "(no rows)"
    cells = [[_cell(row.get(column), max_width) for column in columns] for row in rows]
    widths = [max(len(column), *(len(line[i]) for line in cells)) for i, column in enumerate(columns)]
    lines = ["  ".join(column.ljust(widths[i]) for i, column in enumerate(columns)).rstrip()]
    lines.append("  ".join("-" * width for width in widths))
    lines.extend("  ".join(value.ljust(widths[i]) for i, value in enumerate(line)).rstrip() for line in cells)
    return "\n".join(lines)


def md_escape(value: Any, width: int = 200) -> str:
    """Escape a value for use inside a Markdown table cell."""
    text = _cell(value, width)
    return text.replace("\\", "\\\\").replace("|", "\\|").replace("<", "&lt;").replace(">", "&gt;")


def md_table(rows: Sequence[Dict[str, Any]], columns: Sequence[str]) -> str:
    """Format rows as a Markdown table."""
    if not rows:
        return "_No rows._"
    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    lines.extend("| " + " | ".join(md_escape(row.get(column)) for column in columns) + " |" for row in rows)
    return "\n".join(lines)


def trim_evidence(issues: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Keep the first examples per issue. affected_urls and the rows hold the complete lists."""
    return [{**issue, "evidence": (issue.get("evidence") or [])[:MAX_EVIDENCE]} for issue in issues]


@dataclass
class Report:
    """The result of one script run, renderable as text, JSON, CSV or Markdown."""

    tool: str
    inputs: Dict[str, Any] = field(default_factory=dict)
    summary: Dict[str, Any] = field(default_factory=dict)
    rows: List[Dict[str, Any]] = field(default_factory=list)
    columns: Optional[List[str]] = None
    issues: List[Dict[str, Any]] = field(default_factory=list)
    errors: List[Dict[str, Any]] = field(default_factory=list)
    limitations: List[str] = field(default_factory=list)

    def add_error(self, subject: str, message: str) -> None:
        """Record a failure so it appears in the output instead of being swallowed."""
        log.warning("%s: %s", subject, message)
        self.errors.append({"subject": subject, "message": message})

    def as_dict(self) -> Dict[str, Any]:
        return {
            "tool": self.tool,
            "version": __version__,
            "generated_at": utc_now(),
            "inputs": self.inputs,
            "summary": self.summary,
            "issues": trim_evidence(self.issues),
            "rows": self.rows,
            "errors": self.errors,
            "limitations": self.limitations,
        }

    def visible_columns(self) -> List[str]:
        if self.columns:
            return list(self.columns)
        seen: Dict[str, None] = {}
        for row in self.rows:
            for key in row:
                seen.setdefault(key, None)
        return list(seen)

    def render(self, fmt: str, limit: int = DEFAULT_TEXT_ROWS) -> str:
        if fmt == "json":
            return json.dumps(self.as_dict(), ensure_ascii=False, indent=2, default=str) + "\n"
        if fmt == "csv":
            buffer = io.StringIO()
            write_csv(self.rows, buffer, self.visible_columns())
            return buffer.getvalue()
        shown = self.rows if limit <= 0 else self.rows[:limit]
        hidden = len(self.rows) - len(shown)
        return self._render_md(shown, hidden) if fmt == "md" else self._render_text(shown, hidden)

    def _render_text(self, shown: Sequence[Dict[str, Any]], hidden: int) -> str:
        out = [f"== {self.tool} =="]
        for key, value in self.summary.items():
            out.append(f"{key.replace('_', ' ')}: {_cell(value, 400)}")
        if self.issues:
            out.append("\nIssues:")
            for issue in self.issues:
                out.append(
                    f"  [{str(issue.get('priority', '?')).upper()}] {issue.get('title', issue.get('code'))}"
                    f" - {'whole site' if (issue.get('scope') or {}).get('kind') == 'site' else str(issue.get('affected_count', 0)) + ' URL(s)'}, "
                    f"{str(issue.get('evidence_class', 'unclassified')).replace('_', ' ')}"
                )
                for item in (issue.get("evidence") or [])[:EVIDENCE_LINES]:
                    out.append(f"      {_cell(item.get('url'), 100)}: {_cell(item.get('observed'), 160)}")
                guide = issue.get("playbook") or issue.get("reference")
                if guide:
                    out.append(f"      guide: {guide}")
        if self.rows:
            out.append("\n" + text_table(shown, self.visible_columns()))
        if hidden > 0:
            out.append(f"... {hidden} more row(s). Use --limit 0, or --out FILE for everything.")
        if self.errors:
            out.append(f"\nErrors ({len(self.errors)}):")
            out.extend(f"  {_cell(e['subject'], 90)}: {e['message']}" for e in self.errors[:20])
            if len(self.errors) > 20:
                out.append(f"  ... {len(self.errors) - 20} more")
        if self.limitations:
            out.append("\nLimitations:")
            out.extend(f"  - {item}" for item in self.limitations)
        return "\n".join(out) + "\n"

    def _render_md(self, shown: Sequence[Dict[str, Any]], hidden: int) -> str:
        out = [f"## {self.tool}", ""]
        out.extend(f"- **{key.replace('_', ' ')}:** {md_escape(value, 400)}" for key, value in self.summary.items())
        if self.issues:
            out.extend(["", "### Issues", ""])
            out.append(md_table(self.issues, ["priority", "title", "affected_count", "evidence_class"]))
        if self.rows:
            out.extend(["", "### Rows", "", md_table(shown, self.visible_columns())])
        if hidden > 0:
            out.append(f"\n_{hidden} more row(s) not shown._")
        if self.errors:
            out.extend(["", "### Errors", ""])
            out.extend(f"- `{md_escape(e['subject'], 90)}`: {md_escape(e['message'])}" for e in self.errors)
        if self.limitations:
            out.extend(["", "### Limitations", ""])
            out.extend(f"- {item}" for item in self.limitations)
        return "\n".join(out) + "\n"


# --------------------------------------------------------------------------- CLI

def make_parser(prog: str, description: str, examples: str = "") -> argparse.ArgumentParser:
    """Create a parser with the output options every script shares."""
    parser = argparse.ArgumentParser(
        prog=prog,
        description=description,
        epilog=("examples:\n" + examples) if examples else None,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    group = parser.add_argument_group("output")
    group.add_argument("--format", choices=("text", "json", "csv", "md"), default=None,
                       help="output format (default: text, or inferred from the --out extension)")
    group.add_argument("--out", metavar="FILE", help="write the complete result to FILE instead of standard output")
    group.add_argument("--limit", type=int, default=DEFAULT_TEXT_ROWS, metavar="N",
                       help=f"rows shown in text and md output, 0 for all (default: {DEFAULT_TEXT_ROWS})")
    group.add_argument("--verbose", action="store_true", help="log progress and print tracebacks")
    group.add_argument("--log-file", metavar="FILE", help="also write the log to FILE")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def setup_logging(args: argparse.Namespace) -> None:
    """Log to standard error, and to a file when --log-file is given."""
    log.handlers.clear()
    log.propagate = False
    log.setLevel(logging.DEBUG)
    console = logging.StreamHandler(sys.stderr)
    console.setLevel(logging.DEBUG if getattr(args, "verbose", False) else logging.WARNING)
    console.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    log.addHandler(console)
    log_file = getattr(args, "log_file", None)
    if log_file:
        try:
            Path(log_file).parent.mkdir(parents=True, exist_ok=True)
            handler = logging.FileHandler(log_file, encoding="utf-8")
        except OSError as exc:
            raise InputError(f"cannot open log file {log_file}: {exc}") from exc
        handler.setLevel(logging.DEBUG)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(handler)


_EXTENSION_FORMATS = {".json": "json", ".csv": "csv", ".md": "md", ".txt": "text"}


def threshold_reached(issues: Iterable[Dict[str, Any]], threshold: Optional[str]) -> bool:
    """True when an open issue has the --fail-on priority or a higher one."""
    if not threshold:
        return False
    counted = PRIORITY_ORDER[:PRIORITY_ORDER.index(threshold) + 1]
    return any(issue.get("priority") in counted and issue.get("status") not in ("resolved", "accepted") for issue in issues)


def emit(report: Report, args: argparse.Namespace) -> int:
    """Print or write the report and return the exit code (1 when --fail-on is reached)."""
    out = getattr(args, "out", None)
    fmt = args.format or (_EXTENSION_FORMATS.get(Path(out).suffix.lower(), "text") if out else "text")
    if out:
        write_text(Path(out), report.render(fmt, limit=0))
        brief = Report(tool=report.tool, summary=report.summary, issues=report.issues,
                       errors=report.errors, limitations=report.limitations)
        sys.stdout.write(brief.render("text"))
        sys.stdout.write(f"\nWrote {len(report.rows)} row(s) to {out}\n")
    else:
        sys.stdout.write(report.render(fmt, limit=args.limit))
    return EXIT_THRESHOLD if threshold_reached(report.issues, getattr(args, "fail_on", None)) else EXIT_OK


def write_text(path: Path, content: str) -> None:
    """Write UTF-8 text, creating parent folders. Raises InputError when the path is unusable."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # newline="" keeps CSV line endings exactly as generated on every platform.
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
    except OSError as exc:
        raise InputError(f"cannot write {path}: {exc}") from exc


def write_table(path: Path, rows: Sequence[Dict[str, Any]], columns: Optional[Sequence[str]] = None) -> None:
    """Write rows to a CSV file."""
    buffer = io.StringIO()
    write_csv(rows, buffer, columns)
    write_text(path, buffer.getvalue())


def write_json(path: Path, data: Any) -> None:
    write_text(path, json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n")


def configure_stdio() -> None:
    """Use UTF-8 on the console. Windows defaults to a legacy code page that breaks on many titles."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(encoding="utf-8", errors="replace")


def run(main: Callable[[Optional[Sequence[str]]], int]) -> None:
    """Run a script's main() with uniform error reporting and exit codes."""
    configure_stdio()
    verbose = "--verbose" in sys.argv
    try:
        code = main(None)
    except ToolError as exc:
        if verbose:
            traceback.print_exc()
        print(f"error: {exc}", file=sys.stderr)
        code = exc.exit_code
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        code = EXIT_RUNTIME
    except BrokenPipeError:
        # The reader (for example `head`) closed the pipe. Point stdout at the null
        # device so the interpreter does not print a second error at shutdown.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        code = EXIT_OK
    except Exception as exc:  # noqa: BLE001 - last resort, reported and never hidden
        traceback.print_exc()
        print(f"internal error: {type(exc).__name__}: {exc}", file=sys.stderr)
        code = EXIT_RUNTIME
    sys.exit(code)


# --------------------------------------------------------------------------- input files

def read_text_file(path: str) -> str:
    """Read a text file, accepting UTF-8 with or without BOM, UTF-16 and Windows-1252."""
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        log.warning("%s is not valid UTF-8; reading it as Windows-1252", path)
        return data.decode("cp1252", errors="replace")


def read_csv_rows(path: str) -> List[Dict[str, str]]:
    """Read a delimited file with a header row. Comma, semicolon and tab are detected."""
    text = read_text_file(path)
    if not text.strip():
        raise InputError(f"{path} is empty")
    first_line = text.lstrip().splitlines()[0]
    delimiter = max((",", ";", "\t"), key=first_line.count)
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    if not reader.fieldnames:
        raise InputError(f"{path} has no header row")
    rows = []
    for row in reader:
        rows.append({(key or "").strip(): (value or "").strip() if isinstance(value, str) else ""
                     for key, value in row.items() if key is not None})
    return rows


URL_COLUMNS = ("url", "address", "page", "pages", "top pages", "loc", "landing page", "page url", "inspected url",
               "link", "uri", "full url")


def find_column(fieldnames: Iterable[str], candidates: Sequence[str]) -> Optional[str]:
    """Return the first field whose lower-cased name is one of ``candidates``, in candidate order."""
    lowered = {name.strip().lower(): name for name in fieldnames}
    for candidate in candidates:
        if candidate in lowered:
            return lowered[candidate]
    return None


def read_url_list(path: str) -> List[str]:
    """Read URLs from a text file (one per line, # for comments) or a CSV with a URL column."""
    text = read_text_file(path)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        raise InputError(f"{path} contains no URLs")
    looks_like_csv = not re.match(r"^(https?://|#)", lines[0], re.I)
    if looks_like_csv:
        rows = read_csv_rows(path)
        column = find_column(rows[0].keys(), URL_COLUMNS) if rows else None
        if column is None:
            raise InputError(f"{path}: no URL column found. Expected one of: {', '.join(URL_COLUMNS)}")
        urls = [row[column] for row in rows if row.get(column)]
    else:
        # Commas are legal in URLs, so only whitespace separates a URL from a trailing note.
        urls = [line.split()[0] for line in lines if not line.startswith("#")]
    if not urls:
        raise InputError(f"{path} contains no URLs")
    return urls


def positive_int(text: str) -> int:
    """argparse type for integers of at least 1."""
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a whole number") from None
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def non_negative_float(text: str) -> float:
    """argparse type for numbers of at least 0."""
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number") from None
    if value < 0:
        raise argparse.ArgumentTypeError("must be 0 or more")
    return value
