# Working on glance

`docs/vision.md` says what we're building and why. Read it before starting a feature.

## Before you say you're done

Run `just check` and `just test`; both must pass. Run `just health` and read it: it never fails, and
its numbers point at code worth a second look, not scores to lower. Say in your report what stood
out and what you did about it.

| Command       | What it does                                                   |
| ------------- | -------------------------------------------------------------- |
| `just check`  | ruff format check and lint, pyright strict, the layout rules   |
| `just health` | Advisory: file length, complexity, cohesion, fan-out, comments |
| `just test`   | pytest                                                         |
| `just fix`    | Format and auto-fix lint issues                                |

Never loosen a check or suppress one with a comment.

## Code style

Follow the `python-style` skill for the line-level style and the `functional-core` skill for where
code goes. What is particular to glance:

- **Where new code goes.** A rule or a decision goes in `app/core`. The overlay's `step` (what an
  input does) and `show` (what the window draws) are in `app/core/session.py`; `show` builds each
  card's view from `cards.py`, `timeline.py` (Today), `inbox.py` and `prompt.py` (also the typing
  preview's own view). The HUD refreshes on its own, so it has its own view and function in
  `app/core/hud.py`, with its step. `app/controller.py` (`Controller` for the overlay,
  `HudController` for the HUD) only performs: it reads facts, calls `core`, carries out the commands
  that come back and holds no rule. `app/ui` draws the views and reads nothing else from the
  controller. `app/store.py`, `app/herdr.py`, `app/providers` and `app/win32` talk to the outside
  and decide nothing.
- **Pure by default.** Every file under `app/` is checked as pure (no I/O, environment, clock,
  randomness, `Any` or untyped dicts) unless `[tool.layout]` in `pyproject.toml` lists it as impure.
  `app/core` is all pure; `app/ui`, `app/providers` and `app/win32` are impure, as are the top-level
  files that read files or run processes. Pure text parsing, such as turning `tasks.md` into lists,
  belongs in core. Never add an impure pattern to pass the check.
- **Check at the edges.** Anything from outside glance (data files, config, provider output, Windows
  calls, what the user types, agent suggestions) is checked once, where it comes in, and turned into
  frozen types. Untyped data (TOML, JSON) becomes our types with one `msgspec.convert` or
  `msgspec.json.decode` call, not a chain of hand-written checks.
- **A typed line that doesn't fit is a value, not an error.** Rejecting what the user typed is the
  normal outcome of typing, so commands return `Rejected` and callers `match` on it. Real failures
  (a file that can't be read, a provider that fails) are raised.
- **Errors.** `glance.py`, `glance_cli.py` and `update_status.py` are entry points: the only place
  for a broad `except` or `print`. In the app, an uncaught error goes to the one error hook
  (`sys.excepthook`) installed at start-up: during start-up it shows the error and exits, after that
  it logs, shows the error and keeps running.
- **Typed input is a small, strict grammar.** What a typed line means is a table of word patterns
  (`blocks.SHAPES`) and lookups (`NAMED_TIMES`), not branches. A line that doesn't fit exactly is a
  task; the input colours the words it picked up, so nothing else is needed to show it. Add a
  pattern or a word only when the owner asks for it. Don't add a rule, message or regex for an input
  nobody would type (a fuzzer's `-1.5h`): only fix what breaks a saved file, crashes, freezes or
  quietly changes data.
- **Tests.** Pass the clock in; never sleep or read the real time in tests.
