# Contributing

Thanks for your interest in improving ApplyLog. This project is a local-first, single-user job application tracker. Contributions should preserve its privacy expectations and keep changes focused.

## Before opening a change

1. Create a branch for your change.
2. Install the project and run the tests using the instructions in [Development](docs/development.md).
3. Keep changes scoped to the issue being addressed.
4. Add or update tests when behavior changes.
5. Run `python -m unittest discover -s tests -v` and `git diff --check`.
6. Review the final diff to ensure it contains no local databases, resumes, backups, logs, credentials, or personal records.

## Pull request notes

Describe the user-visible change, implementation approach, and tests performed. For UI changes, include a screenshot only if it contains synthetic data and no personal information.

## Security reports

Do not include real resume files, application records, or credentials in an issue. Until a private reporting channel is configured, avoid publishing details of a suspected vulnerability in a public issue; contact the repository owner privately.
