"""Generate CoolBreeze AC policy PDFs into support/documents/."""
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


DOCS_DIR = Path(__file__).resolve().parent / "documents"


def _styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="DocTitle",
        parent=styles["Heading1"],
        fontSize=18,
        spaceAfter=12,
    ))
    styles.add(ParagraphStyle(
        name="DocHeading",
        parent=styles["Heading2"],
        fontSize=13,
        spaceBefore=14,
        spaceAfter=8,
    ))
    styles.add(ParagraphStyle(
        name="DocBody",
        parent=styles["Normal"],
        fontSize=10,
        leading=14,
        spaceAfter=6,
    ))
    styles.add(ParagraphStyle(
        name="DocBullet",
        parent=styles["Normal"],
        fontSize=10,
        leading=14,
        leftIndent=18,
        spaceAfter=4,
    ))
    return styles


def _write_pdf(filename: str, title: str, sections: list[tuple[str, list[str]]]) -> None:
    path = DOCS_DIR / filename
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
        Paragraph("CoolBreeze AC", styles["DocTitle"]),
        Paragraph(title, styles["DocHeading"]),
        Spacer(1, 6),
    ]
    for heading, paragraphs in sections:
        story.append(Paragraph(heading, styles["DocHeading"]))
        for text in paragraphs:
            style = styles["DocBullet"] if text.startswith("•") else styles["DocBody"]
            story.append(Paragraph(text, style))
    doc.build(story)
    print(f"Wrote {path}")


def build_refund_policy() -> None:
    sections = [
        ("Purpose", [
            "This Refund Policy explains when CoolBreeze AC customers can receive a refund, "
            "exchange, or cancellation credit for products purchased from CoolBreeze AC.",
        ]),
        ("How to request a refund", [
            "• Customers must contact CoolBreeze customer support and provide their order ID.",
            "• Support reviews order status, delivery status, refund history, and this policy "
            "before a decision is made.",
            "• A refund request may be Approved, Denied, or marked Under Review when more "
            "verification is required.",
            "• Customers do not need to invent a long explanation before support checks the order. "
            "Order facts and policy rules decide the outcome.",
        ]),
        ("Eligibility after delivery", [
            "• Refund requests for delivered products must be submitted within 30 days of "
            "product delivery.",
            "• Unused products returned in original packaging are eligible for a full refund "
            "of the product price.",
            "• Damaged or defective products are eligible for refund consideration within "
            "90 days of delivery.",
            "• Installation charges are non-refundable.",
            "• Approved refunds are processed within 7 to 10 business days to the original "
            "payment method.",
        ]),
        ("Non-delivery and delayed delivery", [
            "• If an order is dispatched or shipped but not delivered, and carrier tracking "
            "shows no successful delivery, the customer may request a refund or reshipment.",
            "• If the order has been dispatched for more than 14 days with no delivery "
            "confirmation, CoolBreeze may approve a full product refund or offer a replacement "
            "shipment after support review.",
            "• If tracking confirms delivery to the customer's address, a non-delivery claim "
            "must be investigated and is not auto-approved.",
            "• Carrier delays alone do not automatically deny a refund when delivery was never "
            "confirmed.",
        ]),
        ("Pending orders not yet shipped", [
            "• If an order status is pending and no carrier or tracking number has been "
            "assigned, the customer may cancel and request a full refund.",
            "• Pending orders with no shipment for more than 7 days are eligible for full "
            "refund approval under this policy.",
            "• Once a carrier and tracking number are assigned, the non-delivery rules above "
            "apply instead of the pending-order rule.",
        ]),
        ("Cancelled orders", [
            "• If CoolBreeze cancelled an order before delivery, the customer is entitled to a "
            "full refund of the product amount paid for that order.",
            "• If the customer requested cancellation before dispatch, a full refund should "
            "normally be approved.",
            "• Installation charges already completed are non-refundable even if the product "
            "order is cancelled.",
            "• A cancelled order does not require the customer to return a product that was "
            "never delivered.",
        ]),
        ("Exceptions", [
            "• Products purchased during sales or promotional events are eligible for exchange "
            "only, unless the order was never delivered or was cancelled by CoolBreeze.",
            "• Custom or special-order products are non-refundable after production has started, "
            "unless CoolBreeze cancelled the order or failed to deliver.",
            "• Refund requests may be denied if the product shows customer-caused damage, "
            "missing parts due to customer misuse, or clear policy ineligibility.",
            "• Repeated refund patterns may place a case Under Review for fraud risk assessment. "
            "Under Review is temporary and must still end in Approve or Deny after verification.",
        ]),
        ("Decision outcomes", [
            "• Approve: refund will be issued according to this policy.",
            "• Deny: refund is outside policy or facts do not support the claim.",
            "• Under Review: used only when delivery confirmation or policy applicability still "
            "needs verification. It is not a final denial.",
        ]),
    ]
    _write_pdf("refund_policy.pdf", "Refund Policy", sections)


