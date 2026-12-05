# Repository Agent Guidelines (`glintair/3d-model-skills`)

All AI coding agents and contributors working in this repository MUST enforce strict repository isolation and cleanliness before editing, staging, or committing.

## 1. Strict Cross-Repo & Unrelated File Exclusion

- **Stay inside this repository:** Only stage, commit, and reference files belonging to `glintair/3d-model-skills`. Never copy, import, or commit unrelated files, proprietary tools, or project-specific code from any other repository.
- **Engine- and repo-agnostic skills & templates:** Keep `skills/`, `templates/`, `README.md`, and `CHANGELOG.md` completely free of external repository paths (such as external `lib/`, `test/`, `tool/`, `web/`, or `work/` paths), internal app/rig symbols, internal module/host filenames, or external test-runner commands.
- **No model binaries or unrelated assets:** Never commit `.glb`, `.stl`, `.3mf`, `.blend`, `.obj`, `.fbx`, raw photo scrapes, scratch `work/`/`out/` folders, or unattributed third-party images into this repository. Only `skills/*/SKILL.md` (+ `REFERENCE.md`), `templates/*`, documentation markdown, and explicitly attributed `docs/images/` showcase plates belong here.

## 2. Privacy, Secrets & Copyright Gate

- **Zero local paths:** Never commit `/home/...`, `/Users/...`, `C:\Users\...`, or `file:///...` paths anywhere in scripts, docs, or CLI defaults (use `Path(".")` or relative paths).
- **Zero secrets or personal info:** Never commit API keys, tokens, credentials, private endpoints, or personal email addresses.
- **Keep `SKILL.md` concise & standard:** Every skill under `skills/<name>/SKILL.md` must keep valid YAML frontmatter (`name`, `description`) and portable, engine-agnostic instructions.

## 3. Mandatory Pre-Commit Checks

Before committing changes to `main`:
1. Compile-check and self-test verification templates:
   - `python3 -m py_compile templates/*.py`
   - `python3 -B templates/validate_unified_glb.py --selftest`
   - `python3 -B templates/barrel_register.py --selftest`
2. Verify all relative markdown links and `SKILL.md` YAML frontmatter resolve cleanly.
3. Verify `git status` and `git diff` contain zero unrelated files from other repositories, zero binary model dumps, zero local machine paths, and zero secrets.
