"""Report available PyPI releases without installing or executing packages."""

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version


def fetch(name, timeout):
    request = Request(
        f"https://pypi.org/pypi/{name}/json",
        headers={"User-Agent": "local-requirements-report/1.0"},
    )
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)["releases"]


def candidates(releases, include_pre=False):
    versions = set()
    for raw, files in releases.items():
        if not any(not f.get("yanked", False) for f in files):
            continue
        try:
            version = Version(raw)
        except InvalidVersion:
            continue
        if include_pre or not version.is_prerelease:
            versions.add(version)
    if not versions:
        raise ValueError("no eligible releases")
    return sorted(versions, reverse=True)


def compare(req, versions):
    latest = versions[0]
    allowed = next(req.specifier.filter(versions, prereleases=True), None)
    status = "unconstrained"
    if req.specifier:
        if allowed is None:
            status = "no-match"
        elif latest == allowed:
            status = "allows-latest"
        else:
            status = "newer-outside-range"
    return {
        "latest": str(latest),
        "best_match": str(allowed) if allowed is not None else None,
        "status": status,
    }


def check(lines, *, include_pre=False, timeout=8, lookup=fetch):
    cache = {}
    for number, raw in enumerate(lines, 1):
        line = re.split(r"\s+#", raw, maxsplit=1)[0].strip()
        if not line or line.startswith("#"):
            continue
        row = {"line": number}
        try:
            req = Requirement(line)
            if req.url:
                raise ValueError("direct references are unsupported")
            name = canonicalize_name(req.name)
            row.update(name=name, constraint=str(req.specifier))
            if req.marker and not req.marker.evaluate():
                yield {**row, "status": "inactive"}
                continue
            if name not in cache:
                cache[name] = candidates(lookup(name, timeout), include_pre)
            yield {**row, **compare(req, cache[name])}
            continue
        except InvalidRequirement:
            error = "expected one named PEP 508 requirement"
        except HTTPError as exc:
            error = "not on PyPI" if exc.code == 404 else f"HTTP {exc.code}"
        except (OSError, EOFError):
            error = "network failure or timeout"
        except (KeyError, TypeError, AttributeError, json.JSONDecodeError):
            error = "unexpected registry response"
        except ValueError as exc:
            error = str(exc)
        yield {**row, "status": "error", "error": error}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path, default=Path("requirements.txt"))
    parser.add_argument("--json", dest="output", type=Path, help="write a new JSON file")
    parser.add_argument("--pre", action="store_true", help="include pre-releases")
    parser.add_argument("--timeout", type=int, default=8, help="seconds per request")
    parser.add_argument("--strict", action="store_true", help="exit 1 for excluded latest releases")
    args = parser.parse_args(argv)
    if args.timeout < 1:
        parser.error("timeout must be positive")
    try:
        lines = args.file.read_text(encoding="utf-8-sig").splitlines()
        rows = list(check(lines, timeout=args.timeout, include_pre=args.pre))
        if args.output:
            with args.output.open("x", encoding="utf-8") as out:
                json.dump(rows, out, indent=2)
                out.write("\n")
    except (OSError, UnicodeError) as exc:
        print(f"Cannot read input or create report: {exc}", file=sys.stderr)
        return 2

    for row in rows:
        label = row.get("name", "?") + row.get("constraint", "")
        detail = row.get("error", "")
        if "latest" in row:
            detail = f"latest {row['latest']} | match {row['best_match'] or '-'}"
        print(f"{row['line']:>3}  {label:<28} {row['status']:<19} {detail}".rstrip())
    states = {row["status"] for row in rows}
    if "error" in states:
        return 2
    return int(args.strict and bool(states & {"newer-outside-range", "no-match"}))


if __name__ == "__main__":
    sys.exit(main())
