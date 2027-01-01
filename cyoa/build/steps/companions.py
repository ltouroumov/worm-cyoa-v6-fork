"""Crossover Companions step: add the data files, sort by type and by name."""

import yaml

from cyoa.build.errors import BuildError
from cyoa.build.registry import StepHandler, StepResult

REQUIRED = [
  "data",
  "categories",
  "tabs_row",
  "all_button",
  "template",
  "image_dir",
  "image_url",
  "letters",
]


def stored_images(image_dir) -> dict[str, str]:
  """The image each object already has in the image folder, per object id.

  A webp once the images are optimized, the downloaded file if a build stopped
  before that.
  """
  stored = {}
  for path in sorted(image_dir.glob("obj-*.*")) if image_dir.is_dir() else []:
    obj_id = path.stem.removeprefix("obj-")
    if obj_id not in stored or path.suffix == ".webp":
      stored[obj_id] = path.name
  return stored


class CompanionsStep(StepHandler):
  """Add the companions of the data files and sort all companions by category."""

  step_type = "companions.build"

  def execute(self, context, params):
    from cyoa.ops.companions import build_companions
    from cyoa.ops.earths import name_key

    missing = [name for name in REQUIRED if name not in params]
    if missing:
      raise BuildError(f"{self.step_type} step requires {', '.join(missing)}")

    entries = []
    for path in sorted((context.work_dir / params["data"]).glob("*.yaml")):
      with open(path, encoding="utf-8") as fd:
        entries.extend(yaml.safe_load(fd) or [])
    with open(context.work_dir / params["categories"], encoding="utf-8") as fd:
      config = yaml.safe_load(fd)
    franchises = {
      name_key(name): category
      for category, names in (config.get("franchises") or {}).items()
      for name in names or []
    }

    try:
      result = build_companions(
        context.project,
        tabs_row_id=params["tabs_row"],
        all_id=params["all_button"],
        template_id=params["template"],
        entries=entries,
        categories=config["categories"],
        franchises=franchises,
        default_category=config["default"],
        stored_images=stored_images(context.work_dir / params["image_dir"]),
        image_url=params["image_url"],
        letters=params["letters"],
        min_objects=params.get("min_objects", 12),
      )
    except (KeyError, ValueError) as error:
      raise BuildError(str(error)) from error

    for row_id, title, count in result.rows:
      context.console.print(f"  {row_id}: {title} — {count} companions")
    if result.duplicates:
      context.console.print(
        f"{len(result.duplicates)} companion(s) already made in the editor, data "
        "skipped: " + ", ".join(result.duplicates)
      )
    if result.uncategorized:
      context.console.print(
        f"{len(result.uncategorized)} franchise(s) without a category, put under "
        f"{config['default']!r}: " + ", ".join(result.uncategorized)
      )
    return StepResult(
      success=True,
      message=(
        f"Added {result.created} companions ({result.with_image} with an image), "
        f"{len(result.rows)} rows"
      ),
    )
