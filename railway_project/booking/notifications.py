from io import BytesIO
import qrcode
import traceback
import requests
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from django.conf import settings
from django.core.mail import EmailMessage


def generate_ticket_pdf(booking) -> bytes:
    """Generates an IRCTC-style Electronic Reservation Slip (ERS) PDF with QR code."""
    buffer = BytesIO()
    p = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    # Header Banner
    p.setFont("Helvetica-Bold", 16)
    p.drawString(50, height - 60, "INDIAN RAILWAYS — RAILFLOW IRCTC e-TICKET (ERS)")
    p.line(50, height - 70, width - 50, height - 70)

    # Journey & PNR Details
    p.setFont("Helvetica-Bold", 11)
    p.drawString(50, height - 100, f"PNR Number: {booking.pnr}")
    p.drawString(300, height - 100, f"Status: {booking.status}")

    p.setFont("Helvetica", 11)
    p.drawString(50, height - 125, f"Train: {booking.train.name}")
    p.drawString(50, height - 145, f"Journey Date: {booking.date}")
    p.drawString(50, height - 165, f"Contact Phone: {booking.phone}")
    p.drawString(50, height - 185, f"Total Paid Fare: Rs. {booking.total_price}")

    # QR Code on top-right
    qr_payload = (
        f"PNR: {booking.pnr}\n"
        f"Train: {booking.train.name}\n"
        f"Date: {booking.date}\n"
        f"Status: {booking.status}"
    )
    qr_img = qrcode.make(qr_payload)
    qr_buffer = BytesIO()
    qr_img.save(qr_buffer, format="PNG")
    qr_buffer.seek(0)
    p.drawImage(ImageReader(qr_buffer), width - 170, height - 195, width=110, height=110)

    # Passenger Manifest Table
    p.line(50, height - 210, width - 50, height - 210)
    p.setFont("Helvetica-Bold", 11)
    p.drawString(50, height - 230, "Passenger Name")
    p.drawString(240, height - 230, "Age / Gender")
    p.drawString(360, height - 230, "Coach")
    p.drawString(440, height - 230, "Berth / Seat")
    p.line(50, height - 238, width - 50, height - 238)

    y = height - 260
    p.setFont("Helvetica", 10)
    for passenger in booking.passengers.all():
        p.drawString(50, y, passenger.name)
        p.drawString(240, y, f"{passenger.age} / {passenger.gender}")
        p.drawString(360, y, passenger.coach or "-")
        p.drawString(440, y, str(passenger.seat_number))
        y -= 22

    p.showPage()
    p.save()
    buffer.seek(0)
    return buffer.read()


def send_ticket_email(booking, pdf_bytes):
    recipient = (booking.email or getattr(booking.user, 'email', '') or '').strip()
    if not recipient or '@' not in recipient:
        print(f"[EMAIL SKIPPED] Invalid recipient for PNR {booking.pnr}: '{recipient}'")
        return False

    try:
        email = EmailMessage(
            subject=f"IRCTC e-Ticket Confirmation | PNR: {booking.pnr} ({booking.train.name})",
            body=(
                f"Dear {booking.user.username},\n\n"
                f"Your ticket is CONFIRMED.\n"
                f"PNR: {booking.pnr}\n"
                f"Train: {booking.train.name}\n"
                f"Date: {booking.date}\n"
                f"Total Fare: INR {booking.total_price}\n\n"
                f"Your official ERS PDF ticket is attached.\n\n"
                f"Regards,\nRailFlow RMS"
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[recipient],
        )
        if pdf_bytes:
            email.attach(f"IRCTC_Ticket_{booking.pnr}.pdf", pdf_bytes, "application/pdf")

        sent_count = email.send(fail_silently=False)
        print(f"[EMAIL SENT] Count={sent_count} to {recipient} for PNR {booking.pnr}")
        return sent_count > 0
    except Exception as e:
        print(f"[EMAIL ERROR] PNR {booking.pnr} -> {e}")
        traceback.print_exc()
        return False


def send_ticket_sms(booking) -> bool:
    """Sends an instant SMS confirmation to the user's 10-digit Indian mobile number."""
    if not booking.phone:
        return False

    # Example using Fast2SMS (Indian SMS Gateway) — add FAST2SMS_API_KEY in settings.py if enabled
    api_key = getattr(settings, "FAST2SMS_API_KEY", None)
    if not api_key:
        print(f"[SMS LOG] To +91{booking.phone}: PNR {booking.pnr} ({booking.train.name}) on {booking.date} is {booking.status}.")
        return False

    try:
        message = (
            f"IRCTC RailFlow: PNR {booking.pnr} {booking.status}. "
            f"Train: {booking.train.name}, Date: {booking.date}. "
            f"e-Ticket PDF sent to {booking.email}."
        )
        response = requests.post(
            "https://www.fast2sms.com/dev/bulkV2",
            headers={"authorization": api_key},
            json={
                "route": "q",
                "message": message,
                "language": "english",
                "flash": 0,
                "numbers": booking.phone,
            },
            timeout=10,
        )
        return response.status_code == 200
    except Exception as e:
        print(f"SMS notification failed for PNR {booking.pnr}: {e}")
        return False