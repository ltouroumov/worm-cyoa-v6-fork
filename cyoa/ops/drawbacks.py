"""Mirror the point-giving Alternate Earth Modifiers as Alternate Earth Drawbacks.

The Drawbacks tab gets the franchise modifiers that give points, so players in an
Alternate Earth setting find them with the other drawbacks. Every mirror keeps the
requirements of its modifier (some only apply to their own Alternate Earth), and
the mirror and its modifier exclude each other so the points can't be taken twice.

The rows are derived data: every run removes the rows and links of a previous run
and rebuilds them, so edits to the modifiers carry over and edits to the generated
rows are lost.
"""

import copy
from dataclasses import dataclass

from cyoa.ops.common import find_first, find_first_index

PREFIX = "AltEarthDrawbacks--"

# Marks the requirement that links a modifier to its mirror, so a run can find and
# remove the links of the previous one
LINK_MARK = "AltEarthDrawbacks"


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


def _incompatible(obj_id: str) -> dict:
  return {
    "afterText": "",
    "beforeText": "Incompatible:",
    "id": LINK_MARK,
    "operator": "",
    "orRequired": [{"req": ""}, {"req": ""}, {"req": ""}, {"req": ""}],
    "reqId": obj_id,
    "reqId1": "",
    "reqId2": "",
    "reqId3": "",
    "reqPoints": 0,
    "required": False,
    "requireds": [],
    "showRequired": True,
    "type": "id",
  }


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


def generate_alt_earth_drawbacks(
  project: dict, *, source_title: str, target_row_id: str
) -> DrawbacksResult:
  """Rebuild the Alternate Earth Drawbacks rows after the target row.

  Args:
    project: The project dict, modified in place
    source_title: Title prefix of the modifier rows to mirror, e.g.
      "Alternate Earth Modifiers (Franchise)"
    target_row_id: The Alternate Earth Drawbacks row; its requirements, backpack
      group and look are used for the generated rows, which go after it
  """
  rows = project["rows"]
  before = len(rows)
  rows[:] = [r for r in rows if not r["id"].startswith(PREFIX)]
  removed = before - len(rows)

  for row in rows:
    for obj in row["objects"]:
      _unlink(obj)

  target = find_first(rows, lambda r: r["id"] == target_row_id)
  if target is None:
    raise ValueError(f"Row {target_row_id!r} not found")

  created = []
  objects_created = 0
  for row in rows:
    if not row["title"].startswith(source_title):
      continue

    modifiers = [obj for obj in row["objects"] if _gives_points(obj)]
    if not modifiers:
      continue

    new_row = copy.deepcopy(target)
    new_row["id"] = PREFIX + row["id"]
    # "Alternate Earth Modifiers (Franchise) (Page 1)" keeps its "(Franchise)
    # (Page 1)" part
    new_row["title"] = target["title"] + row["title"][len(source_title) :]
    new_row["titleText"] = ""
    new_row["isEditModeOn"] = False
    new_row["objects"] = [_mirror(obj) for obj in modifiers]
    for obj in modifiers:
      obj["requireds"].append(_incompatible(PREFIX + obj["id"]))

    objects_created += len(new_row["objects"])
    created.append(new_row)

  index = find_first_index(rows, lambda r: r["id"] == target_row_id)
  rows[index + 1 : index + 1] = created

  return DrawbacksResult(
    rows_removed=removed, rows_created=created, objects_created=objects_created
  )
