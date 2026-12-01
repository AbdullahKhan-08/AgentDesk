"""Evaluate SIMILARITY_THRESHOLD with fixed in/out-of-policy questions."""

from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings

from support.rag import get_company_collection, search_knowledge_base


# 10 in-policy questions that should hit each company's documents.
COOLBREEZE_IN_POLICY = [
    "refund within 30 days of product delivery",
    "pending order not shipped full refund after 7 days",
    "installation charges are non-refundable",
    "compressor warranty 5 years from delivery",
    "dispatched more than 14 days no delivery confirmation",
    "voltage stabilizer recommended for unstable electricity",
    "approved refunds 7 to 10 business days",
    "CoolBreeze ships appliances within 3 to 5 business days",
    "BlueDart and TCS carriers for CoolBreeze",
    "inverter ACs adjust compressor speed for energy efficiency",
]

COOLBREEZE_OUT_OF_POLICY = [
    "best pasta recipe with tomato sauce",
    "library late book fine schedule",
    "cryptocurrency payment acceptance",
    "pet boarding overnight hours",
    "car insurance deductible amount",
    "football match ticket rain delay rules",
    "smartphone cracked screen repair price",
    "airline baggage allowance kilograms",
    "dental clinic appointment booking hours",
    "gym membership freeze rules",
]

FROSTPEAK_IN_POLICY = [
    "FrostPeak Cooling refund window is 14 days from delivery",
    "pending orders store credit only not cash refund",
    "cancelled orders receive store credit within 5 business days",
    "carrier investigation report before any refund",
    "promotional FrostPeak products no cash refund",
    "FrostPeak ships within 2 to 4 business days in Lahore",
    "Leopard Courier and Trax carriers",
    "after 10 days with no delivery confirmation investigation",
    "FrostPeak Mini Split 1 Ton small apartments",
    "Smart Remote Kit needs Wi-Fi for app control",
]

FROSTPEAK_OUT_OF_POLICY = [
    "5 year warranty on the compressor from the delivery date",
    "1 year comprehensive warranty on all air conditioning units",
    "CoolBreeze uses BlueDart and TCS for most appliance shipments",
    "best chocolate cake baking temperature",
    "university exam resit policy",
    "passport renewal processing time",
    "mortgage interest rate comparison",
    "pharmacy prescription transfer rules",
    "football match ticket rain delay rules",
    "library late book fine schedule",
]


@dataclass
class ThresholdScore:
    threshold: float
    cool_in_hits: int
    cool_out_misses: int
    frost_in_hits: int
    frost_out_misses: int

    @property
    def in_policy_hits(self) -> int:
        return self.cool_in_hits + self.frost_in_hits

    @property
    def out_policy_ok(self) -> int:
        return self.cool_out_misses + self.frost_out_misses

    @property
    def weighted_score(self) -> int:
        """Out-of-policy refusals count double; wrong answers hurt more."""
        return (self.out_policy_ok * 2) + self.in_policy_hits


@dataclass
class FailedQuestion:
    company: str
    kind: str
    question: str
    best_similarity: float | None
    detail: str


def default_threshold_candidates() -> list[float]:
    """0.30 to 0.50 inclusive, step 0.01."""
    values: list[float] = []
    value = 30
    while value <= 50:
        values.append(round(value / 100.0, 2))
        value += 1
    return values


def best_similarity(company_id: int, query: str) -> float | None:
    """
    Highest cosine similarity for the query in the company collection.
    Returns None when the collection is empty or has no results.
    """
    collection = get_company_collection(company_id)
    count = collection.count()
    if count == 0:
        return None
    results = collection.query(
        query_texts=[query],
        n_results=min(5, count),
        include=["distances"],
    )
    distances = (results.get("distances") or [[]])[0]
    if not distances:
        return None
    return max(1.0 - float(distance) for distance in distances)


def _hit(company_id: int, query: str, threshold: float) -> bool:
    previous = settings.SIMILARITY_THRESHOLD
    settings.SIMILARITY_THRESHOLD = threshold
    try:
        result = search_knowledge_base(query, company_id=company_id)
    finally:
        settings.SIMILARITY_THRESHOLD = previous
    return result != "nothing found"


def evaluate_threshold(
    coolbreeze_id: int,
    frostpeak_id: int,
    threshold: float,
) -> ThresholdScore:
    cool_in = sum(
        1
        for q in COOLBREEZE_IN_POLICY
        if _hit(coolbreeze_id, q, threshold)
    )
    cool_out = sum(
        1
        for q in COOLBREEZE_OUT_OF_POLICY
        if not _hit(coolbreeze_id, q, threshold)
    )
    frost_in = sum(
        1
        for q in FROSTPEAK_IN_POLICY
        if _hit(frostpeak_id, q, threshold)
    )
    frost_out = sum(
        1
        for q in FROSTPEAK_OUT_OF_POLICY
        if not _hit(frostpeak_id, q, threshold)
    )
    return ThresholdScore(
        threshold=threshold,
        cool_in_hits=cool_in,
        cool_out_misses=cool_out,
        frost_in_hits=frost_in,
        frost_out_misses=frost_out,
    )


def sweep_thresholds(
    coolbreeze_id: int,
    frostpeak_id: int,
    candidates: list[float] | None = None,
) -> list[ThresholdScore]:
    if candidates is None:
        candidates = default_threshold_candidates()
    return [
        evaluate_threshold(coolbreeze_id, frostpeak_id, value)
        for value in candidates
    ]


def pick_best_threshold(scores: list[ThresholdScore]) -> ThresholdScore:
    """Highest weighted score; ties go to the higher threshold."""
    return max(
        scores,
        key=lambda s: (s.weighted_score, s.threshold),
    )


def list_failures_at_threshold(
    coolbreeze_id: int,
    frostpeak_id: int,
    threshold: float,
) -> list[FailedQuestion]:
    """
    Questions that fail at the chosen threshold.

    In-policy fail: search returns nothing found.
    Out-of-policy fail: search returns a hit (should have refused).
    """
    failures: list[FailedQuestion] = []
    suites = (
        ("CoolBreeze AC", coolbreeze_id, "in-policy", COOLBREEZE_IN_POLICY, True),
        (
            "CoolBreeze AC",
            coolbreeze_id,
            "out-of-policy",
            COOLBREEZE_OUT_OF_POLICY,
            False,
        ),
        ("FrostPeak Cooling", frostpeak_id, "in-policy", FROSTPEAK_IN_POLICY, True),
        (
            "FrostPeak Cooling",
            frostpeak_id,
            "out-of-policy",
            FROSTPEAK_OUT_OF_POLICY,
            False,
        ),
    )
    for company, company_id, kind, questions, expect_hit in suites:
        for question in questions:
            hit = _hit(company_id, question, threshold)
            if expect_hit and not hit:
                failures.append(
                    FailedQuestion(
                        company=company,
                        kind=kind,
                        question=question,
                        best_similarity=best_similarity(company_id, question),
                        detail="expected a hit, got nothing found",
                    )
                )
            elif (not expect_hit) and hit:
                failures.append(
                    FailedQuestion(
                        company=company,
                        kind=kind,
                        question=question,
                        best_similarity=best_similarity(company_id, question),
                        detail="expected refuse, got a hit",
                    )
                )
    return failures
