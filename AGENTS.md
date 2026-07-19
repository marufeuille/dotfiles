# AGENTS.md

## Cursor Cloud specific instructions

This repository is a **dotfiles** repo (macOS zsh/nvim/git/tooling config), normally deployed via a
bare git repo checked out into `$HOME` (see `README.md`). In the Cloud VM it is a plain worktree at
`/workspace`; do NOT run the `dotfiles checkout` flow here.

### The only runnable / testable "application"

`/.claude/statusline.py` — a Claude Code statusline script. It reads a JSON payload on **stdin** and
prints a single status line. Everything else in the repo is static config.

- Runtime: system `python3` (3.12). The script and its tests use **only the standard library**, so
  there is nothing to `pip install`.
- Run it: `echo '<json>' | ./.claude/statusline.py` (or `python3 .claude/statusline.py`). Example
  payload keys: `model.display_name`, `cwd`, `workspace.current_dir`, `cost.*`, `rate_limits.*`.
- Test: `cd .claude && python3 -m unittest test_statusline -v` (9 tests).
- Lint / syntax: `python3 -m py_compile .claude/statusline.py .claude/test_statusline.py`.

### Non-obvious behavior

- The calendar segment (`📅 …`) shells out to the `gws` CLI, which is **not installed** in the Cloud
  VM. This is handled gracefully: `fetch_next_event` failures are swallowed and the segment is simply
  omitted, so the statusline still exits 0. Do not treat a missing calendar segment as a failure.
- `get_git_branch` runs `git branch --show-current` in the payload's `cwd`/`workspace.current_dir`; a
  missing/invalid repo just yields an empty branch (no error).
- There is no build step and no package manager. `README.md` documents the real macOS deploy flow
  (SOPS/KMS secrets, Claude Code Router, etc.), none of which is needed to run or test `statusline.py`.
