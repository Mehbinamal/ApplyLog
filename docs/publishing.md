# Publishing checklist

Use this checklist before making the repository public or creating a release.

## Required decisions and review

- [ ] Choose a license and add its complete text as `LICENSE`. Do not assume that a public repository grants permission to reuse its code.
- [ ] Review the entire Git history, not only the current working tree, for databases, resumes, backups, logs, credentials, personal application records, and other private data.
- [ ] Confirm the target repository URL, owner, and visibility before pushing.
- [ ] Review `README.md`, `docs/architecture.md`, `docs/development.md`, and `CONTRIBUTING.md` for accuracy after material changes.
- [ ] Run the test suite from a clean environment: `python -m unittest discover -s tests -v`.
- [ ] Confirm generated local data remains ignored and inspect both staged and unstaged changes with `git status --short`.
- [ ] Add screenshots only with synthetic data.
- [ ] Decide where users should report security issues privately and update `CONTRIBUTING.md` with that channel.

## Git history note

`.gitignore` prevents future untracked runtime files from being added, but it does not remove files already committed in earlier revisions. In this checkout, generated reminder runtime files were tracked; they have been removed from the current Git index while their local copies were preserved. Review historical revisions before the first public push. If private data exists in history, stop and decide whether to rewrite repository history; coordinate with collaborators first because rewriting history changes commit identities.

## Release scope

ApplyLog is currently a Windows-first local application. The supported launcher uses a Windows single-instance mutex, and reminder notifications use Windows toast notifications. The app has no user authentication and is not designed for network exposure. Keep those constraints clear in release notes unless the application is deliberately changed and reviewed.

Do not describe a release as universally portable or production-hosted without adding and testing the required platform support, authentication, and deployment safeguards.
