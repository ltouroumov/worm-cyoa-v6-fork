"""Alternate Earths: add the worlds of the data files and sort all worlds by type.

Alternate Earths written in data files (see `alt_earths/`) are added on every run,
with their starting locations: a run removes the objects of the previous one and adds
them again, so the data files are the source and edits made to the generated objects
in the editor are lost.

All Alternate Earths, those made in the editor included, are then sorted into one
row per category (Science Fiction, Fantasy & Magic, ...), alphabetically, with a
row of tabs that opens one category at a time. A category with more worlds than
fit a row gets more pages. The category of a world made in the editor comes from
the categories config, by object id; a world without one goes to the default
category until it is given one.

The Alternate Earth Locations are sorted the same way, each under the category of
the world it requires, grouped by franchise.
"""

import copy
import re
import unicodedata
from dataclasses import dataclass, field

from cyoa.ops.common import find_first_index
from cyoa.ops.layout import distribute_objects
from cyoa.sort import franchise_of

PREFIX = "Earth--"
ROW_PREFIX = "AltEarthCat--"
TABS_ROW_ID = "AltEarthTabs"
ALL_ID = TABS_ROW_ID + "--All"

# Marks the requirement that opens a category row from its tab
TAB_MARK = "AltEarthTabs"

LOC_PREFIX = "EarthLoc--"
LOC_ROW_PREFIX = "AltEarthLocCat--"
LOC_TABS_ROW_ID = "AltEarthLocTabs"
LOC_TAB_MARK = "AltEarthLocTabs"

COSTS = {-60, -40, -30, -25, -20, -15, -10, -5, 0, 5, 10, 15, 20, 25, 30}
LOCATION_COSTS = {-40, -30, -25, -20, -15, -10, -5, 0, 3, 5, 10, 15}

# Text sections of an Alternate Earth, in order: (data key, label)
SECTIONS = [
  ("origin_of_powers", "Origin of Powers"),
  ("major_threats", "Major Threats"),
  ("major_powers", "Major Powers"),
  ("super_abilities", "Super Abilities"),
  ("note", "Note"),
]


@dataclass
class EarthsResult:
  created: int
  with_image: int
  # Titles of data entries skipped because the editor already has that world
  duplicates: list[str]
  # (row id, row title, number of worlds)
  rows: list[tuple[str, str, int]] = field(default_factory=list)
  # Titles of worlds made in the editor without a category
  uncategorized: list[str] = field(default_factory=list)
  # Category id per world id, every world included
  world_category: dict[str, str] = field(default_factory=dict)
  # World id per name_key of its title, every world included
  world_ids: dict[str, str] = field(default_factory=dict)


@dataclass
class LocationsResult:
  created: int
  # Titles of data locations skipped because the editor already has that location
  duplicates: list[str]
  rows: list[tuple[str, str, int]] = field(default_factory=list)
  # Titles of locations made in the editor whose world has no category
  uncategorized: list[str] = field(default_factory=list)


def name_key(title: str) -> str:
  """Compare titles ignoring accents, case, apostrophes and a leading "the"."""
  text = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
  text = re.sub(r"['’]", "", text.lower())
  text = re.sub(r"[^a-z0-9]+", " ", text).strip()
  return re.sub(r"^the ", "", text)


def _slug(text: str) -> str:
  return "".join(word.capitalize() for word in name_key(text).split())


def _text(entry: dict) -> str:
  parts = [
    f"{label}: {str(entry[key]).strip()}" for key, label in SECTIONS if entry.get(key)
  ]
  return "\n\n".join(parts)


def _title(obj: dict) -> str:
  return obj.get("title", "").lower()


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


def _is_category_row(row: dict, row_prefix: str, legacy_title: str) -> bool:
  return row["id"].startswith(row_prefix) or row.get("title", "").startswith(
    legacy_title
  )


def _required_ids(obj: dict) -> list[str]:
  """Ids an object requires, in order: of id requirements and or requirements."""
  ids = []
  for req in obj.get("requireds", []):
    if not req.get("required", True):
      continue
    if req.get("type") == "id" and req.get("reqId"):
      ids.append(req["reqId"])
    elif req.get("type") == "or":
      ids.extend(o["req"] for o in req.get("orRequired", []) if o.get("req"))
  return ids


def _world(template: dict, entry: dict, stored_images: dict[str, str], image_url: str):
  title = entry["title"]
  if entry.get("cost") not in COSTS:
    raise ValueError(f"{title}: cost {entry.get('cost')!r} not in {sorted(COSTS)}")
  text = _text(entry)
  if not text:
    raise ValueError(f"{title}: no text")
  obj = copy.deepcopy(template)
  obj.update(
    id=PREFIX + _slug(title), title=title, text=text, isActive=False, requireds=[]
  )
  obj["scores"] = [copy.deepcopy(template["scores"][0])]
  obj["scores"][0]["value"] = str(entry["cost"])
  stored = stored_images.get(obj["id"])
  image = f"{image_url}/{stored}" if stored else entry.get("image")
  obj["image"] = image or ""
  obj["imageLink"] = image or ""
  obj["imageIsUrl"] = bool(image)
  return obj