def build_warranty_policy() -> None:
    sections = [
        ("Purpose", [
            "This Warranty Policy describes CoolBreeze AC warranty coverage for air conditioning "
            "products and related accessories sold by CoolBreeze AC.",
        ]),
        ("Standard warranty", [
            "• 1 year comprehensive warranty on all air conditioning units from the delivery date.",
            "• 5 year warranty on the compressor from the delivery date.",
            "• Accessories such as remotes and stabilizers carry a 6 month warranty unless the "
            "product page states otherwise.",
        ]),
        ("What is covered", [
            "• Compressor failure caused by manufacturing defect.",
            "• PCB and electronic component failure caused by manufacturing defect.",
            "• Refrigerant leakage caused by a manufacturing defect.",
            "• Remote control malfunction under normal use during the accessory warranty period.",
        ]),
        ("What is not covered", [
            "• Damage from incorrect installation by a non-authorised technician.",
            "• Power surge damage where a required stabilizer was not used.",
            "• Physical damage, water ingress from customer negligence, or unauthorised repairs.",
            "• Consumables and routine maintenance.",
        ]),
        ("How to claim", [
            "• Contact CoolBreeze support with the order ID, product name, and fault description.",
            "• Support may request photos, a short video, or a technician visit.",
            "• Valid claims may be resolved by repair, replacement part, or product replacement "
            "at CoolBreeze discretion.",
            "• Warranty claims are separate from refund requests. A warranty issue does not "
            "automatically mean a refund unless refund policy eligibility is also met.",
        ]),
        ("Service timelines", [
            "• CoolBreeze aims to respond to warranty claims within 2 business days.",
            "• On-site inspection, where required, is typically scheduled within 3 to 5 "
            "business days in major cities.",
        ]),
    ]
    _write_pdf("warranty_policy.pdf", "Warranty Policy", sections)


def build_product_faq() -> None:
    sections = [
        ("About CoolBreeze AC support", [
            "• CoolBreeze AC sells split ACs, window ACs, inverter ACs, and accessories such as "
            "stabilizers and remotes.",
            "• Customers can ask support about order status, delivery, refunds, warranty, and "
            "basic product guidance.",
        ]),
        ("Orders and delivery", [
            "• Order statuses include pending, dispatched, delivered, and cancelled.",
            "• Pending means the order is confirmed but not yet handed to a carrier.",
            "• Dispatched means a carrier and tracking number should be available.",
            "• Delivered means the carrier reported delivery to the customer address.",
            "• Cancelled means the order will not be fulfilled and refund rules for cancelled "
            "orders apply.",
        ]),
        ("Refunds FAQ", [
            "• Can I get a refund if my order is still pending? Yes, pending orders with no "
            "shipment for more than 7 days are eligible for a full refund under the Refund Policy.",
            "• Can I get a refund if the order was cancelled? Yes. CoolBreeze-cancelled orders "
            "and customer cancellations before dispatch normally receive a full product refund.",
            "• What if my order was dispatched but never delivered? You may request a refund or "
            "reshipment. After 14 days without delivery confirmation, a full product refund or "
            "replacement may be approved.",
            "• Do I need a long reason before support checks my order? No. Support checks order "
            "facts and policy first.",
            "• How long do approved refunds take? Usually 7 to 10 business days to the original "
            "payment method.",
        ]),
        ("Warranty FAQ", [
            "• AC units have 1 year comprehensive warranty and 5 years on the compressor.",
            "• Warranty starts from delivery date.",
            "• Warranty covers manufacturing defects, not customer-caused damage.",
        ]),
        ("Product basics", [
            "• Inverter ACs adjust compressor speed for better energy efficiency.",
            "• A voltage stabilizer is recommended in areas with unstable electricity.",
            "• Professional installation is recommended for split AC indoor and outdoor units.",
        ]),
    ]
    _write_pdf("product_faq.pdf", "Product FAQ", sections)


def main() -> None:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    for old in DOCS_DIR.iterdir():
        if old.is_file():
            old.unlink()
            print(f"Deleted {old.name}")
    build_refund_policy()
    build_warranty_policy()
    build_product_faq()


if __name__ == "__main__":
    main()
