# Contributing to `glintair/3d-model-skills`

Thank you for helping make AI-assisted 3D asset engineering more accurate, measurable, and reproducible!

## What Makes a Great Contribution

1. **Empirical, Not Anecdotal:** Every rule, threshold, or recipe in a `SKILL.md` should be backed by reproducible math, render measurements, or concrete failure modes you observed in practice.
2. **Engine- and Repo-Agnostic:** Keep all skills under `skills/` and scripts under `templates/` free of proprietary file paths, internal app names, local machine paths, API tokens, or engine lock-in. Prefer standard Khronos glTF 2.0 concepts and clean CLI flags.
3. **Concise `SKILL.md`, Deep `REFERENCE.md`:** Agents load `SKILL.md` into active context on every activation. Keep `SKILL.md` crisp and actionable (core rules, gates, workflow); move long derivations, schemas, and lookup tables into a sibling `REFERENCE.md`.
4. **Runnable, Self-Testing Templates:** Any script added to `templates/` must:
   - Have minimal dependencies (standard library + `Pillow` for Python, or zero-dependency ESM for Node.js).
   - Include `--help` CLI documentation and a verifiable self-test or smoke-test command.
   - Pass `python3 -m py_compile` (for Python) with zero hardcoded user paths.
5. **Respect Third-Party IP:** Never commit copyrighted reference photographs, proprietary `.glb`/`.blend` binaries, or trademarked brand vector artwork into this repository.

## Pull Request Checklist

- [ ] Valid YAML frontmatter (`name`, `description`) in every modified or added `SKILL.md`.
- [ ] All template scripts syntax-checked and smoke-tested locally.
- [ ] Privacy & cleanliness check: zero local home paths, zero secrets, zero binary model dumps or scraped reference images.
- [ ] `CHANGELOG.md` updated under `Unreleased` for user-visible additions or breaking CLI changes.

## Dual Licensing

By submitting a contribution to this repository, you agree that your contribution is dual-licensed under the **MIT License** ([LICENSE-MIT](LICENSE-MIT)) and the **Apache License, Version 2.0** ([LICENSE-APACHE](LICENSE-APACHE)), at the recipient's option, without any additional terms or conditions.
