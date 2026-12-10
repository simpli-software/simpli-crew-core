# Contributing

Thanks for helping. Small, focused changes are easiest to review.

## Before you start

Open an issue for anything bigger than a typo or a small fix, so we can agree on it first.
Behaviour changes to the hooks (guard, scope guard) need an issue: they are the part that is
enforced, so they get the closest review.

## Make a change

1. Fork the repo and branch from `main`: `fix/<topic>`, `feat/<topic>` or `docs/<topic>`.
2. Keep the change to what the issue needs. No unrelated refactors or reformatting.
3. Every changed behaviour needs a test that fails without your change. Scripts and hooks use
   only the Python standard library; do not add dependencies.
4. Run the gate:

   ```
   python -m unittest discover -s tests -q
   python evals/run.py
   ```

   If you have the Claude CLI, also run `claude plugin validate .` and
   `claude plugin validate ./plugins/simpli-crew-core`.
5. Open a pull request as a draft, title `<area>: <what changes>`, with the results of step 4 in
   the description. Mark it ready when they pass.

## Rules

- No secrets, personal data, real customer names or real email addresses in code, tests,
  fixtures or evals. Use `example.com` style addresses.
- Do not run `evals/run.py --live` in CI; it uses real Claude usage.
- Pin any GitHub Action by full commit hash with a version comment.
- Be kind. Disagree about the work, not the person.

By contributing you agree your contribution is licensed under the MIT licence in this repo.