def _location(template: dict, entry: dict, world_id: str, franchise: str) -> dict:
  name = str(entry.get("name", "")).strip()
  if not name or "(" in name:
    raise ValueError(f"{franchise}: location name {name!r} empty or with parentheses")
  if entry.get("cost") not in LOCATION_COSTS:
    raise ValueError(
      f"{name} ({franchise}): cost {entry.get('cost')!r} not in "
      f"{sorted(LOCATION_COSTS)}"
    )
  text = re.sub(r"\s+", " ", str(entry.get("text", ""))).strip()
  if not text:
    raise ValueError(f"{name} ({franchise}): no text")
  obj = copy.deepcopy(template)
  obj.update(
    id=f"{LOC_PREFIX}{world_id.removeprefix(PREFIX)}--{_slug(name)}",
    title=f"{name} ({franchise})",
    text=text,
    isActive=False,
    image="",
    imageLink="",
    imageIsUrl=False,
  )
  obj["scores"] = [copy.deepcopy(template["scores"][0])]
  obj["scores"][0]["value"] = str(entry["cost"])
  requirement = next(r for r in template["requireds"] if r.get("type") == "id")
  obj["requireds"] = [{**copy.deepcopy(requirement), "reqId": world_id}]
  return obj


def _even_pages(worlds: list, max_objects: int, width: str) -> list[list]:
  """Split worlds into as few pages as fit, of about the same size.

  A plain split fills every page but the last, which can leave a page of three.
  """
  fewest = len(distribute_objects(worlds, max_objects, width))
  for limit in range(-(-len(worlds) // fewest), max_objects + 1):
    pages = distribute_objects(worlds, limit, width)
    if len(pages) == fewest:
      return pages
  return distribute_objects(worlds, max_objects, width)


@dataclass
class _Tabs:
  """How the category rows and their row of tabs look and are named."""

  row_template: dict
  tabs_template: dict
  row_prefix: str
  tabs_row_id: str
  tab_mark: str
  title: str
  tabs_title: str
  tabs_text: str


def _category_rows(
  by_category: dict[str, list],
  categories: list[dict],
  tabs: _Tabs,
  max_objects: int,
) -> tuple[list[dict], list[tuple[str, str, int]]]:
  """Rows of tabs and of categories for objects already sorted by category.

  Returns the rows, the tabs row first, and (row id, title, objects) per category row.
  """
  all_id = f"{tabs.tabs_row_id}--All"
  all_template, tab_template = tabs.tabs_template["objects"][:2]
  new_rows = []
  buttons = []
  result_rows = []
  for category in categories:
    objects = by_category[category["id"]]
    if not objects:
      continue
    button_id = f"{tabs.tabs_row_id}--{category['id']}"
    button = copy.deepcopy(tab_template)
    button.update(
      id=button_id,
      title=category["title"],
      text=category.get("text", ""),
      isActive=False,
    )
    buttons.append(button)
    width = tabs.row_template.get("objectWidth", "")
    pages = _even_pages(objects, max_objects, width)
    for number, page in enumerate(pages, 1):
      row = copy.deepcopy(tabs.row_template)
      suffix = f"-{number}" if number > 1 else ""
      title = f"{tabs.title}: {category['title']}"
      if len(pages) > 1:
        title += f" (Page {number})"
      row.update(
        id=f"{tabs.row_prefix}{category['id']}{suffix}",
        title=title,
        # A row shows its titleText under the title
        titleText=category.get("text", "") if number == 1 else "",
        text="",
        objects=page,
      )
      row["requireds"].append(
        _requirement(
          id=tabs.tab_mark,
          type="or",
          orRequired=[{"req": button_id}, {"req": all_id}, {"req": ""}, {"req": ""}],
        )
      )
      new_rows.append(row)
      result_rows.append((row["id"], title, len(page)))

  all_button = copy.deepcopy(all_template)
  all_button.update(id=all_id, isActive=False)
  tabs_row = copy.deepcopy(tabs.tabs_template)
  tabs_row.update(
    id=tabs.tabs_row_id,
    title=tabs.tabs_title,
    titleText=tabs.tabs_text,
    text="",
    objects=[all_button, *buttons],
    requireds=copy.deepcopy(tabs.row_template["requireds"]),
  )
  return [tabs_row, *new_rows], result_rows


def _take_rows(rows: list, row_prefix: str, legacy_title: str, tabs_row_id: str):
  """Remove the tabs row and return the category rows, their position and template.

  The template is the first category row without its tab requirement.
  """
  rows[:] = [r for r in rows if r["id"] != tabs_row_id]
  found = [r for r in rows if _is_category_row(r, row_prefix, legacy_title)]
  if not found:
    raise ValueError(f"No rows titled {legacy_title!r} or with id {row_prefix!r}")
  insert_at = find_first_index(rows, lambda r: r["id"] == found[0]["id"])
  template = copy.deepcopy(found[0])
  template["requireds"] = [
    r for r in template.get("requireds", []) if r.get("id") != tabs_row_id
  ]
  ids = {r["id"] for r in found}
  rows[:] = [r for r in rows if r["id"] not in ids]
  return found, insert_at, template


def build_alt_earths(
  project: dict,
  *,
  legacy_title: str,
  template_id: str,
  entries: list[dict],
  categories: list[dict],
  assigned: dict[str, str],
  default_category: str,
  tabs_template_id: str,
  tabs_title: str,
  stored_images: dict[str, str],
  image_url: str,
  max_objects: int = 100,
) -> EarthsResult:
  """Add the worlds of the data files and sort all Alternate Earths by category.

  Args:
    project: The project dict, modified in place
    legacy_title: Title prefix of Alternate Earths rows not yet sorted by category,
      e.g. "Alternate Earths (Page"
    template_id: An Alternate Earth made in the editor to copy the look of
    entries: Data entries with title, category, cost, text sections and image URL
    categories: Categories in tab order, each with id, title and text
    assigned: Category id per object id of the worlds made in the editor
    default_category: Category of a world without one
    tabs_template_id: A row of tab buttons to copy the look of (its first two
      objects are the ALL and a tab button)
    tabs_title: Title of the tabs row
    stored_images: File name of the image the build already stored, per object id
    image_url: Base URL of the stored images
    max_objects: Worlds per row before a category gets another page

  Returns:
    EarthsResult

  Raises:
    ValueError: If rows or templates are missing, or an entry is invalid
  """
  rows = project["rows"]
  earth_rows, insert_at, row_template = _take_rows(
    rows, ROW_PREFIX, legacy_title, TABS_ROW_ID
  )

  objects = [
    o for r in earth_rows for o in r["objects"] if not o["id"].startswith(PREFIX)
  ]
  template = next((o for o in objects if o["id"] == template_id), None)
  if template is None or not template.get("scores"):
    raise ValueError(f"Alternate Earth {template_id!r} not found or without a price")
  tabs_index = find_first_index(rows, lambda r: r["id"] == tabs_template_id)
  if tabs_index < 0 or len(rows[tabs_index]["objects"]) < 2:
    raise ValueError(f"Row {tabs_template_id!r} not found or without tab buttons")

  ids = [c["id"] for c in categories]
  if default_category not in ids:
    raise ValueError(f"Default category {default_category!r} is not a category")
  by_category = {c: [] for c in ids}
  world_category = {}
  world_ids = {}

  # Worlds made in the editor; untitled ones (dividers) go with the default
  uncategorized = []
  for obj in objects:
    category = assigned.get(obj["id"])
    if category is None:
      category = default_category
      if obj.get("title"):
        uncategorized.append(obj["title"])
    elif category not in by_category:
      raise ValueError(f"{obj['title']}: unknown category {category!r}")
    by_category[category].append(obj)
    world_category[obj["id"]] = category
    if obj.get("title"):
      world_ids.setdefault(name_key(obj["title"]), obj["id"])

  # Worlds of the data files
  seen = set()
  duplicates = []
  created = 0
  with_image = 0
  for entry in entries:
    title = str(entry.get("title", "")).strip()
    if not title:
      raise ValueError(f"Alternate Earth without a title: {entry!r}")
    if name_key(title) in world_ids:
      duplicates.append(title)
      continue
    category = entry.get("category")
    if category not in by_category:
      raise ValueError(f"{title}: unknown category {category!r}")
    obj = _world(template, {**entry, "title": title}, stored_images, image_url)
    if obj["id"] in seen:
      raise ValueError(f"{title}: id {obj['id']} used twice")
    seen.add(obj["id"])
    by_category[category].append(obj)
    world_category[obj["id"]] = category
    world_ids[name_key(title)] = obj["id"]
    created += 1
    with_image += obj["imageIsUrl"]

  # Untitled objects go first, then by title
  for worlds in by_category.values():
    worlds.sort(key=lambda o: (bool(o.get("title")), _title(o)))
  tabs = _Tabs(
    row_template=row_template,
    tabs_template=rows[tabs_index],
    row_prefix=ROW_PREFIX,
    tabs_row_id=TABS_ROW_ID,
    tab_mark=TAB_MARK,
    title="Alternate Earths",
    tabs_title=tabs_title,
    tabs_text="Pick the kind of world you are looking for.",
  )
  new_rows, result_rows = _category_rows(by_category, categories, tabs, max_objects)
  rows[insert_at:insert_at] = new_rows
  return EarthsResult(
    created=created,
    with_image=with_image,
    duplicates=duplicates,
    rows=result_rows,
    uncategorized=uncategorized,
    world_category=world_category,
    world_ids=world_ids,
  )


def build_alt_earth_locations(
  project: dict,
  *,
  earths: EarthsResult,
  legacy_title: str,
  template_id: str,
  entries: list[dict],
  categories: list[dict],
  assigned: dict[str, str],
  default_category: str,
  tabs_template_id: str,
  tabs_title: str,
  max_objects: int = 100,
) -> LocationsResult:
  """Add the locations of the data files and sort all Alternate Earth Locations.

  Every location goes under the category of the world it requires, grouped by
  franchise. Run after build_alt_earths, whose result gives the worlds.

  Args:
    project: The project dict, modified in place
    earths: The result of build_alt_earths
    legacy_title: Title prefix of location rows not yet sorted by category,
      e.g. "Alternate Earth Locations (Page"
    template_id: A location made in the editor, requiring its world, to copy
    entries: Data entries of worlds, with title and a list of locations, each
      with name, cost and text
    categories: Categories in tab order, each with id, title and text
    assigned: Category id per object id, for locations of worlds that are no
      Alternate Earth (the Original Settings)
    default_category: Category of a location whose world has none
    tabs_template_id: A row of tab buttons to copy the look of
    tabs_title: Title of the tabs row
    max_objects: Locations per row before a category gets another page

  Returns:
    LocationsResult

  Raises:
    ValueError: If rows or templates are missing, or an entry is invalid
  """
  rows = project["rows"]
  location_rows, insert_at, row_template = _take_rows(
    rows, LOC_ROW_PREFIX, legacy_title, LOC_TABS_ROW_ID
  )
  objects = [
    o for r in location_rows for o in r["objects"] if not o["id"].startswith(LOC_PREFIX)
  ]
  template = next((o for o in objects if o["id"] == template_id), None)
  if (
    template is None
    or not template.get("scores")
    or not any(r.get("type") == "id" for r in template.get("requireds", []))
  ):
    raise ValueError(
      f"Location {template_id!r} not found, without a price or a world requirement"
    )
  tabs_index = find_first_index(rows, lambda r: r["id"] == tabs_template_id)
  if tabs_index < 0 or len(rows[tabs_index]["objects"]) < 2:
    raise ValueError(f"Row {tabs_template_id!r} not found or without tab buttons")

  by_category = {c["id"]: [] for c in categories}
  world_category = {**assigned, **earths.world_category}
  uncategorized = []
  for obj in objects:
    category = next(
      (world_category[i] for i in _required_ids(obj) if i in world_category), None
    )
    if category not in by_category and category is not None:
      raise ValueError(f"{obj['title']}: unknown category {category!r}")
    if category is None:
      category = default_category
      if obj.get("title"):
        uncategorized.append(obj["title"])
    by_category[category].append(obj)

  existing = {name_key(o["title"]) for o in objects if o.get("title")}
  seen = set()
  duplicates = []
  created = 0
  for entry in entries:
    franchise = str(entry.get("title", "")).strip()
    world_id = earths.world_ids.get(name_key(franchise))
    if world_id is None:
      raise ValueError(f"{franchise}: locations of a world that does not exist")
    for location in entry.get("locations") or []:
      obj = _location(template, location, world_id, franchise)
      if name_key(obj["title"]) in existing:
        duplicates.append(obj["title"])
        continue
      if obj["id"] in seen:
        raise ValueError(f"{obj['title']}: id {obj['id']} used twice")
      seen.add(obj["id"])
      by_category[earths.world_category[world_id]].append(obj)
      created += 1

  # By franchise; a stable sort keeps the order within one franchise
  for locations in by_category.values():
    locations.sort(key=lambda o: franchise_of(o.get("title", "")))
  tabs = _Tabs(
    row_template=row_template,
    tabs_template=rows[tabs_index],
    row_prefix=LOC_ROW_PREFIX,
    tabs_row_id=LOC_TABS_ROW_ID,
    tab_mark=LOC_TAB_MARK,
    title="Alternate Earth Locations",
    tabs_title=tabs_title,
    tabs_text="Pick the kind of world you are going to.",
  )
  new_rows, result_rows = _category_rows(by_category, categories, tabs, max_objects)
  rows[insert_at:insert_at] = new_rows
  return LocationsResult(
    created=created,
    duplicates=duplicates,
    rows=result_rows,
    uncategorized=uncategorized,
  )
