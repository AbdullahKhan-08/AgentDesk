"""Sweep SIMILARITY_THRESHOLD using fixed in/out-of-policy questions."""

from django.core.management.base import BaseCommand

from accounts.models import Company
from support.threshold_eval import (
    list_failures_at_threshold,
    pick_best_threshold,
    sweep_thresholds,
)


class Command(BaseCommand):
    help = (
        "Score SIMILARITY_THRESHOLD on CoolBreeze and FrostPeak from "
        "0.30 to 0.50 (step 0.01). Out-of-policy refusals count double."
    )

    def handle(self, *args, **options):
        cool = Company.objects.filter(name="CoolBreeze AC").first()
        frost = Company.objects.filter(name="FrostPeak Cooling").first()
        if cool is None or frost is None:
            self.stderr.write(
                "Run seed_demo first so CoolBreeze AC and FrostPeak Cooling "
                "exist with indexed documents."
            )
            return

        scores = sweep_thresholds(cool.pk, frost.pk)
        self.stdout.write(
            "threshold | cool_in | cool_out_ok | frost_in | "
            "frost_out_ok | in | out_ok | score"
        )
        self.stdout.write(
            "score = (out_ok x 2) + in   "
            "(out-of-policy errors count double)"
        )
        for score in scores:
            self.stdout.write(
                f"{score.threshold:.2f} | {score.cool_in_hits:2d} | "
                f"{score.cool_out_misses:2d} | {score.frost_in_hits:2d} | "
                f"{score.frost_out_misses:2d} | "
                f"{score.in_policy_hits:2d} | {score.out_policy_ok:2d} | "
                f"{score.weighted_score:2d}"
            )

        best = pick_best_threshold(scores)
        self.stdout.write("")
        self.stdout.write(
            self.style.SUCCESS(
                f"Chosen SIMILARITY_THRESHOLD={best.threshold:.2f} "
                f"(score={best.weighted_score}: "
                f"out_ok={best.out_policy_ok} x2 + "
                f"in={best.in_policy_hits}; "
                f"CoolBreeze in={best.cool_in_hits}/10 "
                f"out={best.cool_out_misses}/10, "
                f"FrostPeak in={best.frost_in_hits}/10 "
                f"out={best.frost_out_misses}/10)"
            )
        )

        failures = list_failures_at_threshold(
            cool.pk,
            frost.pk,
            best.threshold,
        )
        self.stdout.write("")
        if not failures:
            self.stdout.write("No failing questions at the chosen threshold.")
            return

        self.stdout.write(
            f"Failing questions at {best.threshold:.2f} "
            f"({len(failures)}):"
        )
        for item in failures:
            if item.best_similarity is None:
                sim_text = "n/a"
            else:
                sim_text = f"{item.best_similarity:.6f}"
            self.stdout.write(
                f"- [{item.company}] {item.kind}: {item.question} "
                f"| best_similarity={sim_text} ({item.detail})"
            )
