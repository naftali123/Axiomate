# Axiomate – instructions for AI sessions

## Governing documents

- Read `.specify/memory/constitution.md` before making changes. Every spec, plan,
  task and code change must comply with it.
- Read `specs/verification.md` before specifying or building a pipeline stage.
  No stage is built until its verification method, data source and threshold
  are written down.
- This project follows Spec-Driven Development: write code only against an
  approved `spec.md`, `plan.md` and `tasks.md` under `specs/NNN-feature-name/`.

## Design stance

- The project is still being planned. No stored data needs to be kept, and the
  existing code and documents carry no weight of their own. Choose what is most
  correct and efficient; redesign rather than add compatibility layers,
  migrations or parallel structures.

## Task delegation

- In `tasks.md`, mark a task `[delegate: sonnet]` or `[delegate: haiku]` only
  when a sub-agent on that model can do it without loss: the task line, the
  plan decisions it cites and the files it names are all it needs; its result
  is checked mechanically by existing tests or a command; a mistake would show;
  and the work outweighs the sub-agent's start-up reading. Leave everything
  else unmarked. Efficiency never at the cost of reliability.
- When executing, hand a marked task to a sub-agent on the named model, and
  review its result before ticking the task. Do unmarked tasks yourself.

## Status page (blocking rule, constitution principle IX)

`status.html` at the repository root is the single Hebrew status page. Keeping it
up to date is mandatory.

- Update `status.html` in the same change whenever the project's state,
  architecture, plans, open issues, specs, evaluation numbers, key decisions or
  risks change.
- Always update the "עודכן לאחרונה" date when you edit it.
- Keep it in Hebrew, right-to-left, short, and self-contained (no external assets).
- Never add a second HTML status file.
- The page describes the product only. Do not list project tooling on it, such
  as GitHub Pages, branch protection, CI checks or the status page itself.
- The page follows `specs/status-page.md`. When the design or implementation of
  a pipeline component changes, update that component's detail panel too.
- Before finishing any task, check whether the page is still accurate and say so
  in your final message.
