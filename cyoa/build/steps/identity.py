"""Identity build step: mirror the Crossover Companions as Character-Insert identities."""

from cyoa.build.errors import BuildError
from cyoa.build.registry import StepHandler, StepResult

_REQUIRED = ("source_row", "identity_row", "score_template", "meta_choices")


class AltEarthIdentityStep(StepHandler):
  """Rebuild the Alternate Earth Identity rows from the Crossover Companions."""

  step_type = "identity.alt_earth"

  def execute(self, context, params):
    from cyoa.ops.identity import generate_alt_earth_identities

    missing = [key for key in _REQUIRED if key not in params]
    if missing:
      raise BuildError(f"identity.alt_earth step requires {', '.join(missing)}")

    try:
      result = generate_alt_earth_identities(
        context.project,
        source_row_id=params["source_row"],
        identity_row_id=params["identity_row"],
        score_template_id=params["score_template"],
        meta_choice_ids=list(params["meta_choices"]),
      )
    except ValueError as e:
      raise BuildError(str(e))

    for row in result.rows_created:
      context.console.print(
        f"  {row['id']}: {row['title']} — {len(row['objects'])} objects"
      )

    return StepResult(
      success=True,
      message=(
        f"Generated {len(result.rows_created)} row(s) with "
        f"{result.objects_created} identities (replaced {result.rows_removed})"
      ),
    )
