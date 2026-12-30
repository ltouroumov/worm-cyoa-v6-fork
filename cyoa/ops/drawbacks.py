"""Build the Alternate Earth Drawbacks sections, sorted like the Crossover Companions.

The Drawbacks tab gets the franchise modifiers that give points, so players in an
Alternate Earth setting find them with the other drawbacks. Every mirror keeps the
requirements of its modifier (some only apply to their own Alternate Earth), and
the mirror and its modifier exclude each other so the points can't be taken twice.

A drawback is tied to a world when it requires one of the Alternate Earths. Those
go into the Alternate Earth Drawbacks, split like the Crossover Companions: a row
of tabs opens the worlds of one part of the alphabet, filed by franchise, the last
part of the title in parentheses. The drawbacks that work in any world go into an
"(Alternate Earth)" row under the Drawbacks category a config file names.

Setting drawbacks, written for one franchise, come from data files (see
`setting_drawbacks/`). Each is linked to the Alternate Earth whose title is its
franchise, or one of the titles it lists; a franchise without an Alternate Earth
waits until one is added.

The rows are derived data: every run removes the rows and links of a previous run
and rebuilds them, so edits to the modifiers carry over and edits to the mirrors
are lost. Drawbacks written in the editor for the Alternate Earth Drawbacks row
itself are kept: they move into the tab rows, and a later run sorts them again.
"""

import copy
import re
import unicodedata
from dataclasses import dataclass

from cyoa.ops.common import find_first, find_first_index

PREFIX = "AltEarthDrawbacks--"

# Marks the requirement that links a modifier to its mirror, so a run can find and
# remove the links of the previous one
LINK_MARK = "AltEarthDrawbacks"

# The letter ranges of the Crossover Companions tabs
LETTER_RANGES = [
  ("A", "B"),
  ("C", "D"),
  ("E", "G"),
  ("H", "H"),
  ("I", "L"),
  ("M", "M"),
  ("N", "P"),
  ("Q", "R"),
  ("S", "S"),
  ("T", "T"),
  ("U", "Z"),
]

ALL_ID = PREFIX + "All"
SETTING_PREFIX = PREFIX + "S--"

# Standard price -> (Easy, Hard), the scaling most existing drawbacks use
DIFFICULTY_SCALE = {
  5: (10, 5),
  10: (15, 5),
  15: (20, 10),
  20: (30, 10),
  25: (35, 15),
  30: (45, 15),
}
DIFFICULTIES = ("dstd", "deasy", "dhard")
TABS_ROW_ID = PREFIX + "Tabs"

_FRANCHISE_RE = re.compile(r"\(([^()]*)\)\s*$")


@dataclass
class DrawbacksResult:
  rows_removed: int
  rows_created: list[dict]
  objects_created: int
  # Franchises of setting drawbacks that have no Alternate Earth yet
  waiting: list[str]


def _gives_points(obj: dict) -> bool:
  for score in obj.get("scores", []):
    try:
      if int(score.get("value", 0)) < 0:
        return True
    except TypeError, ValueError:
      continue
  return False


def _requirement(**fields) -> dict:
  req = {
    "afterText": "",
    "beforeText": "Required:",
    "id": "",
    "operator": "",
    "orRequired": [{"req": ""}, {"req": ""}, {"req": ""}, {"req": ""}],
    "reqId": "",
    "reqId1": "",
    "reqId2": "",
    "reqId3": "",
    "reqPoints": 0,
    "required": True,
    "requireds": [],
    "showRequired": False,
    "type": "id",
  }
  req.update(fields)
  return req


def _incompatible(obj_id: str) -> dict:
  return _requirement(
    beforeText="Incompatible:",
    id=LINK_MARK,
    reqId=obj_id,
    required=False,
    showRequired=True,
  )


def _opened_by(button_id: str) -> dict:
  return _requirement(
    type="or",
    orRequired=[{"req": button_id}, {"req": ALL_ID}, {"req": ""}, {"req": ""}],
  )


def _unlink(obj: dict) -> None:
  obj["requireds"] = [
    req for req in obj.get("requireds", []) if req.get("id") != LINK_MARK
  ]


