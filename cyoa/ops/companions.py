"""Crossover Companions: add the characters of the data files, sort all by type.

Companions written in data files (see `companions/`) are added on every run: a run
removes the objects of the previous one and adds them again, so the data files are
the source and edits made to the generated objects in the editor are lost.

All Crossover Companions, those made in the editor included, are then sorted by
the category of their franchise (the categories of the Alternate Earths) and by the
first letter of their franchise. The row of tabs of the Crossover Companions gets a
tab per category and a tab per letter range, so players can look by type or by
name. A companion can only be in one row, so there is a row per category and
letter range, opened by the tab of either: "Superheroes, A to B: Companions". Small
neighbouring ranges of a category share a row.

The category of a franchise is the one of the Alternate Earth with its name;
franchises named differently are listed in the categories config.
"""

import copy
import re
from dataclasses import dataclass, field

from cyoa.ops.common import find_first_index
from cyoa.ops.earths import (
  FRANCHISE_RE,
  _even_pages,
  _requirement,
  _slug,
  name_key,
)
from cyoa.ops.earths import ROW_PREFIX as EARTH_ROW_PREFIX

PREFIX = "Comp--"
ROW_PREFIX = "CompanionCat--"
BUTTON_PREFIX = "CompanionTabs--"
# Marks the requirement that opens a category row from its tab
TAB_MARK = "CompanionTabs"

# Title of a row of companions; the Alternate Earth identities find them by it
ROW_TITLE_RE = re.compile(r"^(.+): Companions$")
LETTERS_RE = re.compile(r"^([A-Z])(?:-([A-Z]))?$")

# Text fields of a companion, in order: (data key, label); a blank line follows
# the ones marked
FIELDS = [
  ("alias", "Alias", False),
  ("alignment", "Alignment", False),
  ("gender", "Gender", False),
  ("sex", "Sex", False),
  ("age", "Age", True),
  ("power", "Power", True),
  ("appearance", "Appearance", False),
  ("civilian_identity", "Civilian Identity", False),
  ("quality_of_life", "Quality of Life", False),
]


@dataclass
class CompanionsResult:
  created: int
  with_image: int
  # Titles of data entries skipped because the editor already has that companion
  duplicates: list[str]
  rows: list[tuple[str, str, int]] = field(default_factory=list)
  # Franchises of companions that have no category
  uncategorized: list[str] = field(default_factory=list)


@dataclass
class LetterRange:
  """Franchises starting with a letter from first to last, and their tab."""

  first: str
  last: str

  @property
  def id(self) -> str:
    # The ids of the letter tabs the Crossover Companions had before
    if self.first == self.last:
      return f"{self.first}Companions"
    return f"{self.first}to{self.last}Companions"

  @property
  def title(self) -> str:
    return self.first if self.first == self.last else f"{self.first} to {self.last}"


def letter_ranges(specs: list[str]) -> list[LetterRange]:
  """Parse ["A-B", "C", ...]: ranges in order that cover A to Z once."""
  ranges = []
  expected = "A"
  for spec in specs:
    match = LETTERS_RE.match(spec.strip())
    if match is None:
      raise ValueError(f"Letter range {spec!r} is not like 'A' or 'A-C'")
    first, last = match.group(1), match.group(2) or match.group(1)
    if first != expected or last < first:
      raise ValueError(f"Letter range {spec!r} should start at {expected!r}")
    ranges.append(LetterRange(first, last))
    expected = chr(ord(last) + 1)
  if expected != "[":
    raise ValueError("Letter ranges do not reach Z")
  return ranges


def _range_index(ranges: list[LetterRange], franchise_name: str) -> int:
  """Range of a franchise by its first letter; digits go with the first range."""
  key = name_key(franchise_name)
  letter = key[:1].upper()
  for index, letter_range in enumerate(ranges):
    if letter_range.first <= letter <= letter_range.last:
      return index
  return 0


def _span(ranges: list[LetterRange], indexes: list[int]) -> str:
  first, last = ranges[indexes[0]].first, ranges[indexes[-1]].last
  return first if first == last else f"{first} to {last}"


def franchise(title: str) -> str:
  match = FRANCHISE_RE.search(title)
  return match.group(1).strip() if match else ""


def _text(entry: dict) -> str:
  lines = []
  for key, label, blank_after in FIELDS:
    value = re.sub(r"\s+", " ", str(entry.get(key) or "")).strip()
    if value:
      lines.append(f"{label}: {value}")
    if blank_after and lines and lines[-1] != "":
      lines.append("")
  return "\n".join(lines).strip()


