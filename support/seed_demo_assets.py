"""PDF and CSV assets written by seed_demo for CoolBreeze and FrostPeak."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def _styles():
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="DocTitle",
            parent=styles["Heading1"],
            fontSize=18,
            spaceAfter=12,
        )
    )
    styles.add(
        ParagraphStyle(
            name="DocHeading",
            parent=styles["Heading2"],
            fontSize=13,
            spaceBefore=14,
            spaceAfter=8,
        )
    )
    styles.add(
        ParagraphStyle(
            name="DocBody",
            parent=styles["Normal"],
            fontSize=10,
            leading=14,
            spaceAfter=6,
        )
    )
    styles.add(
        ParagraphStyle(
            name="DocBullet",
            parent=styles["Normal"],
            fontSize=10,
            leading=14,
            leftIndent=18,
            spaceAfter=4,
        )
    )
    return styles


def write_policy_pdf(
    path: Path,
    brand: str,
    title: str,
    sections: list[tuple[str, list[str]]],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
    )
    styles = _styles()
    story = [
        Paragraph(brand, styles["DocTitle"]),
        Paragraph(title, styles["DocHeading"]),
        Spacer(1, 6),
    ]
    for heading, paragraphs in sections:
        story.append(Paragraph(heading, styles["DocHeading"]))
        for text in paragraphs:
            style = (
                styles["DocBullet"]
                if text.startswith("•")
                else styles["DocBody"]
            )
            story.append(Paragraph(text, style))
    doc.build(story)


def write_coolbreeze_shipping_pdf(path: Path) -> None:
    write_policy_pdf(
        path,
        "CoolBreeze AC",
        "Shipping Policy",
        [
            (
                "Delivery windows",
                [
                    "• CoolBreeze AC ships appliances within 3 to 5 business "
                    "days after order confirmation in major cities.",
                    "• Remote areas may take up to 10 business days.",
                    "• A carrier name and tracking number are shared when the "
                    "order is dispatched.",
                ],
            ),
            (
                "Carriers and tracking",
                [
                    "• CoolBreeze uses BlueDart and TCS for most appliance "
                    "shipments.",
                    "• Customers should use the tracking number from their "
                    "order page for live carrier status.",
                    "• If tracking shows no movement for 7 days after "
                    "dispatch, contact CoolBreeze support.",
                ],
            ),
            (
                "Failed delivery",
                [
                    "• If delivery fails because the customer was unavailable, "
                    "the carrier may attempt one more delivery.",
                    "• CoolBreeze does not charge a second delivery fee for "
                    "the first reattempt.",
                ],
            ),
        ],
    )


def write_frostpeak_refund_pdf(path: Path) -> None:
    write_policy_pdf(
        path,
        "FrostPeak Cooling",
        "Refund Policy",
        [
            (
                "Purpose",
                [
                    "This Refund Policy explains when FrostPeak Cooling "
                    "customers can receive store credit or a limited cash "
                    "refund for FrostPeak products.",
                ],
            ),
            (
                "Eligibility after delivery",
                [
                    "• FrostPeak Cooling refund window is 14 days from "
                    "delivery only.",
                    "• Unused products in original packaging may receive "
                    "store credit within that 14 day window.",
                    "• Damaged unit claims require photos and a technician "
                    "note before any decision.",
                    "• Installation charges are never refunded by FrostPeak.",
                ],
            ),
            (
                "Pending and cancelled orders",
                [
                    "• Pending orders may be cancelled for store credit only, "
                    "not cash refund.",
                    "• Cancelled orders receive store credit within 5 "
                    "business days.",
                    "• FrostPeak does not create a cash refund record for a "
                    "Cancelled order in AgentDesk.",
                ],
            ),
            (
                "Non-delivery",
                [
                    "• Non-delivery claims require a carrier investigation "
                    "report before any refund or credit.",
                    "• Approved cash refunds are not offered for promotional "
                    "FrostPeak products.",
                ],
            ),
        ],
    )


def write_frostpeak_shipping_pdf(path: Path) -> None:
    write_policy_pdf(
        path,
        "FrostPeak Cooling",
        "Shipping Policy",
        [
            (
                "Delivery windows",
                [
                    "• FrostPeak Cooling ships within 2 to 4 business days in "
                    "Lahore and Karachi.",
                    "• Other cities may take 6 to 8 business days.",
                    "• FrostPeak shares carrier and tracking when the order "
                    "moves to dispatched.",
                ],
            ),
            (
                "Carriers",
                [
                    "• FrostPeak primarily uses Leopard Courier and Trax.",
                    "• Customers must use the FrostPeak order tracking number, "
                    "not a CoolBreeze tracking number.",
                ],
            ),
            (
                "Delays",
                [
                    "• Weather or strike delays do not automatically create a "
                    "refund.",
                    "• After 10 days with no delivery confirmation, FrostPeak "
                    "opens a carrier investigation.",
                ],
            ),
        ],
    )


def write_frostpeak_faq_pdf(path: Path) -> None:
    write_policy_pdf(
        path,
        "FrostPeak Cooling",
        "Product FAQ",
        [
            (
                "About FrostPeak",
                [
                    "• FrostPeak Cooling sells compact mini-split AC units and "
                    "smart remote kits.",
                    "• Support covers FrostPeak orders, shipping, store credit, "
                    "and basic product guidance only.",
                ],
            ),
            (
                "Refunds FAQ",
                [
                    "• How long is the FrostPeak refund window? 14 days from "
                    "delivery for unused products.",
                    "• Can I get cash back on a pending cancel? No. FrostPeak "
                    "offers store credit only for pending cancellations.",
                    "• Do promotional FrostPeak products get cash refunds? No.",
                ],
            ),
            (
                "Shipping FAQ",
                [
                    "• Which carriers does FrostPeak use? Leopard Courier and "
                    "Trax.",
                    "• How fast is Lahore delivery? Usually 2 to 4 business "
                    "days.",
                ],
            ),
            (
                "Product basics",
                [
                    "• FrostPeak Mini Split 1 Ton suits small apartments.",
                    "• The FrostPeak Smart Remote Kit needs Wi-Fi for app "
                    "control on a phone.",
                    "• Without Wi-Fi the Smart Remote Kit works as a normal "
                    "infrared remote only.",
                ],
            ),
        ],
    )


def write_demo_csv_bundle(
    folder: Path,
    *,
    company_label: str,
    admin_hint: str,
    customer_username: str,
    products_rows: list[str],
    orders_rows: list[str],
    refunds_rows: list[str],
) -> None:
    """Write products.csv, orders.csv, refunds.csv for one demo company."""
    folder.mkdir(parents=True, exist_ok=True)
    readme = folder / "README.txt"
    readme.write_text(
        (
            f"Sample CSV import files for {company_label}.\n"
            f"Import while logged in as {admin_hint}.\n"
            "No company column: company comes from the logged-in admin.\n"
        ),
        encoding="utf-8",
    )
    (folder / "products.csv").write_text(
        "name,category,price,in_stock,description\n"
        + "".join(products_rows),
        encoding="utf-8",
    )
    (folder / "orders.csv").write_text(
        "order_number,username,product_name,amount,status,order_date,"
        "tracking_number,carrier,delivered_date\n"
        + "".join(orders_rows),
        encoding="utf-8",
    )
    (folder / "refunds.csv").write_text(
        "order_number,username,reason,status,decision_reason\n"
        + "".join(refunds_rows),
        encoding="utf-8",
    )
