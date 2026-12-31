import random
import re
import string
from cyoa.ops.common import find_first, is_empty
from cyoa.sort import franchise_of
from cyoa.tools.lib import console
from cyoa.tools.patch import PatchBase, patch, PatchContext


class FixActiveFlags(PatchBase):
  @patch(target="object.score")
  def patch_points(self, score):
    if "isActive" in score:
      del score["isActive"]


class FixScoreLabels(PatchBase):
  @patch(target="object.score")
  def patch_points(self, score, obj, context: PatchContext):
    point_type = context.point_types.get(score["id"], None)
    if not point_type:
      console.log(f"Object {obj['id']} missing score_id: {score}")
      suffix = score["afterText"]
      point_type = find_first(
        context.point_types.values(), lambda pt: pt["afterText"] == suffix
      )

    if point_type:
      score["id"] = point_type["id"]
      if len(point_type["afterText"]) > 0:
        score["afterText"] = point_type["afterText"]

      if int(score["value"]) < 0:
        score["beforeText"] = "Gain:"
      elif int(score["value"]) > 0:
        score["beforeText"] = "Cost:"
    else:
      console.log(f"Object {obj['id']} has malformed score: {score}")


class FixConditionLabels(PatchBase):
  @patch(target="object.condition")
  def patch_points(self, cond, obj, context: PatchContext):
    if cond["type"] == "id" and cond["showRequired"]:
      if cond["required"]:
        cond["beforeText"] = "Required:"
      else:
        cond["beforeText"] = "Incompatible:"


class FixAddonConditionLabels(PatchBase):
  """Normalize the prefix and suffix of addon requirements.

  The editor cannot change them on addons and fills in default text.
  """

  @patch(target="object.addon.condition")
  def patch_labels(self, cond):
    if cond["type"] in ("id", "or"):
      cond["beforeText"] = "Required:" if cond["required"] else "Incompatible:"
      cond["afterText"] = ""


class FixMultiSelectCounters(PatchBase):
  """
  {
      "isMultipleUseVariable": true,
      "isSelectableMultiple": true,
      "multipleUseVariable": 0,
      "numMultipleTimesMinus": "0",
      "numMultipleTimesPluss": "3",
  }
  """

  @patch(target="object")
  def patch_counter(self, obj):
    if obj.get("isSelectableMultiple", False) and obj.get(
      "isMultipleUseVariable", False
    ):
      obj["multipleUseVariable"] = 0


class FixIsNotSelectableFlag(PatchBase):
  @patch(target="object")
  def patch_flags(self, obj):
    if "isNotSelectable" in obj and obj["isNotSelectable"] is False:
      del obj["isNotSelectable"]

  @patch(target="object.score")
  def patch_points(self, score):
    if "isActive" in score and score["isActive"] is False:
      del score["isActive"]


class ClearEditingFlag(PatchBase):
  @patch(target="row")
  def patch_row(self, row):
    if row.get("isEditModeOn", False):
      row["isEditModeOn"] = False


class FixImageLinks(PatchBase):
  def _patch_image(self, data):
    img_is_url = data.get("imageIsUrl", False)
    img_data: str | None = data.get("image", None)
    img_url: str | None = data.get("imageLink", None)

    # Remove the URL properties if the image is empty
    if is_empty(img_data):
      data["image"] = ""
      data["imageIsUrl"] = False
      data["imageLink"] = ""
    # Correct imageIsUrl=false but image contains an URL
    elif img_is_url is False and img_data.startswith("http"):
      data["image"] = img_data
      data["imageLink"] = img_data
      data["imageIsUrl"] = True
    # Correct imageIsUrl=true but image contains data
    elif img_is_url is True and img_data.startswith("data"):
      data["image"] = img_data
      del data["imageIsUrl"]
      del data["imageLink"]
    # Correct missing imageLink value
    elif img_is_url is True and is_empty(img_url):
      data["image"] = img_data
      data["imageIsUrl"] = True
      data["imageLink"] = img_data
    # Remove the URL properties if the image URL is empty
    # Keep the image data as-is
    elif is_empty(img_url):
      data["image"] = img_data
      data["imageIsUrl"] = False
      data["imageLink"] = ""

  @patch(target="row")
  def patch_row(self, row):
    self._patch_image(row)

  @patch(target="object")
  def patch_obj(self, obj):
    self._patch_image(obj)