def _mirror(modifier: dict, mirrored: set[str]) -> dict:
  obj = copy.deepcopy(modifier)
  obj["id"] = PREFIX + modifier["id"]
  obj["isActive"] = False

  # A modifier that builds on another one accepts it from the Setting tab or as
  # a drawback (the viewer would name it twice, so the line is not shown)
  requireds = []
  for req in obj["requireds"]:
    rid = req.get("reqId", "")
    if req.get("type") == "id" and rid in mirrored:
      if req.get("required", True):
        req = _requirement(
          type="or",
          orRequired=[{"req": rid}, {"req": PREFIX + rid}, {"req": ""}, {"req": ""}],
        )
      else:
        requireds.append(copy.deepcopy(req))
        req = {**req, "reqId": PREFIX + rid}
    elif req.get("type") == "or" and req.get("required", True):
      items = [item for item in req.get("orRequired", []) if item.get("req")]
      extra = [{"req": PREFIX + i["req"]} for i in items if i["req"] in mirrored]
      if extra:
        req = {**req, "orRequired": items + extra}
    requireds.append(req)
  obj["requireds"] = requireds + [_incompatible(modifier["id"])]
  for addon in obj.get("addons", []):
    if addon.get("id"):
      addon["id"] = PREFIX + addon["id"]
  return obj


def _earth_ties(
  obj: dict, earths: dict, modifiers: dict, seen: frozenset = frozenset()
) -> set[str]:
  """The Alternate Earths a choice needs, also through the modifiers it needs."""
  ties = _required_ids(obj) & earths.keys()
  for req in obj.get("requireds", []):
    rid = req.get("reqId", "")
    needed = req.get("type") == "id" and req.get("required", True)
    if needed and rid in modifiers and rid not in seen:
      ties |= _earth_ties(modifiers[rid], earths, modifiers, seen | {rid})
  return ties


def _required_ids(obj: dict) -> set[str]:
  ids = set()
  for req in obj.get("requireds", []):
    if not req.get("required", True):
      continue
    ids.add(req.get("reqId", ""))
    ids.update(item.get("req", "") for item in req.get("orRequired", []))
  return ids - {""}


def _franchise(obj: dict, earth_titles: list[str]) -> str:
  match = _FRANCHISE_RE.search(obj.get("title", ""))
  name = match.group(1) if match else min(earth_titles)
  return re.sub(r"^the\s+", "", name.strip(), flags=re.IGNORECASE)


def _meta_requirement(meta_choice_ids: list[str]) -> dict:
  return _requirement(
    type="or",
    orRequired=[{"req": i} for i in meta_choice_ids]
    + [{"req": ""}] * max(0, 4 - len(meta_choice_ids)),
  )


def _sort_key(text: str) -> str:
  # "Pokémon" sorts with "Pokemon"
  decomposed = unicodedata.normalize("NFKD", text)
  return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def _name_key(text: str) -> str:
  """Match names that differ in case, accents, punctuation or a leading "The"."""
  key = re.sub(r"^the\s+", "", _sort_key(re.sub("['\u2019]", "", text)).strip())
  return re.sub(r"[^a-z0-9]+", " ", key).strip()


def _slug(text: str) -> str:
  return _name_key(text).replace(" ", "-")


def _earth_requirement(earth_ids: list[str]) -> dict:
  if len(earth_ids) == 1:
    return _requirement(reqId=earth_ids[0], showRequired=True)
  slots = [{"req": i} for i in earth_ids] + [{"req": ""}] * (4 - len(earth_ids))
  return _requirement(type="or", orRequired=slots, showRequired=True)


def _setting_drawback(
  template: dict, franchise: str, drawback: dict, earth_ids: list[str]
) -> dict:
  title = f"{drawback['title']} ({franchise})"
  standard = drawback.get("points")
  if standard not in DIFFICULTY_SCALE:
    raise ValueError(
      f"{title}: points must be one of {sorted(DIFFICULTY_SCALE)}, not {standard!r}"
    )
  if not str(drawback.get("text", "")).strip():
    raise ValueError(f"{title}: text is missing")
  easy, hard = DIFFICULTY_SCALE[standard]
  value = dict(zip(DIFFICULTIES, (standard, easy, hard)))

  obj = copy.deepcopy(template)
  obj.update(
    id=f"{SETTING_PREFIX}{_slug(franchise)}--{_slug(drawback['title'])}",
    title=title,
    text=drawback["text"].strip(),
    image="",
    imageIsUrl=False,
    imageLink="",
    addons=[],
    groups=[],
    isActive=False,
    requireds=[_earth_requirement(earth_ids)],
  )
  for score in obj["scores"]:
    difficulty = next(
      (
        req["reqId"]
        for req in score.get("requireds", [])
        if req.get("reqId") in DIFFICULTIES
      ),
      None,
    )
    if difficulty is None:
      raise ValueError("Every score of the score template needs a difficulty")
    score["value"] = str(-value[difficulty])
  return obj


def _range_index(franchise: str) -> int:
  letter = franchise[:1].upper()
  for index, (first, last) in enumerate(LETTER_RANGES):
    if first <= letter <= last:
      return index
  # Digits and other signs go first, like "07th Expansion"
  return 0


