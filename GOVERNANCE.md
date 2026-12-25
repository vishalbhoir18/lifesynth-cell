# Governance

Lifesynth Cell is a young open-source project with one maintainer and a community that is just
forming. This page explains who decides what, what a change to the biology must include, and how
contributors get credit. It will change as the project grows. Propose changes to it in a pull
request, like any other change.

## Roles

### Contributors

Anyone who improves the project is a contributor: code, biology, experiments, lessons, translations,
3D models, documentation, reviews, bug reports, answers in Discussions. Your first accepted
contribution makes you one, whatever its kind.

### Maintainer

The project is led by its founder, **Vishal Bhoir** ([@vishalbhoir18](https://github.com/vishalbhoir18)).
The maintainer:

- reviews and merges pull requests, triages issues and moderates Discussions;
- holds every change to the model's rules to the standard in [Biology changes](#biology-changes);
- prepares releases and keeps [`CITATION.cff`](CITATION.cff) and the Zenodo archive up to date;
- enforces the [Code of Conduct](CODE_OF_CONDUCT.md).

As the community grows, regular contributors who review carefully and know an area well will be
invited to become maintainers with merge rights. New maintainers are announced in Discussions and
listed here.

### Science advisory group

Volunteers with training in biology (ecology, evolution, cell biology, physiology, microbiology,
systems biology and so on) or in science teaching, who look after the science. Advisors don't need
to write code. They:

- review issues and pull requests labelled `needs biology review`: is the mechanism real, is the
  equation right, are the parameter values plausible and sourced, with units, and would the
  validation test catch a mistake?
- suggest mechanisms, data and references, and help design validation tests;
- help decide what the model should leave out, and make sure `docs/biology.md` says so.

Advice is given in public, on the issue or pull request, so that everyone can learn from it. An
advisor's review is advice to the maintainer, not a veto. When reviewers disagree, the evidence
decides (see [How decisions are made](#how-decisions-are-made)).

**Joining.** Introduce yourself in the *Biology ideas* category of
[Discussions](https://github.com/vishalbhoir18/lifesynth-cell/discussions): your field, and the parts
of the model you could review. Anyone may review a proposal at any time; the group is simply the
people who have said they will keep doing it. Members are listed below and, once they have write
access, in [`.github/CODEOWNERS`](.github/CODEOWNERS), so that GitHub asks them to review changes to
the biology. You can step down at any time.

**Members:** none yet. You could be the first.

## How decisions are made

- **In the open.** Decisions are made on issues, pull requests and Discussions. If a decision is
  made somewhere else, it is written up on the relevant issue.
- **Lazy consensus.** A proposal can go ahead once people have had time to comment (a few days for
  small changes, at least a week for anything that changes how the model behaves) and no objection
  is left unanswered.
- **Evidence over authority.** Disagreements about biology are settled with references, data and
  experiments, not by seniority. "Show me the run" is a fair request.
- **When consensus fails**, the maintainer decides and explains why on the issue. The decision can
  be revisited when new evidence appears.
- **Big changes** (the licence, this document, the project's scope, or file formats that would break
  saved snapshots or experiments) are announced in Discussions at least two weeks before a decision.
- The maintainer may revert any change that breaks conservation of matter, determinism (the same
  seed and configuration must give the same run) or the test suite, and then help its author fix it.

## Biology changes

A change to how the simulation works (a new mechanism, a changed equation, a new or retuned
parameter) starts as a **Biology proposal** issue, unless it is a plain bug fix. Before it is
merged, the pull request must include:

1. **The equation.** The rule as implemented, with every symbol defined, written into
   `docs/biology.md` (or `docs/systems-biology.md` for the Gene Lab) next to the rules it
   interacts with.
2. **Parameter values with units and sources.** For every new or changed parameter: its value and
   plausible range, its units, the organism or system it was measured in, and the source (a paper
   with its DOI, and the table or figure). Explain the conversion to simulation units (1 length unit
   = 1 cell radius; 1 tick ≈ a few seconds of microbial time; biomass in nutrient units). If a value
   is an estimate or was tuned, say so and give the range you tried. New parameters go in
   `WorldConfig` with a description, range, unit and `live` flag.
3. **A validation test.** An automated test in `backend/tests/` that would fail if the mechanism
   were implemented wrongly, for example "uptake saturates at Vmax" or "the rate doubles per 10 °C
   when Q10 = 2". If the mechanism changes ecological or evolutionary dynamics, also include a
   before/after experiment: a TOML file in `experiments/`, the seeds used, and a plot or table
   showing the expected pattern.
4. **References.** Peer-reviewed sources, with DOIs where they exist, cited in the docs. Reviews
   and textbooks are fine for well-established principles.

The engineering rules in [CONTRIBUTING.md](CONTRIBUTING.md) still apply: matter is conserved, the
tick stays vectorised, runs stay deterministic, and `CHANGELOG.md` gets a line.

A proposal doesn't need all of this on day one. It can start as a paragraph and a reference. The
`needs biology review` and `needs implementation` labels track it until it is ready.

## Credit

Every kind of contribution counts: code, science (proposals, reviews, data, validation), teaching
(lesson plans, classroom testing), translation, 3D models and art, documentation, experiments,
accessibility and design work, bug reports and community help.

- **Everyone is recognised.** We follow the [all-contributors](https://allcontributors.org)
  specification. Its [emoji key](https://allcontributors.org/docs/en/emoji-key) names contribution
  types such as 🔬 research, 👀 reviews, ✅ tutorials, 🌍 translation, 🔣 data, ♿️ accessibility,
  🎨 design, 📖 documentation and 💻 code.
- **Release authors.** Every release is archived on [Zenodo](https://doi.org/10.5281/zenodo.24680214)
  with its own DOI, and Zenodo takes the release's author list from [`CITATION.cff`](CITATION.cff).
  Before each release the maintainer adds to its `authors` everyone whose contribution is part of
  that release: merged work, and the reviews, data or designs that shaped it. You become an author
  of a citable software release, which you can list on your CV and ORCID record. Bug reports,
  questions and ideas are credited in the contributors list, but don't on their own make you a
  release author.
- **Order.** The maintainer comes first, then everyone else alphabetically by family name. We don't
  rank contributions.
- **Your details.** Tell us how you would like to be listed (name, ORCID iD, affiliation) in your
  first issue or pull request. You can change your entry, or ask to be left out, at any time.
- **Papers.** Papers about Lifesynth Cell, such as a software paper or a validation study, offer
  co-authorship to everyone who made a substantial intellectual contribution to the work reported,
  describe each author's role with the [CRediT](https://credit.niso.org) taxonomy, and acknowledge
  everyone else.
- **Shared commits.** If a pull request builds on someone else's proposal or review, add a
  `Co-authored-by: Name <email>` line to the commit message so that GitHub credits them too.
