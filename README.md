# Dependency Checker

See which Python requirements allow the latest release on PyPI and which hold a project back. Each row shows the newest eligible release and the best match inside your declared range.

## Install

Use Python 3.12 or newer. From a downloaded copy of this repository, create an isolated environment.

```sh
python -m venv .venv
# macOS or Linux
source .venv/bin/activate
# Windows PowerShell users can activate with .\.venv\Scripts\Activate.ps1 instead
python -m pip install -r requirements.txt
```

The only runtime dependency is [packaging](https://packaging.pypa.io/). The checker leaves the project's requirements and installed packages untouched.

## Check a file

```sh
python check_deps.py example.txt --json report.json
python check_deps.py ../my-project/requirements.txt --strict --timeout 12
```

The default input is `requirements.txt` in your working directory. The report path must be new to protect earlier results. This excerpt comes from a run of the included example. PyPI releases change over time.

```json
[
  {
    "line": 2,
    "name": "packaging",
    "constraint": "==24.2",
    "latest": "26.4",
    "best_match": "24.2",
    "status": "newer-outside-range"
  }
]
```

Here the pin still matches a published release. Review the intervening changes and run your project's tests before updating it.

| Status | Meaning |
| --- | --- |
| `allows-latest` | The range accepts the newest eligible version. |
| `newer-outside-range` | A matching release exists below the newest one. |
| `no-match` | No eligible release meets the constraint. |
| `unconstrained` | The requirement has no version constraint. |
| `inactive` | The environment marker is false on this machine. |
| `error` | Input, registry or connection problem. Other lines are still checked. |

## Scope

- Supply one named PEP 508 requirement per line. Blank lines and comments are fine. Direct URLs, pip options, nested files and multiline requirements are unsupported.
- Comparisons follow PEP 440. Releases with no usable files are excluded. Add `--pre` to include prereleases. The default request timeout is 8 seconds.
- Each active package name is sent to public PyPI. Use a file containing only public packages. Repeated successful lookups are cached within a run.
- Each declaration is evaluated independently. The report does not resolve transitive dependencies, check platform wheels or Python compatibility, or detect vulnerabilities.

## Automation

A completed check exits with `0`. Add `--strict` for exit code `1` on an excluded latest version or no match. Errors take precedence and return `2`.

```sh
python -m unittest -v
```

Tests use local release fixtures and mocked requests so that new PyPI releases cannot change the expected results.
