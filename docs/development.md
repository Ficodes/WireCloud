# Contributing

WireCloud contains a Python/FastAPI backend and a TypeScript/JavaScript/Sass frontend bundled with Webpack.

## Development environment

Requirements:

- Python 3.11 or newer;
- Node.js and npm;
- MongoDB; and
- Elasticsearch.

Set up the repository:

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -c requirements.txt -e '.[test,mcp,migration]'
npm ci
npm run build
```

The default source settings live in `src/settings.py`. For a custom local environment, put another `settings.py` earlier on `PYTHONPATH` rather than committing credentials to the repository.

Initialize the development data and start the service:

```bash
PYTHONPATH=src python -m manage populate
PYTHONPATH=src python -m manage createsuperuser
PYTHONPATH=src python -m manage runserver --reload
```

## Frontend commands

The commands in `package.json` are:

| Command | Purpose |
| --- | --- |
| `npm run build` | Generate settings and build all frontend assets. |
| `npm run build:js` | Generate settings and build JavaScript assets. |
| `npm run build:css` | Generate settings and build Sass/CSS assets. |
| `npm run test:js` | Run JavaScript tests. |
| `npm run test:js:cov` | Run JavaScript tests with coverage. |

The prebuild step chooses Python from `PYTHON`, `./venv/bin/python`, the Windows virtual environment path, or a system Python, in that order. Set `PYTHON` explicitly if the selected interpreter does not have access to the intended settings.

## Python tests

Run the full Python suite:

```bash
pytest
```

Generate terminal and HTML coverage reports when needed:

```bash
pytest --cov
pytest --cov --cov-report=html
```

### OAuth and MCP integration

CI runs the full backend suite on Python 3.11 and 3.13 with the locked
dependencies, MCP included, alongside the core Python 3.11 and JavaScript jobs.
To reproduce the CI environment in a Python 3.11+ virtual environment:

```bash
python -m pip install -r requirements.txt
python -m pytest tests
```

The PR coverage comparison uses Python 3.11 with these same dependencies for
both base and head, so the report includes the optional plugin's tests. A separate
Python 3.11 job checks core compatibility without installing MCP.
SDK-dependent tests check for `mcp.server` before collection and skip when the
optional SDK is unavailable; SDK-independent layout tests still run. Async
fixtures explicitly use function-scoped event loops.

The `oauth-mcp-python-*` CI artifacts contain JUnit results and branch coverage
for OAuth, MCP, and the authentication module. Both matrix jobs require 100% line
and branch coverage for these modules. To run the same coverage gate locally:

```bash
python -m pytest tests \
  --cov=wirecloud.oauth2provider --cov=wirecloud.mcp \
  --cov=wirecloud.commons.auth \
  --cov-branch --cov-fail-under=100 --cov-report=term-missing
```

The integration tests exercise all
33 tools through the official SDK and run discovery, consent, token exchange,
an authenticated SDK call, and revocation over real HTTP sockets with a deployment
URL prefix. MongoDB and search remain mocked; these tests do not contact a live
identity provider. MCP tests also cover package validation, upload ownership,
scope enforcement, concurrent edits, redaction, workspace ownership, live
permission changes, and strict tool argument validation. See
[OAuth verification](oauth2.md#verification) for shared authorization coverage and
[the MCP guide](mcp.md) for server setup and usage.

## Documentation

Install the pinned documentation tool and build in strict mode:

```bash
python -m pip install -r docs/requirements.txt
mkdocs build --strict
```

Preview changes locally:

```bash
mkdocs serve
```

The navigation is declared in `mkdocs.yml`. Add each new page there; strict builds reject broken internal links and configuration warnings. Read the Docs uses `.readthedocs.yaml` and installs only `docs/requirements.txt`, so documentation builds remain independent of the application and its external services.

## Python dependencies

Dependencies are declared in two places with different purposes:

- `pyproject.toml` lists the direct dependencies with version ranges. These are
  the requirements of the published wheel, so they stay as open as possible;
  raise a lower bound when an older version is no longer acceptable (for
  example, because of a security advisory).
- `requirements.txt` is a lock file generated with
  [uv](https://docs.astral.sh/uv/) from `pyproject.toml`. It pins every
  dependency, direct and indirect, including the `mcp` and `test` extras, and
  works on every supported Python version and platform. CI, the Docker image and
  development environments install from it, so the same commit always gets the
  same dependencies. GitHub reads it to report vulnerable dependencies and
  Dependabot updates it.

Never edit `requirements.txt` by hand. After changing the dependencies in
`pyproject.toml`, regenerate it with the command recorded in its header:

```bash
uv pip compile pyproject.toml --extra mcp --extra test --universal --python-version 3.11 -o requirements.txt
```

To update every dependency to its latest allowed version, add `--upgrade`; to
update a single one, add `--upgrade-package <name>`.

## Release wheel

The package workflow builds a single wheel with the compiled frontend and
translation catalogs:

```bash
python -m pip install build
python -m build --wheel
```

CI installs it in separate environments with and without the `mcp` extra,
using `requirements.txt` as constraints, before storing it in the
`wirecloud-wheels` artifact and attaching it to published releases.

## Translations

Extract messages for all configured languages or one language:

```bash
PYTHONPATH=src python -m manage gentranslations
PYTHONPATH=src python -m manage gentranslations --language es
```

Compile translations before testing them:

```bash
PYTHONPATH=src python -m manage compiletranslations
PYTHONPATH=src python -m manage compiletranslations --language es --verbose
```

Review generated catalogue changes carefully. Do not overwrite translators' work when updating source locations.
