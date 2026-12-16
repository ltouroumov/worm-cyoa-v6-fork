# Automatic Section Ordering — Design

Date: 2026-12-15 · Status: approved; execution deferred until community feedback on the rules is in
Re-validated 2026-12-16 against the Discord update (`project-v17.json` at commit `297418d3`, "pre-sorting").

## Intent

Contributions to the CYOA arrive unordered (merged from Discord/moderation). Today someone sorts them by hand. The build should leave the sections named below in a deterministic order on every run, so the published viewer is always browsable and nobody hand-sorts after a merge.

## Goals

1. **Alternate Earths** (4 pages, 351 objects): alphabetical by title. `[REDACTED]` (`qtxn`) stays pinned first. The section ends with a deliberate tail that stays last, in order: a divider object (`head--AltEarDiv`, empty title) followed by `Other World (Weaker)`, `(Even)`, `(Stronger)`. Only the 346 objects between `[REDACTED]` and the divider are sorted. Today just two things move: `Gaia (Final Fantasy IX)` goes from among the E/F entries to the G's, and `Warhammer: Fantasy` / `Warhammer: Age of Sigmar` swap.
2. **Objects of Power** (11 sections): each section is split into an **(Original)** half and a **(Franchise)** half, as the Powers sections already are.
   - Original: alphabetical by title.
   - Franchise: ordered by franchise tag (the trailing `(Franchise)` of the title), then by title.
3. **Crossover Companions** (11 letter rows, `A to B: Companions` … `U to Z: Companions`):
   - each row is sorted internally by franchise tag; companions of one franchise keep their current relative order (stable sort);
   - a build-time **flag** reports any companion whose franchise's first letter does not match its row. Nothing is moved; moderators fix it by hand.
4. **Tier 1 Shard Powers** (12 class rows): ascending by SP cost (1 → 15), stable within a price.
5. **Alternate Earth Modifiers** (`ibxr`, 258 entries, not paginated): split like Objects of Power into **(Original)** (untagged: the 9 generic modifiers plus `Level Cap`, sorted by title) and **(Franchise)** (stable sort by franchise tag only, never by title, so entries of one franchise keep their current order; paged at 100 through `balance.yaml`, ≈3 pages), with a Title row. Alternate Earth *Missions* are out of scope.
6. A **row-size flag**: a patch logs every row with more than 150 objects, since those need pagination. Warning only.
7. A new `row.edit` tool that sets a row's title, used (with the existing `row.split`) for the Original/Franchise migrations.

## Non-goals / anti-goals

- No automatic moving of objects between rows. Misplacement is reported, never "fixed".
- No title-heuristic classification at build time. The Objects of Power Original/Franchise row *is* the classification; no exception list.
- No sorting of Worm Companions, Original Companions, or any other section.
- Anti-goal: a sort that silently reshuffles content outside the named areas, or that fails the build on moderator mistakes.

## Constraints

- `cyoa/ops/` stays pure (no I/O/console); `cyoa/tools/` does I/O and printing. 2-space indent, double quotes, ruff.
- No test suite exists. Verification = run the sort in lint mode / dry-run and inspect diffs on `project-v17.json`.
- `pyproject.toml` requires Python 3.15, which is not installed on this machine (`uv python install 3.15` needed before anything runs).
- The balance step rewrites its YAML after redistributing pages, so a group's row list must live in exactly one config file.

## Decisions already made (by the user)

- **"The" is not skipped.** Plain case-insensitive comparison, which is what the scripts and all already-sorted rows (Book, Consumable OoP; T: Companions) do. No option is added.
- Split Objects of Power, and Alternate Earth Modifiers, rather than keep an exception list.
- Alternate Earth Missions are not sorted. The 150-object flag is a warning in the build log, like the companion flag.
- Companion mismatches are flagged, not moved.
- Reuse the existing `rows.sort` step (Approach A below).
- `row.split` already exists and stays as it is. A separate, small `row.edit` tool sets titles.
- The nine Objects of Power sections without a Title row get one, copied from the existing Weapon Title row.

## Approaches

- **A — reuse `rows.sort` (chosen).** Add comparators beside `lexicographic`, enable the step in `build.yaml`, configure via YAML. Least new code; the step, intervals, composite sort and paging already exist.
- **B — one dedicated build step per section.** More code, duplicates `rows.sort`. Rejected.

## Design

### 1. Comparators (`cyoa/sort/__init__.py`)

All case-insensitive, no article skipping. A "franchise tag" is the last `(...)` group at the very end of the title, or empty if none.

