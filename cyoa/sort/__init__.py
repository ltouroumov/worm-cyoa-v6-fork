import re

# A franchise tag is the last "(...)" group at the very end of a title.
# Nested parentheses are not a simple tag and yield no tag.
_TAG_RE = re.compile(r"\(([^()]*)\)\s*$")


def _cmp(ka, kb):
  return (ka > kb) - (ka < kb)


def _title(obj):
  return obj.get("title", "").lower()


def franchise_of(title):
  """Return the lowercased franchise tag of *title*, or "" if it has none."""
  match = _TAG_RE.search(title)
  return match.group(1).strip().lower() if match else ""


def lexicographic(a, b):
  return _cmp(_title(a), _title(b))


def franchise(a, b):
  """Untagged first, then by franchise tag, then by title."""
  ka = (franchise_of(a.get("title", "")), _title(a))
  kb = (franchise_of(b.get("title", "")), _title(b))
  return _cmp(ka, kb)


def franchise_tag(a, b):
  """Order by franchise tag only. Ties compare equal, so a stable sort keeps
  the current relative order of entries sharing a tag."""
  return _cmp(franchise_of(a.get("title", "")), franchise_of(b.get("title", "")))


def _sp_point_type_id(context):
  for point_type in context.point_types.values():
    if point_type.get("afterText") == "SP":
      return point_type["id"]
  return None


def _cost_key(obj, sp_id):
  """(0, cost) for a numeric SP score; (1, 0) when missing or non-numeric."""
  for score in obj.get("scores", []):
    if score.get("id") == sp_id:
      try:
        return (0, int(str(score.get("value")).strip()))
      except ValueError:
        return (1, 0)
  return (1, 0)


def cost(a, b, context):
  """Order by integer SP cost, ascending. Objects without a numeric SP score
  sort after every priced object. Ties compare equal (stable)."""
  sp_id = _sp_point_type_id(context)
  return _cmp(_cost_key(a, sp_id), _cost_key(b, sp_id))
