# Contributing to Ergane

Thanks for looking. Ergane is in beta, and one maintainer decides what goes in.
Everyone taking part is expected to follow the [code of conduct](CODE_OF_CONDUCT.md).

## Before you write anything

- **Found a security problem?** Don't open an issue. Follow the
  [security policy](SECURITY.md).
- **Found a bug?** Open an issue with the version, what you ran, what happened and
  what you expected.
- **Want a new feature or a change in behavior?** Open an issue first. Features
  here start as a specification under [`specs/`](specs/), and a large pull request
  that nobody discussed is unlikely to be merged.

## Send a change

Only collaborators can push branches to this repository. Everyone else works from
a fork:

1. Fork the repository and make a branch from `ergane-buildout`. That is the
   default branch, and pull requests go to it, not to `main`.
2. Make one change per pull request, with a test that fails without it.
3. Run the tests for what you touched. You need
   [uv](https://docs.astral.sh/uv/), and some tests need Linux with `bwrap`:

   ```bash
   uv sync
   uv run pytest tests/test_the_file_you_touched.py
   ```

   The whole suite takes over 20 minutes, so you can leave it to GitHub.
4. Open the pull request. Let its title say in plain words what changes, and its
   description say why and what you ran.

## What happens next

- **A maintainer has to approve the checks before they run** on a pull request
  from someone outside the project. Until then they show as waiting.
- **The `test` check has to pass.** It runs again in the merge queue, on your
  change combined with whatever is landing beside it, and only then does it merge.
- **A maintainer reviews it.** A good change can still be turned down if it doesn't
  fit where the project is going.

## What is likely to be accepted

- A bug fix with a test that shows the bug.
- A correction to the documentation.
- A small change that was agreed in an issue.

Less likely: a new dependency (each one needs approval first), a broad refactor or
reformatting, and an edit to a past entry in the
[decision log](docs/decisions.md), which is never rewritten.

The rules that code here follows are in the
[constitution](.specify/memory/constitution.md), and the
[architecture guide](docs/architecture.md) explains how the parts fit together.

## License

Ergane is under the [Apache License 2.0](LICENSE). Unless you say otherwise, what
you contribute is under the same license, as its section 5 describes. If you copy
in someone else's work, say so in the pull request and add it to
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