| Name | Key | Used by |
|---|---|---|
| `lexicographic` (exists) | title | Alternate Earths, OoP Original |
| `franchise` | (tag, title); untagged first | OoP Franchise |
| `franchise_tag` | tag only → stable | Crossover Companions, Alternate Earth Modifiers (Franchise) |
| `cost` | integer value of the object's `SP` score → stable | Tier 1 |

`cost` finds the score through the project's point types (the one whose `afterText` is `SP`, id `rm` today). Objects without the score sort last (builder's call: log them). Python's `sorted` is stable, so "stable" needs no extra code.

### 2. Configuration

- **`balance.yaml`** gains `sort:` entries on the *paged* groups (single source of truth for their row lists): Alternate Earths (`lexicographic`, interval `qtxn:head--AltEarDiv`; both boundaries are exclusive, so `[REDACTED]`, the divider and the `Other World` trio never move) each OoP Franchise group (`franchise`), and the Alternate Earth Modifiers Franchise group (`franchise_tag`).
- **`sort.yaml`** (new) holds single-row groups, each with `rows: [id]` and `sort: {rule: ...}`: 12 Tier 1 rows (`cost`), 11 Crossover Companion rows (`franchise_tag`), 12 Original rows: the 11 OoP ones and Alternate Earth Modifiers (`lexicographic`).
- **`build.yaml`**: two `rows.sort` steps (one per config) and a `patch` step "Flag misplaced companions", all after the fix patches and before "Balance Rows"; a `patch` step "Flag oversized rows" *after* "Balance Rows" so it reports the final, paged state.
- **The ordering rules live only in the YAML** (`rule:` per group). The rules are still awaiting community feedback, so changing one later is a config edit, and a new rule is one comparator function.

Known gap to fix: `RowsSortStep` calls `sort_composite_rows` without passing the group's `prefix`, so redistributed pages would get un-prefixed row IDs (the balance step uses `group--`). Pass `prefix` through.

### 3. Misplaced-companion flag (`cyoa/patch/__init__.py`)

`FlagMisplacedCompanions(PatchBase)` with `@patch(target="object")` taking the parent `row`.

- Applies only to rows whose title matches `^([A-Z])(?: to ([A-Z]))?: Companions$` — the letter range comes from the title, so there is no table to maintain.
- Companion franchise = trailing tag; its first letter (uppercased) must be inside the row's range. Objects with no tag are also flagged.
- Output: `console.print` warning with object title, current row, expected row (as `TrimSpaces`/`KeyAddons` do). Never mutates, never raises. Currently 0 of 1,167 are misplaced, so it starts silent.

### 4. `row.edit` tool (`cyoa/ops/rows.py`, `cyoa/tools/row_tools.py`)

New tool, registered in `row_tools.TOOLS` like the others: `row.edit --project FILE --row-id ID --title TITLE`. A pure `edit_row(project, row_id, *, title)` in `ops/rows.py` does the work; the tool loads, calls, prints the old and new title, saves. Unknown row → red message, non-zero exit. Only the title is editable for now.

`row.split` is unchanged. `row.split --before --after-obj X` already makes X the first object of the new row (new row = deep copy of the original with a random ID, inserted right after it).

### 5. One-time Original/Franchise migration (run on `project-v17.json`)

Per section (the 11 Objects of Power sections: Weapon, Wearable, Vehicle, Property, Book, Magical, Technological, Consumable, Crystal, Ally, Miscellaneous; and Alternate Earth Modifiers, `ibxr`). The 7 false-crossover moves below apply to Objects of Power only; `Level Cap` is untagged, so it lands in Original by itself:
1. Paged sections (Weapon, Wearable): `row.merge` the pages into one row.
2. `objects.sort` → untagged entries first, tagged after: `--rule cyoa.sort:franchise` for Objects of Power, `--rule cyoa.sort:franchise_tag` for `ibxr` (stable, so franchise entries keep their order).
3. Move the 7 known false crossovers (`Bag of Holding (Greater)`, `Handy Haversack (Greater)`, `Storage Ring (Lesser)`, `Doubletime™ PROTOTYPE (2) (1)`, `A Certified Good Boi (or Girl)`, `Your Own Faerie Hound(s)`, `B.R.A.I.N (9)`) into the Original half with a throwaway script (not committed).
4. `row.split --before --after-obj <first franchise object>`, then `row.edit` twice to title the halves "<Section> (Original)" and "<Section> (Franchise)". The original row keeps its ID. Because the new row is a copy, it carries the same requirements, so the existing selector objects (`WeapOP`, `OpenOP`, …) show/hide both halves.
5. **Title rows.** The two paged Objects of Power sections already have one (`WeapOoP--Title`, `WearOoP--Title`: 0 objects, section title, the section note in `titleText`). For each of the other ten sections (nine Objects of Power plus Alternate Earth Modifiers), a throwaway script creates `<Name>--Title` (e.g. `VehicOoP--Title`, `AltEarthMods--Title`) as a copy of the section's current row with its objects cleared and its own `titleText` kept (the note, or for `ibxr` "Modifiers that add elements of Alternate Earths…"), inserted directly before the Original row. The Original/Franchise rows then get an empty `titleText`, as the Weapon page rows have. The builder compares the Weapon Title row with the Weapon page rows (`styling`, `isPrivateStyling`, `resultGroupId`, `titleText` are the fields that differ) and mirrors that for the new rows.
6. Add the Franchise row to `balance.yaml` (prefix `group--`, `max_objects: 100`); the Original row to `sort.yaml`. For Weapon and Wearable, rewrite the existing group's `rows:` list: the merged pages no longer exist, and the Original row leaves the group. Run `row.balance` so the paged rows exist before the result is committed.

