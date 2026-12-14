# Docker deployment

This directory contains a complete Docker setup for WireCloud:

- `Dockerfile`: multi-stage image build (frontend assets + python wheel)
- `settings.py`: environment-driven runtime settings
- `entrypoint.sh`: initializes writable directories and starts the app
- `docker-compose.yml`: Wirecloud + MongoDB + Elasticsearch stack
- `.env.example`: environment variable template

## Quick start

1. Create the environment file:

```bash
cp docker/.env.example docker/.env
```

2. Replace `WIRECLOUD_JWT_KEY` and `WIRECLOUD_SECRET_KEY` in `docker/.env`
   with different random values.

3. Start the stack from the repository root:

```bash
docker compose -f docker/docker-compose.yml up -d --build
```

4. Install the bundled resources and create an administrator:

```bash
docker compose -f docker/docker-compose.yml exec wirecloud python -m manage populate
docker compose -f docker/docker-compose.yml exec wirecloud python -m manage createsuperuser
```

5. Open <http://localhost:8000/>.

## Published images

CI publishes one image for `linux/amd64` and `linux/arm64` to
`registry.ficodes.com/wirecloud/wirecloud`:

- every push to `main` updates `main` and adds `sha-<commit>` (for example,
  `sha-dc9a028`);
- every published release adds its version (`2.1.0`) and, unless it is a
  prerelease, the `2.1`, `2` and `latest` aliases.

```bash
docker pull registry.ficodes.com/wirecloud/wirecloud:2.1.0
```

The image includes the optional MCP dependencies, but the MCP plugin stays
disabled until `wirecloud.oauth2provider` and `wirecloud.mcp` are added to
`WIRECLOUD_INSTALLED_APPS`; see the [MCP guide](../docs/mcp.md#docker). To build an
image without them, pass `--build-arg WIRECLOUD_INSTALL_MCP=false`.

For a deployment based on a published image, remove the `build` block from the
`wirecloud` service in `docker-compose.yml` and replace its image with a pinned
release or commit, for example
`image: registry.ficodes.com/wirecloud/wirecloud:2.1.0`. Keep the supplied
environment, ports, dependencies, and volumes.

### Publishing configuration

The `Publish Docker image` job of `.github/workflows/package.yml` reads:

| Name | Kind | Purpose |
| --- | --- | --- |
| `DOCKER_REGISTRY`, `DOCKER_IMAGE` | variables | Primary registry and image. Default: `registry.ficodes.com` and `registry.ficodes.com/wirecloud/wirecloud`. |
| `DOCKER_USERNAME`, `DOCKER_TOKEN` | secrets | Credentials for the primary registry. Without them, pushes to `main` publish nothing (with a warning) and releases fail. |
| `PUBLISH_GHCR` | variable | `true` also publishes `ghcr.io/<owner>/wirecloud`, using the workflow token. |
| `DOCKERHUB_IMAGE` | variable | Also publishes to Docker Hub under this name (for example, `ficodes/wirecloud`). |
| `DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN` | secrets | Docker Hub credentials, required when `DOCKERHUB_IMAGE` is set. |

Every configured registry receives the same build with the same tags.

## Notes

- `settings.py` is loaded through `PYTHONPATH=/app/docker` in the image.
- Persistent application, MongoDB, and Elasticsearch data are stored in named
  volumes. Do not run `docker compose down --volumes` unless you intend to
  delete them.
- The complete procedure, configuration reference, backup notes, and production
  checklist are in the [installation documentation](../docs/installation.md).
