## What does this change?

<!-- Link the issue, e.g. "Closes #12" -->

## Biological rationale (if it changes dynamics)

<!-- Mechanism, references, and a before/after experiment (config + plot) -->

## Checklist

- [ ] `pre-commit run --all-files` (or `ruff check backend`) and `pytest` pass (conservation of matter included)
- [ ] Changes to the biology meet the [biology standard](https://github.com/vishalbhoir18/lifesynth-cell/blob/main/GOVERNANCE.md#biology-changes): equation, parameter values with units and sources, a validation test, references
- [ ] `npm --prefix frontend run build` passes (if the frontend changed)
- [ ] New parameters have a description, range and `live` flag in `WorldConfig`
- [ ] Models were regenerated with `blender/build_models.py` (if models changed)
- [ ] `docs/biology.md` updated (if assumptions changed)
- [ ] `CHANGELOG.md` updated under *Unreleased*

## Screenshots / plots

## Credit

<!-- First contribution? Tell us how you'd like to be listed in CITATION.cff at the next release
(name, ORCID iD, affiliation), or write "no thanks". If this builds on someone else's proposal or
review, mention them so that they are credited too. See "Credit" in GOVERNANCE.md. -->