Before saving, the script prints each section's Original/Franchise counts for review.

### 5b. Row-size flag (`cyoa/patch/__init__.py`)

`FlagOversizedRows(PatchBase)` with `@patch(target="row")`: if `len(row["objects"]) > 150`, `console.print` a warning with the row title, id and count. Strictly above 150; exactly 150 is fine. Never mutates or raises. It runs after "Balance Rows": before balancing, a freshly split Franchise row would look oversized. Expected output on today's (pre-migration) project: 11 rows; after the migration the remaining ones are `nwgn`, `jsch`, `iu9w`, `xk24`, `8lqj`, `rw0w`, `fvd3`, `0unu`. None of the split rows (Property, Technological, Alternate Earth Modifiers) may appear.

### 6. Verification

- `objects.sort --lint` / `rows.sort` dry-run shows the diff for each of the four areas.
- After the Alternate Earths sort the last four objects are still `head--AltEarDiv`, `8oe0`, `vzmj`, `ywl5`.
- Rebuild; `check` step must pass; compare object counts before/after (no object lost or duplicated, 1:1 by ID).
- Confirm the viewer loads the new rows.

## Assumption to confirm with the moderators

The Alternate Earths tail is protected by an interval, so an entry added *after* the divider would never be sorted. In the last ten releases every new Alternate Earth (e.g. `Superpowereds`, `Stray Cat Strut`, `Gaia (Final Fantasy IX)`) was added above the divider, so the interval matches how the list grows.

## Known limitations (handed to the moderators)

Alternate Earth Modifiers upgrades are *not* kept next to their parents by this work; a stable tag sort only keeps them in order when parent and upgrade share a tag. In `ibxr`, 22 upgrades do not: Pokémon/Pokemon (accent and variant tags like `Pokemon: Evolved`), Warhammer (`Warhammer`/`Warhammer: Fantasy` upgrades of `Warhammer: 40k` entries), `Pantheon Pact Enforcement Organization` (parents in two franchises), and `Level Cap` (no tag; requires `Yggdrasil System (Overlord)`). `Level Cap` therefore lands in (Original). The moderators are workshopping upgrade-aware rules; a dependency-aware comparator (an upgrade inherits its first required parent's tag) is the candidate, and would slot in as another comparator without changing the pipeline. Not in scope now.

## Left to the builder

- Exact IDs of new rows and the new Title rows. (The Alternate Earths interval boundaries are known: `qtxn` and `head--AltEarDiv`.)
- `cost` behavior for objects lacking an SP score.
- `cyoa/md_export/config/powers/shardless.py` and `cyoa/tools/meta.py` list `rbdo` (Miscellaneous OoP) by exact row ID. Keeping the Original row's ID is not enough: more than half of its objects moved to the Franchise row, so that row must be listed too (`group--oyy2xw`). Found in the final review. Rows paged later get new random `group--` IDs that these static lists will not include.
- If a section's Original half exceeds 100 objects later, move it from `sort.yaml` to `balance.yaml`.

## Builder-check notes (self-review, no subagent)

- *Answered by project:* sorting machinery, patch conventions, row cloning, `group--` prefix handling.
- *My calls:* `franchise_tag` stable; `cost` stable; flag is a log line; Original/Franchise naming; `row.edit` only edits the title; Title-row creation is a throwaway script, not a tool.
