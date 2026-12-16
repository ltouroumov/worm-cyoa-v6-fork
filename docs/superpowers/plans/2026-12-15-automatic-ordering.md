# Automatic Section Ordering Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the build leave Alternate Earths, Objects of Power, Alternate Earth Modifiers, Crossover Companions and Tier 1 Shard Powers in a deterministic order, and report misplaced companions and rows over 150 objects.

**Architecture:** New comparators in `cyoa/sort/__init__.py` feed the existing `rows.sort` build step, configured by `balance.yaml` (paged groups) and a new `sort.yaml` (single rows). Two `PatchBase` subclasses log misplaced companions and oversized rows. Objects of Power and Alternate Earth Modifiers rows are split once into (Original)/(Franchise) with `row.split` and a new `row.edit` tool.

**Tech Stack:** Python 3.15, `uv`, `rich`, PyYAML, ruff.

**Spec:** `docs/superpowers/specs/2026-12-15-automatic-ordering-design.md`

## Global Constraints

- `cyoa/ops/` is pure (no I/O, no console); `cyoa/tools/` does I/O and printing.
- 2-space indent, double quotes; run `uvx ruff check cyoa/` and `uvx ruff format cyoa/` before every commit.
- The repo has **no test suite** (CLAUDE.md). Verification is by running commands against `project-v17.json`; do not add a test framework.
- Python 3.15 is required by `pyproject.toml` and is not installed here: run `uv python install 3.15` once before Task 1.
- "The" is **not** skipped: plain case-insensitive comparison everywhere.
- Franchise tag = the last `(...)` group at the very end of a title; none → untagged.
- Commit messages end with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
- Never move objects between rows automatically (except the one-time migration, Task 6).
- Row-size flag threshold: strictly more than 150 objects; the flag step runs after "Balance Rows".
- `Save project` overwrites the input file in place. Experiments run on the working tree and are undone with `git checkout -- project-v17.json balance.yaml sort.yaml`; commit only after verification.
- Execution is deferred until community feedback on the rules arrives. If a rule changes, edit the `rule:` in YAML or add a comparator in Task 1; no other task changes.
- Alternate Earth *Missions* (`aemajch`) are out of scope.
- Alternate Earths: sort only between `qtxn` (`[REDACTED]`) and `head--AltEarDiv` (the divider, empty title). The divider and the three `Other World` objects after it (`8oe0`, `vzmj`, `ywl5`) must stay last, in that order. Never use `qtxn:*` here.
- Alternate Earth Modifiers (Franchise) is a **stable** tag-only sort. Upgrade-aware ordering (22 upgrades in `ibxr` have a tag different from their parent's, plus `Level Cap`, untagged) is out of scope; the moderators are designing it.

## Review Focus

1. **Odd tags:** titles with several trailing groups (`Doubletime™ PROTOTYPE (2) (1)`), nested parentheses, or no tag must not crash a comparator (Task 1).
2. **Bad SP values:** an object whose SP score is missing or non-numeric sorts last and does not crash `cost` (Task 1).
3. **Untagged or non-letter companions:** no tag, or a franchise starting with a digit/symbol, is flagged, not raised (Task 4).
4. **Idempotence and conservation:** running the sort steps twice changes nothing the second time, and no object is lost or duplicated by sort, split or balance (Tasks 3, 6, 7).
5. **Unknown row on `row.edit`:** exits non-zero with a red message and saves nothing (Task 2).
6. **Row-size boundary:** a row of exactly 150 objects is not flagged, 151 is; empty Title rows (0 objects) never are (Task 5).
7. **Alternate Earths tail:** the divider and the `Other World (Weaker/Even/Stronger)` trio stay last and in order; a plain alphabetical sort would scatter them (the divider's title is empty) (Task 7).

---

### Task 1: Comparators `franchise`, `franchise_tag`, `cost`

**Files:**
- Modify: `cyoa/sort/__init__.py`

**Interfaces:**
- Consumes: comparator calling convention from `cyoa/ops/sort.py:make_sort_key` — a comparator is `(a, b, **extra)` where `extra` may include `context` (a `SortContext` with `point_types: dict[str, dict]`).
- Produces (all in `cyoa.sort`):
  - `franchise_of(title: str) -> str` — lowercased tag text, `""` if none.
  - `franchise(a: dict, b: dict) -> int` — key `(franchise_of(title), title.lower())`.
  - `franchise_tag(a: dict, b: dict) -> int` — key `franchise_of(title)` only (stable within a franchise).
  - `cost(a: dict, b: dict, context) -> int` — key = integer `value` of the object's score whose point type has `afterText == "SP"`; missing/non-numeric → sorts after every number.

- [ ] **Step 1: Define the check.** Run (expected to FAIL now with `ImportError`):

```bash
uv run python -c "
from cyoa.sort import franchise_of, franchise, franchise_tag
assert franchise_of('Ascalon (Ben 10)') == 'ben 10'
assert franchise_of('Doubletime™ PROTOTYPE (2) (1)') == '1'
assert franchise_of('Plain Title') == ''
assert franchise_of('Foo (Bar (Baz))') == ''   # nested: not a simple tag, no crash
a, b = {'title': 'Zed (Alpha)'}, {'title': 'Amy (Beta)'}
assert franchise(a, b) < 0 and franchise_tag(a, b) < 0
assert franchise({'title': 'Plain'}, a) < 0     # untagged first
assert franchise_tag({'title': 'Zed (X)'}, {'title': 'Amy (X)'}) == 0   # stable tie
"
```

- [ ] **Step 2: Implement** `franchise_of`, `franchise`, `franchise_tag` using the regex `\(([^()]*)\)\s*$` on the title.

- [ ] **Step 3: Re-run Step 1's command.** Expected: no output, exit 0.

- [ ] **Step 4: Check `cost` and bad values:**

```bash
uv run python -c "
from cyoa.sort import cost
from cyoa.ops.sort import SortContext
ctx = SortContext(project={}, point_types={'rm': {'id': 'rm', 'afterText': 'SP'}}, groups={})
def o(v): return {'title': 't', 'scores': [{'id': 'rm', 'value': v, 'afterText': 'SP'}]}
assert cost(o('1'), o('15'), context=ctx) < 0
assert cost(o('15'), o('15'), context=ctx) == 0
assert cost(o('3'), o('x'), context=ctx) < 0     # non-numeric last
assert cost(o('3'), {'title': 't', 'scores': []}, context=ctx) < 0   # missing last
"
```

Expected: exit 0. Implement `cost` to satisfy it (find the SP point-type id from `context.point_types` by `afterText`).

- [ ] **Step 5: Check against real data.** Existing sections must already satisfy the new rules (this is the lint):

```bash
for r in tc7n wtn7 vs8q r2u5 ghw4 nwgn z0zb 4x5f xu5q b7r5 bbyi hyzg; do uv run cyoa objects.sort --project project-v17.json --row-id $r --rule cyoa.sort:cost --lint; done
for r in BookOoP ConsumableOoP; do uv run cyoa objects.sort --project project-v17.json --row-id $r --rule cyoa.sort:franchise --lint; done
```

Expected: all twelve Tier 1 rows "correctly sorted". For the two Objects of Power rows only the non-crossover/crossover ordering is guaranteed; report the output and ensure no exception.

- [ ] **Step 6: Commit** `cyoa/sort/__init__.py` ("sort: add franchise, franchise_tag and cost comparators").

---

### Task 2: `row.edit` tool

**Files:**
- Modify: `cyoa/ops/rows.py`, `cyoa/tools/row_tools.py`

**Interfaces:**
- Produces: `edit_row(project: dict, row_id: str, *, title: str) -> str` in `cyoa/ops/rows.py` — sets the title, returns the old title, raises `KeyError` if the row is missing. `RowEditTool` (`name = "row.edit"`, args `--project`, `--row-id`, `--title`, all required) appended to `row_tools.TOOLS`.

- [ ] **Step 1: Implement `edit_row`** (pure) and `RowEditTool`, modelled on `RowSplitTool`. On `KeyError`, print the message in red and `raise SystemExit(1)` **before** saving; on success print `old → new` and save.

- [ ] **Step 2: Verify** on a copy so the project is untouched:

```bash
cp project-v17.json /tmp/claude-1001/-home-ldavid-Projects-worm-cyoa-v6-fork/43cb168a-8245-4440-8375-816aac65214c/scratchpad/edit-test.json
S=/tmp/claude-1001/-home-ldavid-Projects-worm-cyoa-v6-fork/43cb168a-8245-4440-8375-816aac65214c/scratchpad/edit-test.json
uv run cyoa row.edit --project $S --row-id VehicOoP --title "Vehicle Objects of Power (Original)"
uv run cyoa row.list --project $S | grep VehicOoP
uv run cyoa row.edit --project $S --row-id nope --title x; echo "exit=$?"
```

Expected: the list shows the new title; the last command prints a red message and `exit=1`.

- [ ] **Step 3: Commit** ("tools: add row.edit").

---

### Task 3: Pass the group prefix through `rows.sort`

**Files:**
- Modify: `cyoa/ops/sort.py` (`sort_composite_rows`), `cyoa/build/steps/rows.py` (`RowsSortStep`)

**Interfaces:**
- Consumes: `redistribute_to_rows(..., prefix: str | None)` in `cyoa/ops/rows.py`.
- Produces: `sort_composite_rows(..., prefix: str | None = None)`, forwarded to `redistribute_to_rows`; `RowsSortStep` passes `prefix=group.get("prefix")`.

- [ ] **Step 1: Add the parameter and forward it** in both places.

- [ ] **Step 2: Verify by inspection now, behaviour in Task 7.** `grep -n "prefix" cyoa/ops/sort.py cyoa/build/steps/rows.py` shows the parameter reaching `redistribute_to_rows`. Task 7 Step 4 checks the behaviour: after the paged sort, any row created by redistribution has an ID starting with `group--`.

- [ ] **Step 3: Commit** ("sort: forward group prefix when redistributing").

---

### Task 4: `FlagMisplacedCompanions` patch

**Files:**
- Modify: `cyoa/patch/__init__.py`

**Interfaces:**
- Consumes: `PatchBase`, `@patch(target="object")` — handler params `(self, obj, row)`; `visit_project` supplies `row` as a parent for objects.
- Produces: `FlagMisplacedCompanions(PatchBase)`, referenced as `cyoa.patch:FlagMisplacedCompanions`; `console.print` one warning per misplaced object: `title`, current row title, expected row title.

- [ ] **Step 1: Implement** a handler `(self, obj, row, project)` (both parents are supplied by `visit_project`). Only act when `row["title"]` matches `^([A-Z])(?: to ([A-Z]))?: Companions$` (range = first letter to second letter, or single letter). Tag via `cyoa.sort.franchise_of`'s regex (reuse, do not duplicate). Flag when the tag is empty, or its uppercased first character is not inside the row's range. Expected row: scan `project["rows"]` titles for the one whose range contains the letter; if none, print "no matching section". Never mutate, never raise.

- [ ] **Step 2: Verify silent on real data:**

```bash
uv run python -c "
import json
from cyoa.patch import FlagMisplacedCompanions
from cyoa.ops.project import visit_project
visit_project(json.load(open('project-v17.json')), FlagMisplacedCompanions())
"
```

Expected: no warning lines (0 of 1,167 misplaced).

- [ ] **Step 3: Verify it flags** — in the same style, load the project, move the object titled `Sabrina (Sabrina the Teenage Witch)` into row `evpt` in memory, run the patch, and expect exactly one warning naming `evpt` and `S: Companions`. Also append `{"title": "No Tag"}`-style objects (copy of a real object with the title changed to `No Tag` and `Odd (10th Kingdom)`) to `evpt`; expect warnings for both and no exception.

- [ ] **Step 4: Commit** ("patch: flag misplaced crossover companions").

---

### Task 5: `FlagOversizedRows` patch

**Files:**
- Modify: `cyoa/patch/__init__.py`

**Interfaces:**
- Produces: `FlagOversizedRows(PatchBase)`, referenced as `cyoa.patch:FlagOversizedRows`; handler `@patch(target="row")` taking `row`; module constant `MAX_ROW_OBJECTS = 150`. Prints one `console.print` warning per row with strictly more than `MAX_ROW_OBJECTS` objects: row title, id, count.

- [ ] **Step 1: Implement** the patch. It never mutates or raises.

- [ ] **Step 2: Verify counts on real data:**

```bash
uv run python -c "
import json
from cyoa.patch import FlagOversizedRows
from cyoa.ops.project import visit_project
visit_project(json.load(open('project-v17.json')), FlagOversizedRows())
"
```

Expected: 11 warnings, for `nwgn jsch iu9w xk24 PropOoP TechnoOoP 8lqj rw0w fvd3 0unu ibxr`.

- [ ] **Step 3: Verify the boundary** in the same style on an in-memory project: set a row to exactly 150 objects (no warning) then 151 (one warning); a 0-object Title row never warns.

- [ ] **Step 4: Commit** ("patch: flag rows over 150 objects").

---

### Task 6: One-time Original/Franchise migration

**Files:**
- Modify: `project-v17.json`, `balance.yaml`
- Create: `sort.yaml` (the Original-row entries only for now; Task 7 adds the rest)
- Throwaway (do NOT commit): scripts in the scratchpad directory for steps 4 and 6.

**Interfaces:**
- Consumes: `row.merge`, `objects.sort --rule cyoa.sort:franchise`, `row.split --before --after-obj`, `row.edit` (Task 2), `row.copy`.
- Produces: for each of 12 sections — the 11 Objects of Power sections (Weapon, Wearable, Vehicle, Property, Book, Magical, Technological, Consumable, Crystal, Ally, Miscellaneous) and Alternate Earth Modifiers (`ibxr`) — an `(Original)` row that keeps the section's existing row ID, a `(Franchise)` row, and a Title row `<Name>--Title` before them (`<Name>OoP--Title` for Objects of Power, `AltEarthMods--Title` for `ibxr`).

- [ ] **Step 1: Snapshot.** Write a throwaway script that records, per section, the set of object IDs and total count. Keep it for Step 7.

- [ ] **Step 2: Merge paged sections.** `row.merge --from-row-ids group--cwwpe9 group--c7faw0 --dest-row-id group--WeaponOoP`; likewise `group--2bu0xd group--epzg09` into `group--WearOoP`.

- [ ] **Step 3: Sort each section.** Objects of Power rows: `objects.sort --project project-v17.json --row-id <ID> --rule cyoa.sort:franchise`. `ibxr` (no merge needed) uses `--rule cyoa.sort:franchise_tag` instead, so entries of one franchise keep their current order; untagged entries (the 9 generic modifiers and `Level Cap`) move to the top.

- [ ] **Step 4: Move the 7 false crossovers** to the end of the untagged block of their row, using a throwaway script keyed on object titles. Wearable: `Bag of Holding (Greater)`, `Handy Haversack (Greater)`, `Storage Ring (Lesser)`, `Doubletime™ PROTOTYPE (2) (1)`. Ally: `A Certified Good Boi (or Girl)`, `Your Own Faerie Hound(s)`, `B.R.A.I.N (9)`. Objects of Power only: `ibxr`'s `Level Cap` is untagged and already sits in the untagged block.

- [ ] **Step 5: Split and title.** For each section, find the first object whose title has a franchise tag (after Step 4's block); `row.split --project project-v17.json --row-id <ID> --before --after-obj <that object id>` (for `ibxr` the first tagged object comes right after `Level Cap`, which Step 3's sort has moved into the untagged block); then `row.edit` the original row to `<Section> (Original)` and the new row to `<Section> (Franchise)`.

- [ ] **Step 6: Title rows.** Throwaway script: for the ten sections without one (the nine Objects of Power sections other than Weapon/Wearable, and `ibxr`), deep-copy the section's current row, clear its `objects`, set `id` (`VehicOoP--Title`, …, `AltEarthMods--Title`) and `title` to the plain section name, insert it directly before the Original row, and set `titleText = ""` on the Original and Franchise rows (the Title row keeps the original `titleText`). First diff `WeapOoP--Title` against `group--WeaponOoP` and mirror the differing fields (`styling`, `isPrivateStyling`, `resultGroupId`) the way Weapon does it.

- [ ] **Step 7: Conservation and review.** Rerun the Step 1 script: per section, the union of Original + Franchise object IDs equals the snapshot, with no duplicates. Print each section's Original/Franchise counts and show them to the user for review before Step 8. Expected: Original counts include the 7 exceptions; Weapon ≈ 68/168; `ibxr` 10/248, with `Level Cap` in Original. Also print the 10 `ibxr` Original titles and the 7 moved titles, and for `ibxr` check that the Franchise half keeps the original relative order of every franchise's entries (compare each tag's ID list before and after).

- [ ] **Step 8: Register groups.** Add each Franchise row to `balance.yaml` as a group (`title: <Section> (Franchise)`, `max_objects: 100`, `prefix: group--`, `rows: [<id>]`). For Weapon and Wearable, edit the existing group instead: new title, and `rows:` replaced by the new Franchise row ID (the merged pages are gone and the Original row `group--WeaponOoP` / `group--WearOoP` leaves the group). Add each Original row id to `sort.yaml` (format in Task 7). Then run `uv run cyoa row.balance --project project-v17.json --config balance.yaml` so Weapon, Wearable and `ibxr` Franchise are paged (`ibxr` ≈3 pages) and the Franchise rows carry the `group--` prefix.

- [ ] **Step 9: Verify the build still checks:** `uv run cyoa build --step "Validate project"`. Expected: no new errors versus before the migration (run it on the pre-migration file first for the baseline, via `git stash` or a checkout of HEAD). New rows may add backpack warnings; they are warnings only, and copying `resultGroupId` as in Step 6 should avoid them.

- [ ] **Step 10: Commit** `project-v17.json balance.yaml sort.yaml` ("project: split Objects of Power and Alternate Earth Modifiers into Original/Franchise").

---

### Task 7: Sort configuration and build steps

**Files:**
- Modify: `balance.yaml`, `sort.yaml`, `build.yaml`

**Interfaces:**
- Consumes: `rows.sort` step contract (`config["groups"][i]` = `{rows, sort: {rule, args?, intervals?}, max_objects?, title?, prefix?}`); comparators from Task 1; `FlagMisplacedCompanions` from Task 4; `FlagOversizedRows` from Task 5.
- Produces: steps named `"Sort paged sections"` (config `balance.yaml`), `"Sort single rows"` (config `sort.yaml`) and `"Flag misplaced companions"` (patch), placed after "Apply fix patches" and before "Balance Rows"; and `"Flag oversized rows"` (patch), placed directly after "Balance Rows".

- [ ] **Step 1: `balance.yaml`.** Add `sort:` to the Alternate Earths group (`rule: cyoa.sort:lexicographic`, `intervals: ["qtxn:head--AltEarDiv"]` — `qtxn` is `[REDACTED]`, the first object, and `head--AltEarDiv` is the divider before the `Other World` trio; boundaries are exclusive, so both ends and the tail stay put) and to every Objects of Power Franchise group (`rule: cyoa.sort:franchise`) and to the Alternate Earth Modifiers Franchise group (`rule: cyoa.sort:franchise_tag`).

- [ ] **Step 2: `sort.yaml`** (`groups:` list, each `{rows: [id], sort: {rule: ...}}`):
  - the 12 Tier 1 rows `tc7n wtn7 vs8q r2u5 ghw4 nwgn z0zb 4x5f xu5q b7r5 bbyi hyzg` → `cyoa.sort:cost`
  - the 11 companion rows `evpt kzzu t2d7 101z btnd tjn1 hleola 9afr nk89 TMComp MiscC` → `cyoa.sort:franchise_tag`
  - the 12 Original rows from Task 6 (11 Objects of Power plus Alternate Earth Modifiers) → `cyoa.sort:lexicographic`

- [ ] **Step 3: `build.yaml`.** Add the four steps at the positions above (`uses: rows.sort` with `with: { config: ... }`; `uses: patch` with `patches: [cyoa.patch:FlagMisplacedCompanions]`; `uses: patch` with `patches: [cyoa.patch:FlagOversizedRows]`). Check ordering with `uv run cyoa build --dry-run`.

- [ ] **Step 4: Run the new steps for real.** `uv run cyoa build --step "Sort single rows" --step "Sort paged sections" --step "Flag misplaced companions" --step "Balance Rows" --step "Flag oversized rows" --step "Save project"` (steps run in `build.yaml` order; `Save project` overwrites `project-v17.json`, so inspect with `git diff --stat` and undo with `git checkout -- project-v17.json balance.yaml sort.yaml` if wrong). Expected: each group reported "Sorted"; no companion warnings; oversized warnings only for `nwgn jsch iu9w xk24 8lqj rw0w fvd3 0unu` (not `PropOoP`, `TechnoOoP`, or any `ibxr` row); no exception; every row ID in `balance.yaml` still starts with `group--`. Alternate Earths: first object is still `[REDACTED]`; the last four objects of the final page are still `head--AltEarDiv 8oe0 vzmj ywl5`; and only `Gaia (Final Fantasy IX)` (moves after `Gachiakuta`) and the `Warhammer: Fantasy` / `Warhammer: Age of Sigmar` pair (swap) change position. Companion rows `evpt kzzu btnd hleola nk89 MiscC` change (they are not tag-sorted today); the other five and all 12 Tier 1 rows do not.

- [ ] **Step 5: Idempotence.** Run the same command a second time and confirm `git diff` shows no further change to `project-v17.json`, then confirm every `objects.sort --lint` for a sample (Tier 1 row, an Original row, a Franchise page set, `evpt`) reports sorted. Confirm total object count and ID set equal the Task 6 snapshot plus nothing else.

- [ ] **Step 6: Full build.** `./make.sh`. Expected: completes; the viewer exports contain the new rows. Check `git diff --stat` touches only `project-v17.json`, `viewer*/project.json`, `powers-v17.csv`, configs, and `build.yaml`.

- [ ] **Step 7: Commit** ("build: sort Alternate Earths, Objects of Power, Alternate Earth Modifiers, Companions and Tier 1; flag oversized rows").
