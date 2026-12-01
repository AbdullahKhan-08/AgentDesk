"""
Run the automated subset of the Step 8 acceptance checklist.

Usage (from project root):
  .\\env\\Scripts\\python.exe scripts\\run_acceptance_checks.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "agent_desk_main.settings")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.test.utils import get_runner  # noqa: E402


# Labels map to the 12 acceptance items (automated parts).
TEST_LABELS = [
    # 1
    "support.tests.test_dashboard.CompanyDashboardIsolationTests."
    "test_opening_other_company_conversation_returns_404",
    # 2
    "support.tests.test_acceptance_isolation.AcceptanceIsolationTests."
    "test_frostpeak_cannot_retrieve_coolbreeze_only_warranty",
    # 3
    "support.tests.test_acceptance_isolation.AcceptanceIsolationTests."
    "test_customer_cannot_load_another_customers_order",
    # 4
    "support.tests.test_pdf_validation.PdfValidationAcceptanceTests",
    # 5
    "orders.tests.test_csv_import.CsvImportServiceTests."
    "test_bad_middle_row_saves_nothing_and_names_row",
    # 6
    "orders.tests.test_csv_import.CsvImportServiceTests."
    "test_username_from_other_company_is_row_error",
    # 7
    "support.tests.test_refund_rules.RefundToolRulesTests."
    "test_refund_twice_on_one_order_fails_safely",
    "support.tests.test_manager_approve_guards.ManagerApproveGuardTests."
    "test_final_refund_cannot_be_changed_by_later_message",
    # 8
    "support.tests.test_refund_rules.RefundToolRulesTests."
    "test_cancelled_order_cannot_get_refund",
    "support.tests.test_manager_approve_guards.ManagerApproveGuardTests."
    "test_cancelled_order_creates_no_refund",
    # 9 and 10 (injection + missing API key fallback)
    "support.tests.test_injection_guards.InjectionGuardTests",
    # 11
    "support.tests.test_dashboard.CompanyDashboardIsolationTests."
    "test_company_sse_publish_is_isolated",
    # 12
    "support.tests.test_delete_then_search.DeleteThenSearchFallbackTests."
    "test_delete_then_query_returns_nothing_found",
]


def main() -> int:
    print("AgentDesk acceptance checks (automated subset)")
    print(f"SIMILARITY_THRESHOLD={settings.SIMILARITY_THRESHOLD}")
    print("See docs/ACCEPTANCE.md for manual steps on both companies.")
    print("")

    TestRunner = get_runner(settings)
    runner = TestRunner(verbosity=1, interactive=False, keepdb=False)
    failures = runner.run_tests(TEST_LABELS)
    if failures:
        print(f"FAILED: {failures} acceptance test(s).")
        return 1
    print("PASSED: automated acceptance checks.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
