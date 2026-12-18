# Reusable image build (`_build-image.yml`)

Builds one container image and pushes it. The runner is chosen centrally: `ci-heavy` for trusted events. A fork pull request runs on
`ubuntu-24.04` and gets no registry secrets or login. No pull request ever pushes, and a newer push to the same pull request
cancels its running build of the same image (other events are never queued or cancelled). Callers have no runner input.

Not released yet: `@v2` does not contain this workflow until a release moves the tag.

```yaml
jobs:
  image:
    permissions:
      contents: read
      packages: write   # required for every caller, even one that pushes to another registry
    uses: firstsun-dev/.github/.github/workflows/_build-image.yml@v2
    with:
      image: ghcr.io/firstsun-dev/epub-converter
```

| Input | Default | Notes |
| --- | --- | --- |
| `image` | required | No tag or digest. A name without a registry host gets the `REGISTRY_URL` secret in front. |
| `platforms` | `linux/amd64` | Comma-separated. QEMU is set up only for non-amd64 platforms. |
| `context`, `file`, `build-args` | `.`, `<context>/Dockerfile`, none | `file` is relative to the repository root. `build-args` are recorded in the image: no secrets. |
| `tags` | `latest` (default branch only) and `sha-<short>` | One per line: a plain value or a `docker/metadata-action` rule. |
| `push` | `true` | Ignored for pull requests: they build and never push, so callers need no `github.event_name` expression. |

Secrets (all optional, passed explicitly): `REGISTRY_URL`, `REGISTRY_USERNAME`, `REGISTRY_PASSWORD`. An image on `ghcr.io` logs in with the
job token.

Without `REGISTRY_USERNAME`, a trusted build uses the self-hosted runner's own Docker auth (`$HOME/.docker/config.json`, today
`registry.firstsun.org` only), copied into the job's private Docker config. A fork pull request never gets it. An explicit login is written
into the copy.

Registry login and the manifest lookup after a push are tried 5 times (5 to 20 s apart) before the job fails. Wrong credentials are
retried too. The build and push step itself is not retried.

Setting `REGISTRY_URL` also mirrors `ghcr.io` base layers through `<REGISTRY_URL>/ghcr-cache` (a Harbor proxy project).

Output: `digest` (empty when nothing was pushed). After a push the workflow fails unless every requested platform is in the manifest.

## Behaviour to know about

- Cache is inline (`type=inline`, read from `<image>:latest`). It holds the final stage only, so multi-stage builds reuse little.
- No provenance or SBOM attestations, and no build-record artifact.
- One image per call. With `strategy.matrix`, only one matrix leg's `digest` output survives; use one job per image if you need each digest.
- Fork pull requests need GitHub-hosted runners to be available to the repository, and cannot use private base images.

## Replacing the existing builds

| Caller | Pass | Still needed in the caller |
| --- | --- | --- |
| `infra-config` Windmill worker | host-less `image`, all three secrets, `context`, `platforms: linux/amd64,linux/arm64`; `tags` if `latest` must also move from `feat/windmill` | The per-platform smoke test, as a follow-up job using `digest` |
| `infra-config` EPUB converter | `image: ghcr.io/...`, `context`, `push` as above, `tags: type=sha,format=long,prefix=sha-` plus the `latest` rule | The step that writes the digest to the job summary, as a follow-up job. Its `type=gha` cache is replaced by inline |
| `heaven-monorepo` NAS deploy | Two jobs: `image`, `file`, `build-args`, `platforms`, `tags` (`latest`, `${{ github.sha }}`), username and password only if the runner auth is not enough; add the `permissions` above | `deploy-to-nas` with `needs:`. `with:` cannot read `env`, so the build-arg URLs become literals or `vars` |

A follow-up job has its own `runs-on`, so it is not yet covered by central runner selection.
