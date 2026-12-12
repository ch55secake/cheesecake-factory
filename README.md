# cheesecake-factory

Reusable GitHub workflows for my repositories.

## Go Build and Test

Call the workflow from a normal `pull_request` or `push` workflow:

```yaml
jobs:
  go-build:
    uses: ch55secake/cheesecake-factory/.github/workflows/go-build.yml@main
    with:
      build-command: make compile
      test-command: make test
  go-lint:
    uses: ch55secake/cheesecake-factory/.github/workflows/go-lint.yml@main
```

The build, test, and lint jobs run independently. Each Go job caches modules and build
artifacts. The default commands are `go build ./...` and `go test ./...`; the test job
also runs `go test -cover ./...`.

## Go Lint

The workflow reads the consuming repository's `go.mod` and golangci-lint configuration.
The linter version and arguments can be overridden with `golangci-lint-version` and
`args`.

## UV Build and Test

```yaml
jobs:
  python-ci:
    uses: ch55secake/cheesecake-factory/.github/workflows/uv-build.yml@main
    with:
      python-version: '3.12'
      smoke-command: uv run hypertension --help
```

The workflow runs independent format, lint, build, and test jobs. Each job performs a
frozen UV install with dependency caching. The test job runs pytest and the optional
smoke command.

## Go Vulnerability Check

The reusable workflow runs Go's official `govulncheck` tool against the consuming
repository. It uses the Go version from `go.mod` and enables dependency and build
caching by default.

```yaml
jobs:
  go-vuln:
    uses: ch55secake/cheesecake-factory/.github/workflows/go-vuln.yml@main
    with:
      go-package: ./...
```

Use `go-version-input` or `go-version-file` to select the Go version, and use
`work-dir` and `cache-dependency-path` for Go modules outside the repository root. The
default text output fails the job when a vulnerability is found.

## Izanami

Run [Izanami](https://github.com/ch55secake/izanami) against the calling
repository's committed files and Git history. No Rust toolchain, secrets or
project build are needed.

```yaml
name: Maintenance

on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

jobs:
  izanami:
    uses: ch55secake/cheesecake-factory/.github/workflows/izanami.yml@main
```

The default `findings` report highlights frequently edited, complex Rust and
Go functions. The Actions summary links to the scanned revision and full
report. It previews up to ten results with source links, evidence and
suggested fixes where available. Subsequent jobs can use
`needs.izanami.outputs.report-url` to link to the artifact.

On `pull_request`, Izanami prioritises reviews that overlap the diff and
adds up to ten inline annotations per report in **Files changed**. A
function review points at the first changed line in its range; a boundary
violation points at a changed import in the chain. A marked line is a place
to review, not proof the PR introduced the problem.

Findings, documentation issues, architecture violations and duplicate groups
with repeated joint edits produce warnings. Raw complexity, file activity
and other duplicate matches stay in the summary. Pushes never annotate.
Set `annotate: false` to disable annotations without changing the report or
the check result. No PR write permission is needed.

Use `report` to select a different analysis. For example, to enforce
[architecture rules](https://github.com/ch55secake/izanami/blob/main/docs/architecture.md)
committed at `.izanami/architecture.json`:

```yaml
jobs:
  boundaries:
    uses: ch55secake/cheesecake-factory/.github/workflows/izanami.yml@main
    with:
      report: architecture
      check: true
```

- `izanami-version` selects a release tag (default `v0.9.0`). The workflow
  verifies the Linux binary against the release's `SHA256SUMS`.
- `report` accepts `findings`, `complexity`, `duplicates`, `hotspots`,
  `architecture` or `docs`. Choose a release that supports the report;
  `docs` requires `v0.9.0` or later. Each call uploads
  `izanami-<report>` as JSON, except `hotspots` which produces text.
- `check: true` passes `--check` to `architecture` or `docs` and marks their
  annotations as errors. Violations or incomplete analysis anywhere in the
  scan fail the job. The summary and artifact remain available.

## SonarQube

The reusable workflow supports both SonarQube Cloud and SonarQube Server. The
consuming repository must contain a `sonar-project.properties` file and configure a
`SONAR_TOKEN` secret.

```yaml
jobs:
  sonarqube:
    uses: ch55secake/cheesecake-factory/.github/workflows/sonarqube.yml@main
    with:
      sonar-host-url: ${{ vars.SONAR_HOST_URL }}
    secrets:
      SONAR_TOKEN: ${{ secrets.SONAR_TOKEN }}
      SONAR_ROOT_CERT: ${{ secrets.SONAR_ROOT_CERT }}
```

`sonar-host-url` is only needed for SonarQube Server. `project-base-dir` and scanner
`args` can be supplied for projects that do not use the repository root defaults.

## Pull Request Labeler

The labeler is reusable, but the consuming repository owns its label rules. Call it
from `pull_request_target` so it can write labels on pull requests from forks:

```yaml
name: Pull Request Labeler

on:
  pull_request_target:
    types: [opened, reopened, synchronize]

permissions:
  contents: read
  pull-requests: write

jobs:
  label:
    uses: ch55secake/cheesecake-factory/.github/workflows/labeler.yml@main
    with:
      configuration-path: .github/labeler.yml
```

Keep the referenced configuration in the consuming repository at
`.github/labeler.yml`, or pass a different `configuration-path`.

## Release

The reusable release workflow uses GoReleaser to cross-compile a Go executable, package
the binaries into archives, create checksums, generate release notes, and publish a
GitHub release. The consuming workflow owns the release trigger and must grant
`contents: write` permission:

```yaml
name: Release

on:
  push:
    branches: [main]

permissions:
  contents: write

jobs:
  release:
    uses: ch55secake/cheesecake-factory/.github/workflows/release.yml@main
    with:
      binary-name: convoy
      build-package: ./cmd/convoy
      ldflags: "-s -w"
```

The default targets are Linux and macOS on amd64. Pass `targets` as a JSON array to
change them, for example `[{"goos":"linux","goarch":"arm64"}]`. The first release
is tagged `v1.0.0`, and each later release increments the patch version from the highest
published semantic release. Set the optional `version` input to a higher
`major.minor.patch` value for a deliberate major or minor version bump, such as `2.0.0`.
Use `ldflags` to pass linker flags to each build, such as `-s -w` or
`-X main.version=1.0.0`. `cgo-enabled` controls `CGO_ENABLED`, and
Set `prepare-target` to a Make target such as `workers` to generate embedded
assets before GoReleaser builds the binaries. Leave it unset to skip preparation.

`goreleaser-version` selects the GoReleaser version. `generate-notes` controls whether
GoReleaser generates the release changelog.
Use `cgo-enabled: '0'` for portable binaries that do not require cgo, especially when
cross-compiling to multiple operating systems and architectures. It defaults to `'1'` for
backwards compatibility.

For reproducible CI, replace `@main` with a release tag or commit SHA when consuming
these workflows.
