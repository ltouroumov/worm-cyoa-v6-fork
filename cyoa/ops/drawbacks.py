"""Build the Alternate Earth Drawbacks sections, sorted like the Crossover Companions.

The Drawbacks tab gets the franchise modifiers that give points, so players in an
Alternate Earth setting find them with the other drawbacks. Every mirror keeps the
requirements of its modifier (some only apply to their own Alternate Earth), and
the mirror and its modifier exclude each other so the points can't be taken twice.

The drawbacks are split like the Crossover Companions: a row of tabs opens either
the General drawbacks, which work in any world, or the drawbacks tied to the
worlds of one part of the alphabet. A drawback is tied to a world when it requires
one of the Alternate Earths; it is filed under its franchise, the last part of its
title in parentheses.

The rows are derived data: every run removes the rows and links of a previous run
and rebuilds them, so edits to the modifiers carry over and edits to the mirrors
are lost. Drawbacks written for the Alternate Earth Drawbacks row itself are kept:
they move into the tab rows, and a later run sorts them again.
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
GENERAL_ID = PREFIX + "General"
TABS_ROW_ID = PREFIX + "Tabs"

_FRANCHISE_RE = re.compile(r"\(([^()]*)\)\s*$")


@dataclass
class DrawbacksResult:
  rows_removed: int
  rows_created: list[dict]
  objects_created: int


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


def _mirror(modifier: dict) -> dict:
  obj = copy.deepcopy(modifier)
  obj["id"] = PREFIX + modifier["id"]
  obj["isActive"] = False
  obj["requireds"].append(_incompatible(modifier["id"]))
  for addon in obj.get("addons", []):
    if addon.get("id"):
      addon["id"] = PREFIX + addon["id"]
  return obj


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


def _sort_key(text: str) -> str:
  # "Pokémon" sorts with "Pokemon"
  decomposed = unicodedata.normalize("NFKD", text)
  return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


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
) -> DrawbacksResult:
  """Rebuild the Alternate Earth Drawbacks tab rows after the target row.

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
  """
  rows = project["rows"]
  target = find_first(rows, lambda r: r["id"] == target_row_id)
  if target is None:
    raise ValueError(f"Row {target_row_id!r} not found")
  tabs_template = find_first(rows, lambda r: r["id"] == tabs_template_id)
  if tabs_template is None or len(tabs_template["objects"]) < 2:
    raise ValueError(f"Row {tabs_template_id!r} not found or without tab buttons")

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

  mirrors = []
  for row in rows:
    if not row["title"].startswith(source_title):
      continue
    for modifier in row["objects"]:
      if _gives_points(modifier):
        mirrors.append(_mirror(modifier))
        modifier["requireds"].append(_incompatible(PREFIX + modifier["id"]))

  earths = {
    obj["id"]: obj["title"]
    for row in rows
    if row["title"].startswith(earths_title)
    for obj in row["objects"]
  }

  general = []
  by_range = [[] for _ in LETTER_RANGES]
  for obj in written + mirrors:
    earth_ids = _required_ids(obj) & earths.keys()
    if not earth_ids:
      general.append(obj)
      continue
    franchise = _franchise(obj, [earths[i] for i in earth_ids])
    by_range[_range_index(franchise)].append((_sort_key(franchise), franchise, obj))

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
    _button(tab_template, GENERAL_ID, "General", "Drawbacks for any world"),
  ]
  created = [
    tab_row(
      PREFIX + "GeneralRow",
      "General: Alternate Earth Drawbacks",
      GENERAL_ID,
      sorted(general, key=lambda o: _sort_key(o["title"])),
    )
  ]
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
  tabs["titleText"] = (
    "Pick General, or the letter your Alternate Earth's franchise starts with."
  )
  tabs["requireds"] = copy.deepcopy(target["requireds"])
  tabs["resultGroupId"] = ""
  tabs["isEditModeOn"] = False
  tabs["objects"] = buttons
  created.insert(0, tabs)

  index = find_first_index(rows, lambda r: r["id"] == target_row_id)
  rows[index + 1 : index + 1] = created

  return DrawbacksResult(
    rows_removed=removed,
    rows_created=created,
    objects_created=len(general) + sum(len(e) for e in by_range),
  )