def _companion(
  template: dict, entry: dict, stored_images: dict[str, str], image_url: str
) -> dict:
  name = str(entry.get("name", "")).strip()
  source = str(entry.get("franchise", "")).strip()
  if not name or not source or "(" in name:
    raise ValueError(f"Companion without a name or franchise: {entry!r}")
  title = f"{name} ({source})"
  cost = entry.get("cost")
  if not isinstance(cost, int) or not 1 <= cost <= 60:
    raise ValueError(f"{title}: cost {cost!r} is not between 1 and 60")
  if not entry.get("power"):
    raise ValueError(f"{title}: no power")
  obj = copy.deepcopy(template)
  obj.update(
    id=f"{PREFIX}{_slug(source)}--{_slug(name)}",
    title=title,
    text=_text(entry),
    isActive=False,
    requireds=[],
    addons=[],
  )
  obj["scores"] = [copy.deepcopy(template["scores"][0])]
  obj["scores"][0]["value"] = str(cost)
  stored = stored_images.get(obj["id"])
  image = f"{image_url}/{stored}" if stored else entry.get("image")
  obj["image"] = image or ""
  obj["imageLink"] = image or ""
  obj["imageIsUrl"] = bool(image)
  return obj


def _earth_categories(rows: list) -> dict[str, str]:
  """Category per name_key of every Alternate Earth, from its category row."""
  categories = {}
  for row in rows:
    if not row["id"].startswith(EARTH_ROW_PREFIX):
      continue
    category = re.sub(r"-\d+$", "", row["id"].removeprefix(EARTH_ROW_PREFIX))
    for obj in row["objects"]:
      if obj.get("title"):
        categories[name_key(obj["title"])] = category
  return categories


