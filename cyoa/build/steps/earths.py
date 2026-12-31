"""Alternate Earths step: add the worlds of the data files and sort all by category."""

import yaml

from cyoa.build.errors import BuildError
from cyoa.build.registry import StepHandler, StepResult

REQUIRED = [
  "data",
  "categories",
  "legacy_title",
  "template",
  "tabs_template",
  "title",
  "image_dir",
  "image_url",
]


class AltEarthsStep(StepHandler):
  """Add the Alternate Earths of the data files and sort all of them by category."""

  step_type = "earths.build"

  def execute(self, context, params):
    from cyoa.ops.earths import build_alt_earths

    missing = [name for name in REQUIRED if name not in params]
    if missing:
      raise BuildError(f"{self.step_type} step requires {', '.join(missing)}")

    entries = []
    for path in sorted((context.work_dir / params["data"]).glob("*.yaml")):
      with open(path, encoding="utf-8") as fd:
        entries.extend(yaml.safe_load(fd) or [])
    with open(context.work_dir / params["categories"], encoding="utf-8") as fd:
      config = yaml.safe_load(fd)
    assigned = {
      obj_id: category
      for category, obj_ids in (config.get("earths") or {}).items()
      for obj_id in obj_ids or []
    }
    image_dir = context.work_dir / params["image_dir"]
    # The image each object already has in the image folder: a webp once the
    # images are optimized, the downloaded file if a build stopped before that
    stored = {}
    for path in sorted(image_dir.glob("obj-*.*")) if image_dir.is_dir() else []:
      obj_id = path.stem.removeprefix("obj-")
      if obj_id not in stored or path.suffix == ".webp":
        stored[obj_id] = path.name

    try:
      result = build_alt_earths(
        context.project,
        legacy_title=params["legacy_title"],
        template_id=params["template"],
        entries=entries,
        categories=config["categories"],
        assigned=assigned,
        default_category=config["default"],
        tabs_template_id=params["tabs_template"],
        tabs_title=params["title"],
        stored_images=stored,
        image_url=params["image_url"],
      )
    except (KeyError, ValueError) as error:
      raise BuildError(str(error)) from error

    for row_id, title, count in result.rows:
      context.console.print(f"  {row_id}: {title} — {count} worlds")
    if result.duplicates:
      context.console.print(
        f"{len(result.duplicates)} world(s) already made in the editor, data skipped: "
        + ", ".join(result.duplicates)
      )
    if result.uncategorized:
      context.console.print(
        f"{len(result.uncategorized)} world(s) without a category, put under "
        f"{config['default']!r}: " + ", ".join(result.uncategorized)
      )
    return StepResult(
      success=True,
      message=(
        f"Added {result.created} Alternate Earths ({result.with_image} with an "
        f"image), {len(result.rows)} category rows"
      ),
    )