def has_whitespace(data):
  return re.search(r"^\s+", data) or re.search(r"\s+$", data)


# Characters that render as nothing: soft hyphen, zero-width space, word joiner,
# BOM and bidirectional marks. Zero-width (non-)joiners and variation selectors are
# left alone, emoji and some scripts need them.
_INVISIBLE_RE = re.compile(
  "[\u00ad\u200b\u200e\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]"
)

# No-break and fixed-width spaces. The ideographic space (U+3000) is left alone,
# it is a deliberate full-width character in CJK titles.
_ODD_SPACE_RE = re.compile("[\u00a0\u2000-\u200a\u202f\u205f]")


def clean_title(title):
  """Drop invisible characters, normalize odd spaces and trim both ends."""
  title = _INVISIBLE_RE.sub("", title)
  return _ODD_SPACE_RE.sub(" ", title).strip()


def clean_text(text):
  """Remove line separators (U+2028), which some fonts draw as an "L SEP" box.

  A separator that is the only break between two lines becomes a newline. Next to
  an existing newline, or at either end of the text, it is dropped.
  """
  text = re.sub("\\A[ \t]*\u2028|\u2028[ \t]*\\Z", "", text)
  text = re.sub("\u2028(?=[ \t]*\n)|(?<=\n)\u2028", "", text)
  return text.replace("\u2028", "\n")


class TrimSpaces(PatchBase):
  def _patch_text(self, data, kind):
    text = clean_text(data.get("text", ""))
    if text != data.get("text", ""):
      console.print(
        f"[orange1]Remove line separators from {kind} text {data['title']!a}"
      )
      data["text"] = text

  def _patch_title(self, data, kind):
    title = clean_title(data["title"])
    if title != data["title"]:
      console.print(f"[orange1]Clean up whitespace in {kind} title {data['title']!a}")
      data["title"] = title

  @patch(target="object")
  def patch_obj(self, obj):
    # IDs are only trimmed: rewriting them further could break references
    if has_whitespace(obj["id"]):
      console.print(f"[orange1]Remove whitespace from choice ID '{obj['id']}'")
      obj["id"] = str.strip(obj["id"])
    self._patch_title(obj, "choice")
    self._patch_text(obj, "choice")

  @patch(target="object.addon")
  def patch_addon(self, obj):
    self._patch_title(obj, "addon")
    self._patch_text(obj, "addon")


class KeyAddons(PatchBase):
  @patch(target="object.addon")
  def patch_addon(self, obj):
    if is_empty(obj["id"]):
      console.print(f"[orange1]Addon '{obj['title']}' is missing an ID")
      obj_id = str.join("", random.choices(string.ascii_lowercase + string.digits, k=8))
      obj["id"] = obj_id


_COMPANION_ROW_RE = re.compile(r"^([A-Z])(?: to ([A-Z]))?: Companions$")


def _companion_range(row_title):
  """Return (first, last) letters of a "X: Companions" row title, or None."""
  match = _COMPANION_ROW_RE.match(row_title)
  if match is None:
    return None
  first = match.group(1)
  return first, match.group(2) or first


class FlagMisplacedCompanions(PatchBase):
  """Report crossover companions that sit in the wrong letter section.

  Warning only: nothing is moved or modified.
  """

  @patch(target="object")
  def flag(self, obj, row, project):
    letters = _companion_range(row["title"])
    if letters is None:
      return

    tag = franchise_of(obj["title"])
    letter = tag[:1].upper()
    if tag and letters[0] <= letter <= letters[1]:
      return

    expected = "no matching section"
    if tag:
      for other in project["rows"]:
        other_letters = _companion_range(other["title"])
        if other_letters and other_letters[0] <= letter <= other_letters[1]:
          expected = other["title"]
          break

    console.print(
      f"[orange1]Companion '{obj['title']}' is in '{row['title']}', "
      f"expected '{expected}'"
    )


MAX_ROW_OBJECTS = 150


class FlagOversizedRows(PatchBase):
  """Report rows with more objects than the viewer handles well (needs paging).

  Warning only: nothing is moved or modified.
  """

  @patch(target="row")
  def flag(self, row):
    count = len(row["objects"])
    if count > MAX_ROW_OBJECTS:
      console.print(
        f"[orange1]Row '{row['title']}' ({row['id']}) has {count} objects, "
        f"more than {MAX_ROW_OBJECTS}: paginate it"
      )