def build_companions(
  project: dict,
  *,
  tabs_row_id: str,
  all_id: str,
  template_id: str,
  entries: list[dict],
  categories: list[dict],
  franchises: dict[str, str],
  default_category: str,
  stored_images: dict[str, str],
  image_url: str,
  letters: list[str],
  min_objects: int = 12,
  max_objects: int = 100,
) -> CompanionsResult:
  """Add the companions of the data files and sort all companions by category.

  Run after the Alternate Earths are sorted by category, whose rows give the
  category of each franchise.

  Args:
    project: The project dict, modified in place
    tabs_row_id: The row of tabs of the Crossover Companions; it keeps its id
    all_id: The ALL button of that row; it keeps its id
    template_id: A companion made in the editor to copy the look of
    entries: Data entries with name, franchise, cost, text fields and image URL
    categories: Categories in tab order, each with id, title and text
    franchises: Category id per name_key of a franchise named differently from
      its Alternate Earth
    default_category: Category of a franchise without one
    stored_images: File name of the image the build already stored, per object id
    image_url: Base URL of the stored images
    letters: Letter ranges of the letter tabs, in order: ["A-B", "C-D", ...]
    min_objects: Companions a row should have; smaller ranges of a category share
      a row
    max_objects: Companions per row before a row gets another page

  Returns:
    CompanionsResult

  Raises:
    ValueError: If rows or templates are missing, or an entry is invalid
  """
  ranges = letter_ranges(letters)
  rows = project["rows"]
  tabs_index = find_first_index(rows, lambda r: r["id"] == tabs_row_id)
  if tabs_index < 0:
    raise ValueError(f"Row {tabs_row_id!r} not found")
  tabs_row = rows[tabs_index]
  button_ids = {o["id"] for o in tabs_row["objects"]}
  all_button = next((o for o in tabs_row["objects"] if o["id"] == all_id), None)
  tab_button = next((o for o in tabs_row["objects"] if o["id"] != all_id), None)
  if all_button is None or tab_button is None:
    raise ValueError(f"Row {tabs_row_id!r} has no {all_id!r} or tab button")

  # The rows of companions: titled "...: Companions" and opened by a tab button
  def opened_by_tab(row):
    return any(
      o.get("req") in button_ids
      for req in row.get("requireds", [])
      for o in req.get("orRequired", [])
    )

  companion_rows = [
    r for r in rows if ROW_TITLE_RE.match(r.get("title", "")) and opened_by_tab(r)
  ]
  if not companion_rows:
    raise ValueError(f"No companion rows opened by the tabs of {tabs_row_id!r}")
  row_template = copy.deepcopy(companion_rows[0])
  row_template["requireds"] = [
    r
    for r in row_template.get("requireds", [])
    if not any(o.get("req") in button_ids for o in r.get("orRequired", []))
  ]

  objects = [
    o for r in companion_rows for o in r["objects"] if not o["id"].startswith(PREFIX)
  ]
  template = next((o for o in objects if o["id"] == template_id), None)
  if template is None or not template.get("scores"):
    raise ValueError(f"Companion {template_id!r} not found or without a price")

  ids = [c["id"] for c in categories]
  if default_category not in ids:
    raise ValueError(f"Default category {default_category!r} is not a category")
  earth_categories = _earth_categories(rows)
  by_category = {c: [] for c in ids}
  uncategorized = set()

  def category_of(title):
    key = name_key(franchise(title))
    category = franchises.get(key) or earth_categories.get(key)
    if category is None:
      uncategorized.add(franchise(title))
      return default_category
    if category not in by_category:
      raise ValueError(f"{title}: unknown category {category!r}")
    return category

  for obj in objects:
    by_category[category_of(obj.get("title", ""))].append(obj)

  existing = {name_key(o["title"]) for o in objects if o.get("title")}
  seen = set()
  duplicates = []
  created = 0
  with_image = 0
  for entry in entries:
    obj = _companion(template, entry, stored_images, image_url)
    if name_key(obj["title"]) in existing:
      duplicates.append(obj["title"])
      continue
    if obj["id"] in seen:
      raise ValueError(f"{obj['title']}: id {obj['id']} used twice")
    seen.add(obj["id"])
    by_category[category_of(obj["title"])].append(obj)
    created += 1
    with_image += obj["imageIsUrl"]

  # By franchise; a stable sort keeps the order within one franchise
  for companions in by_category.values():
    companions.sort(key=lambda o: name_key(franchise(o.get("title", ""))))

  # Cells of category and letter range; a cell smaller than min_objects takes in
  # the next range of its category, the last one joins the one before it
  cells = []
  for category in categories:
    by_range = {}
    for obj in by_category[category["id"]]:
      index = _range_index(ranges, franchise(obj.get("title", "")))
      by_range.setdefault(index, []).append(obj)
    own = []
    indexes, objs = [], []
    for index in sorted(by_range):
      indexes.append(index)
      objs.extend(by_range[index])
      if len(objs) >= min_objects:
        own.append((indexes, objs))
        indexes, objs = [], []
    if objs and own:
      own[-1] = (own[-1][0] + indexes, own[-1][1] + objs)
    elif objs:
      own.append((indexes, objs))
    cells.extend((category, i, o) for i, o in own)

  def existing_button(button_id):
    return next((o for o in tabs_row["objects"] if o["id"] == button_id), None)

  def button(button_id, title, text):
    obj = copy.deepcopy(existing_button(button_id) or tab_button)
    obj.update(id=button_id, title=title, text=text, isActive=False)
    return obj

  type_buttons = [
    button(f"{BUTTON_PREFIX}{c['id']}", c["title"], c.get("text", ""))
    for c in categories
    if by_category[c["id"]]
  ]
  letter_buttons = []
  for index, letter_range in enumerate(ranges):
    names = sorted(
      {
        franchise(o.get("title", ""))
        for c in categories
        for o in by_category[c["id"]]
        if _range_index(ranges, franchise(o.get("title", ""))) == index
      },
      key=name_key,
    )
    if names:
      text = names[0] if len(names) == 1 else f"{names[0]} - {names[-1]}"
      letter_buttons.append(button(letter_range.id, letter_range.title, text))

  width = row_template.get("objectWidth", "")
  category_rows = []
  result_rows = []
  for category, indexes, objs in cells:
    span = _span(ranges, indexes)
    pages = _even_pages(objs, max_objects, width)
    for number, page in enumerate(pages, 1):
      row = copy.deepcopy(row_template)
      suffix = f"-{number}" if number > 1 else ""
      paged = f" (Page {number})" if len(pages) > 1 else ""
      title = f"{category['title']}, {span}{paged}: Companions"
      first, last = ranges[indexes[0]].first, ranges[indexes[-1]].last
      row.update(
        id=f"{ROW_PREFIX}{category['id']}--{first}{last}{suffix}",
        title=title,
        titleText="",
        objects=page,
      )
      row.pop("text", None)
      openers = [f"{BUTTON_PREFIX}{category['id']}"]
      openers += [ranges[i].id for i in indexes] + [all_id]
      row["requireds"].append(
        _requirement(id=TAB_MARK, type="or", orRequired=[{"req": i} for i in openers])
      )
      category_rows.append(row)
      result_rows.append((row["id"], title, len(page)))

  # Keep everything of the tabs row but its buttons
  tabs_row["objects"] = [all_button, *type_buttons, *letter_buttons]

  old_ids = {r["id"] for r in companion_rows}
  rows[:] = [r for r in rows if r["id"] not in old_ids]
  insert_at = find_first_index(rows, lambda r: r["id"] == tabs_row_id) + 1
  rows[insert_at:insert_at] = category_rows
  return CompanionsResult(
    created=created,
    with_image=with_image,
    duplicates=duplicates,
    rows=result_rows,
    uncategorized=sorted(uncategorized),
  )
