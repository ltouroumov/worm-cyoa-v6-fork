"""Generate the Alternate Earth Identity rows from the Crossover Companions.

Character-Insert (and Reincarnation as a relative) lets the player pick who they
become. The Identity row only lists Worm characters, so for crossover and
alternate earth settings the crossover companions are mirrored as identities.

The rows are derived data: every run removes the rows of a previous run and
rebuilds them from the companion rows, so edits to the companions carry over and
edits to the generated rows are lost.
"""

import copy
import re
from dataclasses import dataclass

from cyoa.ops.common import find_first, find_first_index

ROW_PREFIX = "AltEarthIdentity"
OBJECT_PREFIX = "AltEarthIdentity--"

_COMPANION_TITLE_RE = re.compile(r"^(.+): Companions$")
_BUTTON_SUFFIX_RE = re.compile(r":\s*Companions$")

# Object fields that only make sense on the companion
_DROPPED_FIELDS = (
  "isSelectableMultiple",
  "isMultipleUseVariable",
  "multipleScoreId",
  "multipleUseVariable",
  "numMultipleTimesPluss",
  "numMultipleTimesMinus",
  "selectedThisManyTimesProp",
)


@dataclass
class IdentityResult:
  rows_removed: int
  rows_created: list[dict]
  objects_created: int


def _row(project: dict, row_id: str) -> dict:
  row = find_first(project["rows"], lambda r: r["id"] == row_id)
  if row is None:
    raise ValueError(f"Row {row_id!r} not found")
  return row


def _object(row: dict, obj_id: str) -> dict:
  obj = find_first(row["objects"], lambda o: o["id"] == obj_id)
  if obj is None:
    raise ValueError(f"Object {obj_id!r} not found in row {row['id']!r}")
  return obj


def _or_requirement(ids: list[str], *, required: bool = True) -> dict:
  return {
    "afterText": "",
    "beforeText": "Required:" if required else "Incompatible:",
    "id": "",
    "operator": "",
    "orNum": 1,
    "orRequired": [{"req": i} for i in ids],
    "reqId": "",
    "reqId1": "",
    "reqId2": "",
    "reqId3": "",
    "reqPoints": 0,
    "required": required,
    "requireds": [],
    "showRequired": False,
    "type": "or",
  }


def _referenced_ids(req: dict) -> set[str]:
  ids = {req.get(k, "") for k in ("reqId", "reqId1", "reqId2", "reqId3")}
  ids.update(o.get("req", "") for o in req.get("orRequired", []))
  return ids - {""}


def _remap_requirement(req: dict, mapping: dict[str, str]) -> dict:
  req = copy.deepcopy(req)
  for key in ("reqId", "reqId1", "reqId2", "reqId3"):
    req[key] = mapping.get(req.get(key, ""), req.get(key, ""))
  for item in req.get("orRequired", []):
    item["req"] = mapping.get(item["req"], item["req"])
  return req


def _identity_object(companion: dict, score_template: list[dict]) -> dict:
  obj = copy.deepcopy(companion)
  for field in _DROPPED_FIELDS:
    obj.pop(field, None)

  # The first score is the companion's base price, later ones are discounts
  # that depend on other companions
  price = companion["scores"][0]["value"] if companion["scores"] else "0"
  scores = copy.deepcopy(score_template)
  for score in scores:
    score["value"] = str(price)

  obj["id"] = OBJECT_PREFIX + companion["id"]
  obj["scores"] = scores
  obj["requireds"] = []
  obj["groups"] = []
  obj["addons"] = []
  obj["isActive"] = False
  return obj


def generate_alt_earth_identities(
  project: dict,
  *,
  source_row_id: str,
  identity_row_id: str,
  score_template_id: str,
  meta_choice_ids: list[str],
) -> IdentityResult:
  """Rebuild the Alternate Earth Identity rows after the Identity row.

  Args:
    project: The project dict, modified in place
    source_row_id: The Crossover Companions row, whose choices open the letter rows
    identity_row_id: The (Worm) Identity row; its visibility requirements are
      copied, except those that exclude choices, and the rows go after it
    score_template_id: An Identity choice whose scores, with their requirements,
      are copied onto every identity, with the companion's price
    meta_choice_ids: Meta choices (settings with alternate earths) that show
      the rows
  """
  rows = project["rows"]
  before = len(rows)
  rows[:] = [r for r in rows if not r["id"].startswith(ROW_PREFIX)]
  removed = before - len(rows)

  source_row = _row(project, source_row_id)
  identity_row = _row(project, identity_row_id)
  score_template = _object(identity_row, score_template_id)["scores"]

  # The Identity row is hidden for some settings with "incompatible" requirements,
  # the generated rows have their own setting requirement instead
  visibility = [
    copy.deepcopy(req) for req in identity_row["requireds"] if req.get("required", True)
  ]
  visibility.append(_or_requirement(meta_choice_ids))

  # Choices of the companion row open the letter rows
  button_ids = {obj["id"] for obj in source_row["objects"]}
  mapping = {bid: f"{ROW_PREFIX}--{bid}" for bid in button_ids}

  nav_row = copy.deepcopy(source_row)
  nav_row["id"] = ROW_PREFIX
  nav_row["title"] = "Alternate Earth Identity"
  nav_row["titleText"] = (
    "You've chosen to character-insert into someone from one of the Alternate "
    "Earths. Who will it be? Pick the section of the setting they come from.\n\n"
    "If you chose Reincarnation as your Incarnation method, this is where you pick "
    "the character you are related to if you are their twin, sibling or family "
    "member.\n\n"
    "The cost of each character is the same as their cost as a Crossover Companion."
  )
  nav_row["requireds"] = copy.deepcopy(visibility)
  nav_row["resultGroupId"] = ""
  nav_row["isEditModeOn"] = False
  for obj in nav_row["objects"]:
    obj["id"] = mapping[obj["id"]]
    obj["title"] = _BUTTON_SUFFIX_RE.sub("", obj["title"])
    obj["isActive"] = False

  created = [nav_row]
  objects_created = 0
  for row in rows:
    match = _COMPANION_TITLE_RE.match(row["title"])
    if match is None:
      continue

    # Keep only the requirements on the companion row's choices, remapped
    openers = [
      _remap_requirement(req, mapping)
      for req in row["requireds"]
      if _referenced_ids(req) and _referenced_ids(req) <= button_ids
    ]
    if not openers:
      continue

    new_row = copy.deepcopy(row)
    new_row["id"] = f"{ROW_PREFIX}--{row['id']}"
    new_row["title"] = f"{match.group(1)}: Alternate Earth Identity"
    new_row["titleText"] = ""
    new_row["requireds"] = copy.deepcopy(visibility) + openers
    new_row["allowedChoices"] = 1
    new_row["resultGroupId"] = identity_row.get("resultGroupId", "")
    new_row["isEditModeOn"] = False
    new_row["objects"] = [
      _identity_object(obj, score_template) for obj in row["objects"]
    ]
    objects_created += len(new_row["objects"])
    created.append(new_row)

  index = find_first_index(rows, lambda r: r["id"] == identity_row_id)
  rows[index + 1 : index + 1] = created

  return IdentityResult(
    rows_removed=removed, rows_created=created, objects_created=objects_created
  )
