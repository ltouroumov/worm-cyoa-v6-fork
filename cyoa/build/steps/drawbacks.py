"""Drawbacks build step: mirror point-giving Alternate Earth Modifiers as drawbacks."""

import yaml

from cyoa.build.errors import BuildError
from cyoa.build.registry import StepHandler, StepResult


class AltEarthDrawbacksStep(StepHandler):
  """Rebuild the Alternate Earth Drawbacks rows from the Alternate Earth Modifiers."""

  step_type = "drawbacks.alt_earth"

  def execute(self, context, params):
    from cyoa.ops.drawbacks import generate_alt_earth_drawbacks

    keys = (
      "source_title",
      "target_row",
      "earths_title",
      "tabs_template",
      "categories",
      "meta_choices",
      "settings",
      "score_template",
    )
    missing = [key for key in keys if key not in params]
    if missing:
      raise BuildError(f"drawbacks.alt_earth step requires {', '.join(missing)}")

    with (context.work_dir / params["categories"]).open() as fd:
      categories = yaml.safe_load(fd)

    settings = []
    for path in sorted((context.work_dir / params["settings"]).glob("*.yaml")):
      with path.open() as fd:
        settings += yaml.safe_load(fd) or []

    try:
      result = generate_alt_earth_drawbacks(
        context.project,
        source_title=params["source_title"],
        target_row_id=params["target_row"],
        earths_title=params["earths_title"],
        tabs_template_id=params["tabs_template"],
        categories=categories,
        meta_choice_ids=params["meta_choices"],
        settings=settings,
        score_template_id=params["score_template"],
      )
    except ValueError as e:
      raise BuildError(str(e))

    for row in result.rows_created:
      context.console.print(
        f"  {row['id']}: {row['title']} — {len(row['objects'])} objects"
      )
    if result.waiting:
      context.console.print(
        f"  {len(result.waiting)} franchise(s) wait for an Alternate Earth: "
        + ", ".join(result.waiting)
      )

    return StepResult(
      success=True,
      message=(
        f"Generated {len(result.rows_created)} row(s) with "
        f"{result.objects_created} drawbacks (replaced {result.rows_removed})"
      ),
    )
