# Security policy

## Report a problem privately

Use [GitHub's private report form](https://github.com/bryantharpeorg/ergane/security/advisories/new).
Only you and the maintainers can see the report. Please don't open a public issue
or pull request for a security problem.

Say what you found, the version or commit you used, and the steps that show it.
Leave out real keys and tokens. Ergane is a small beta project, so there is no
promised response time.

## Which versions get fixes

| Version | Security fixes |
| --- | --- |
| The `ergane-buildout` branch | Yes. Fixes land here first. |
| The newest [release](https://github.com/bryantharpeorg/ergane/releases) | In the next release. It can be behind the branch. |
| Older releases, including older ones on PyPI | No |

A fix is not copied back to a release that is already out. PyPI can be behind the
releases on GitHub, so check which version you installed with `ergane --version`.

## What the sandbox does and doesn't do

Ergane runs coding agents and a repository's own commands on your machine. It
puts them in a sandbox and in separate git worktrees. That limits mistakes and
makes damage less likely. **It is not a hard security boundary.** Don't rely on it
to hold a hostile agent, a hostile repository or a hostile specification.

- Use Ergane only on repositories, specifications and dependencies you trust.
- Run it on a machine, or at least an account, that holds nothing you can't
  afford to lose or leak.
- Give it credentials that reach only what it needs.

Some weaknesses are known, still open and written down in this repository, such as
[decision D-140](docs/decisions.md). A report about one of them is still welcome if
it shows a worse result than the one described.
