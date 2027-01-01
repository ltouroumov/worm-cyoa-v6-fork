"""Alternate Earths: add the worlds of the data files and sort all worlds by type.

Alternate Earths written in data files (see `alt_earths/`) are added on every run:
a run removes the objects of the previous one and adds them again, so the data files
are the source and edits made to the generated objects in the editor are lost.

All Alternate Earths, those made in the editor included, are then sorted into one
row per category (Science Fiction, Fantasy & Magic, ...), alphabetically, with a
row of tabs that opens one category at a time. A category with more worlds than
fit a row gets more pages. The category of a world made in the editor comes from
the categories config, by object id; a world without one goes to the default
category until it is given one.
"""

import copy
import re
import unicodedata
from dataclasses import dataclass, field

from cyoa.ops.common import find_first_index
from cyoa.ops.layout import distribute_objects

PREFIX = "Earth--"
ROW_PREFIX = "AltEarthCat--"
TABS_ROW_ID = "AltEarthTabs"
ALL_ID = TABS_ROW_ID + "--All"

# Marks the requirement that opens a category row from its tab
TAB_MARK = "AltEarthTabs"

COSTS = {-60, -40, -30, -25, -20, -15, -10, -5, 0, 5, 10, 15, 20, 25, 30}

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


def _is_earth_row(row: dict, legacy_title: str) -> bool:
  return row["id"].startswith(ROW_PREFIX) or row.get("title", "").startswith(
    legacy_title
  )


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
  rows[:] = [r for r in rows if r["id"] != TABS_ROW_ID]
  earth_rows = [r for r in rows if _is_earth_row(r, legacy_title)]
  if not earth_rows:
    raise ValueError(f"No Alternate Earths rows ({legacy_title!r} or {ROW_PREFIX!r})")
  insert_at = find_first_index(rows, lambda r: r["id"] == earth_rows[0]["id"])
  row_template = copy.deepcopy(earth_rows[0])
  row_template["requireds"] = [
    r for r in row_template.get("requireds", []) if r.get("id") != TAB_MARK
  ]

  objects = [
    o for r in earth_rows for o in r["objects"] if not o["id"].startswith(PREFIX)
  ]
  template = next((o for o in objects if o["id"] == template_id), None)
  if template is None or not template.get("scores"):
    raise ValueError(f"Alternate Earth {template_id!r} not found or without a price")
  tabs_index = find_first_index(rows, lambda r: r["id"] == tabs_template_id)
  if tabs_index < 0 or len(rows[tabs_index]["objects"]) < 2:
    raise ValueError(f"Row {tabs_template_id!r} not found or without tab buttons")
  tabs_template = rows[tabs_index]

  ids = [c["id"] for c in categories]
  if default_category not in ids:
    raise ValueError(f"Default category {default_category!r} is not a category")
  by_category = {c: [] for c in ids}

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

  # Worlds of the data files
  existing = {name_key(o["title"]) for o in objects if o.get("title")}
  seen = set()
  duplicates = []
  created = 0
  with_image = 0
  for entry in entries:
    title = str(entry.get("title", "")).strip()
    if not title:
      raise ValueError(f"Alternate Earth without a title: {entry!r}")
    if name_key(title) in existing:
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
    created += 1
    with_image += obj["imageIsUrl"]

  # One row per category and page, in tab order; untitled objects go first
  all_template, tab_template = tabs_template["objects"][:2]
  new_rows = []
  buttons = []
  result_rows = []
  for category in categories:
    worlds = sorted(
      by_category[category["id"]], key=lambda o: (bool(o.get("title")), _title(o))
    )
    if not worlds:
      continue
    button_id = f"{TABS_ROW_ID}--{category['id']}"
    button = copy.deepcopy(tab_template)
    button.update(
      id=button_id,
      title=category["title"],
      text=category.get("text", ""),
      isActive=False,
    )
    buttons.append(button)
    pages = _even_pages(worlds, max_objects, row_template.get("objectWidth", ""))
    for number, page in enumerate(pages, 1):
      row = copy.deepcopy(row_template)
      suffix = f"-{number}" if number > 1 else ""
      title = f"Alternate Earths: {category['title']}"
      if len(pages) > 1:
        title += f" (Page {number})"
      row.update(
        id=f"{ROW_PREFIX}{category['id']}{suffix}",
        title=title,
        # A row shows its titleText under the title
        titleText=category.get("text", "") if number == 1 else "",
        text="",
        objects=page,
      )
      row["requireds"].append(
        _requirement(
          id=TAB_MARK,
          type="or",
          orRequired=[{"req": button_id}, {"req": ALL_ID}, {"req": ""}, {"req": ""}],
        )
      )
      new_rows.append(row)
      result_rows.append((row["id"], title, len(page)))

  all_button = copy.deepcopy(all_template)
  all_button.update(id=ALL_ID, isActive=False)
  tabs = copy.deepcopy(tabs_template)
  tabs.update(
    id=TABS_ROW_ID,
    title=tabs_title,
    titleText="Pick the kind of world you are looking for.",
    text="",
    objects=[all_button, *buttons],
    requireds=copy.deepcopy(row_template["requireds"]),
  )

  earth_ids = {r["id"] for r in earth_rows}
  rows[:] = [r for r in rows if r["id"] not in earth_ids]
  rows[insert_at:insert_at] = [tabs, *new_rows]
  return EarthsResult(
    created=created,
    with_image=with_image,
    duplicates=duplicates,
    rows=result_rows,
    uncategorized=uncategorized,
  )