def _button(template: dict, button_id: str, title: str, text: str) -> dict:
  obj = copy.deepcopy(template)
  obj["id"] = button_id
  obj["title"] = title
  obj["text"] = text
  obj["isActive"] = False
  return obj


def generate_alt_earth_drawbacks(
  project: dict,
  *,
  source_title: str,
  target_row_id: str,
  earths_title: str,
  tabs_template_id: str,
  categories: dict,
  meta_choice_ids: list[str],
  settings: list[dict],
  score_template_id: str,
) -> DrawbacksResult:
  """Rebuild the Alternate Earth drawback rows.

  Drawbacks tied to an Alternate Earth go into tab rows after the target row.
  Those that work in any world go into an "(Alternate Earth)" row under the
  Drawbacks category they fit, shown only for settings with Alternate Earths.

  Args:
    project: The project dict, modified in place
    source_title: Title prefix of the modifier rows to mirror, e.g.
      "Alternate Earth Modifiers (Franchise)"
    target_row_id: The Alternate Earth Drawbacks row; its requirements, backpack
      group and look are used for the generated rows, which go after it. Its own
      choices move into the tab rows
    earths_title: Title prefix of the rows that hold the Alternate Earths, e.g.
      "Alternate Earths (Page"
    tabs_template_id: A row of tab buttons to copy the look of, e.g. the Crossover
      Companions row; its first button is the ALL button
    categories: Where the drawbacks for any world go: "default" names the
      category for drawbacks not listed, "categories" maps a category name to
      its "row" (the category row, whose requirements and look are copied),
      "after" (the row the new row goes after) and "drawbacks" (modifier ids)
    meta_choice_ids: Meta choices (settings with Alternate Earths) that show the
      category rows
    settings: Setting drawbacks by franchise: each entry has a "franchise", an
      optional list of Alternate Earth titles "earths" (the franchise if left
      out) and "drawbacks", each with a "title", "points" (Standard difficulty)
      and "text"
    score_template_id: A drawback whose scores, one per point type and
      difficulty, are copied onto the setting drawbacks
  """
  rows = project["rows"]
  target = find_first(rows, lambda r: r["id"] == target_row_id)
  if target is None:
    raise ValueError(f"Row {target_row_id!r} not found")
  tabs_template = find_first(rows, lambda r: r["id"] == tabs_template_id)
  if tabs_template is None or len(tabs_template["objects"]) < 2:
    raise ValueError(f"Row {tabs_template_id!r} not found or without tab buttons")
  score_template = next(
    (o for r in rows for o in r["objects"] if o["id"] == score_template_id), None
  )
  if score_template is None:
    raise ValueError(f"Choice {score_template_id!r} not found")

  # Drawbacks written by hand: those in the target row, and those a previous run
  # moved into the tab rows
  written = list(target["objects"])
  for row in rows:
    if row["id"].startswith(PREFIX):
      written += [obj for obj in row["objects"] if not obj["id"].startswith(PREFIX)]
  target["objects"] = []

  before = len(rows)
  rows[:] = [r for r in rows if not r["id"].startswith(PREFIX)]
  removed = before - len(rows)

  for row in rows:
    for obj in row["objects"]:
      _unlink(obj)

  modifiers = {
    obj["id"]: obj
    for row in rows
    if row["title"].startswith(source_title)
    for obj in row["objects"]
  }
  mirrored = {i for i, obj in modifiers.items() if _gives_points(obj)}
  mirrors = []
  for modifier_id, modifier in modifiers.items():
    if modifier_id not in mirrored:
      continue
    mirrors.append((modifier, _mirror(modifier, mirrored)))
    modifier["requireds"].append(_incompatible(PREFIX + modifier_id))

  earths = {
    obj["id"]: obj["title"]
    for row in rows
    if row["title"].startswith(earths_title)
    for obj in row["objects"]
  }

  earths_by_key = {}
  for earth_id, title in earths.items():
    if _name_key(title):
      earths_by_key.setdefault(_name_key(title), []).append(earth_id)

  # Setting drawbacks from the data files, with their franchise
  tied = []
  waiting = []
  seen = set()
  for entry in settings:
    franchise = entry["franchise"]
    names = entry.get("earths") or [franchise]
    earth_ids = sorted({i for n in names for i in earths_by_key.get(_name_key(n), [])})
    if not earth_ids:
      waiting.append(franchise)
      continue
    for drawback in entry.get("drawbacks") or []:
      obj = _setting_drawback(score_template, franchise, drawback, earth_ids)
      if obj["id"] in seen:
        raise ValueError(f"{obj['title']} is listed twice")
      seen.add(obj["id"])
      tied.append((franchise, obj))

  # Modifiers that work in any world from the Setting tab, but as drawbacks only
  # make sense in their own Alternate Earth
  own_setting = {}
  for modifier_id, titles in (categories.get("own_setting") or {}).items():
    ids = sorted({i for t in titles for i in earths_by_key.get(_name_key(t), [])})
    if modifier_id not in mirrored or not ids:
      raise ValueError(
        f"own_setting: {modifier_id!r} is no point-giving modifier, or none of "
        f"{titles} is an Alternate Earth"
      )
    own_setting[modifier_id] = ids

  general = []
  sources = [(obj, obj) for obj in written] + mirrors
  for source, obj in sources:
    if source["id"] in own_setting:
      obj["requireds"].insert(0, _earth_requirement(own_setting[source["id"]]))
    earth_ids = _earth_ties(obj, earths, modifiers) | _earth_ties(
      source, earths, modifiers
    )
    if not earth_ids:
      general.append(obj)
      continue
    tied.append((_franchise(obj, [earths[i] for i in earth_ids]), obj))

  by_range = [[] for _ in LETTER_RANGES]
  for franchise, obj in tied:
    by_range[_range_index(franchise)].append((_sort_key(franchise), franchise, obj))

  # Drawbacks for any world, by category
  category_of = {
    drawback_id: name
    for name, category in categories["categories"].items()
    for drawback_id in category.get("drawbacks") or []
  }
  by_category = {name: [] for name in categories["categories"]}
  for obj in general:
    source_id = obj["id"].removeprefix(PREFIX)
    by_category[category_of.get(source_id, categories["default"])].append(obj)

  category_rows = []
  for name, objects in by_category.items():
    if not objects:
      continue
    category = categories["categories"][name]
    base = find_first(rows, lambda r, i=category["row"]: r["id"] == i)
    if base is None:
      raise ValueError(f"Row {category['row']!r} of category {name!r} not found")
    row = copy.deepcopy(base)
    row["id"] = f"{PREFIX}{name}"
    row["title"] = f"{base['title']} (Alternate Earth)"
    row["titleText"] = (
      "Alternate Earth Modifiers that give points and work in any world you go "
      "to. You can take each of them here or in the Setting section, not both."
    )
    row["isEditModeOn"] = False
    row["requireds"].append(_meta_requirement(meta_choice_ids))
    row["objects"] = sorted(objects, key=lambda o: _sort_key(o["title"]))
    category_rows.append((category["after"], row))

  def tab_row(row_id: str, title: str, button_id: str, objects: list[dict]) -> dict:
    row = copy.deepcopy(target)
    row["id"] = row_id
    row["title"] = title
    row["titleText"] = ""
    row["isEditModeOn"] = False
    row["requireds"].append(_opened_by(button_id))
    row["objects"] = objects
    return row

  all_template, tab_template = tabs_template["objects"][:2]
  buttons = [
    _button(all_template, ALL_ID, "ALL", ""),
  ]
  created = []
  for (first, last), entries in zip(LETTER_RANGES, by_range):
    if not entries:
      continue
    label = first if first == last else f"{first} to {last}"
    button_id = f"{PREFIX}{first}to{last}"
    entries.sort(key=lambda e: (e[0], _sort_key(e[2]["title"])))
    # The franchises of the tab, like the Crossover Companions tabs list theirs
    franchises = {}
    for key, franchise, _ in entries:
      franchises.setdefault(key, franchise)
    text = " - ".join(franchises.values())
    buttons.append(_button(tab_template, button_id, label, text))
    created.append(
      tab_row(
        f"{button_id}Row",
        f"{label}: Alternate Earth Drawbacks",
        button_id,
        [obj for _, _, obj in entries],
      )
    )

  tabs = copy.deepcopy(tabs_template)
  tabs["id"] = TABS_ROW_ID
  tabs["title"] = "Alternate Earth Drawbacks by World"
  tabs["titleText"] = "Pick the letter your Alternate Earth's franchise starts with."
  tabs["requireds"] = copy.deepcopy(target["requireds"])
  tabs["resultGroupId"] = ""
  tabs["isEditModeOn"] = False
  tabs["objects"] = buttons
  created.insert(0, tabs)

  index = find_first_index(rows, lambda r: r["id"] == target_row_id)
  rows[index + 1 : index + 1] = created

  for after, row in category_rows:
    index = find_first_index(rows, lambda r, i=after: r["id"] == i)
    if index is None:
      raise ValueError(f"Row {after!r} to put {row['title']!r} after not found")
    rows.insert(index + 1, row)
    created.append(row)

  return DrawbacksResult(
    rows_removed=removed,
    rows_created=created,
    objects_created=len(general) + sum(len(e) for e in by_range),
    waiting=waiting,
  )
