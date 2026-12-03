import json
from io import BytesIO
import qrcode
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader

from django.contrib.auth.models import User
from django.core.mail import EmailMessage
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils.timezone import now

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response

from .models import Train, TrainRoute, Booking, Passenger
from .serializers import TrainSerializer, BookingSerializer
from .views import get_available_seats, allocate_seat_and_coach
from .ai_helper import ask_railway_ai


# 1. USER REGISTRATION
@api_view(['POST'])
@permission_classes([AllowAny])
def api_register(request):
    username = request.data.get('username', '').strip()
    password = request.data.get('password', '').strip()
    email = request.data.get('email', '').strip()

    if not username or not password:
        return Response({"error": "Username and password are required."}, status=status.HTTP_400_BAD_REQUEST)

    if User.objects.filter(username=username).exists():
        return Response({"error": "Username already exists."}, status=status.HTTP_400_BAD_REQUEST)

    User.objects.create_user(username=username, password=password, email=email)
    return Response({"message": "Account created successfully."}, status=status.HTTP_201_CREATED)


# 2. LIST TRAINS & ROUTE MILESTONES
@api_view(['GET'])
@permission_classes([AllowAny])
def api_train_list(request):
    trains = Train.objects.prefetch_related('routes__station').all()
    return Response(TrainSerializer(trains, many=True).data)


# 3. CREATE BOOKING (Dynamic Distance & Fare Calculation)
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def api_create_booking(request):
    data = request.data
    train = get_object_or_404(Train, id=data.get('train_id'))
    src_route = get_object_or_404(TrainRoute, train=train, station_id=data.get('source_id'))
    dst_route = get_object_or_404(TrainRoute, train=train, station_id=data.get('dest_id'))

    if dst_route.km_from_origin <= src_route.km_from_origin:
        return Response(
            {"error": "Destination station must be after the origin station along the train route."},
            status=status.HTTP_400_BAD_REQUEST
        )

    distance = dst_route.km_from_origin - src_route.km_from_origin
    passengers_data = data.get('passengers', [])
    count = len(passengers_data)

    if count < 1 or count > 6:
        return Response({"error": "Passenger count must be between 1 and 6."}, status=status.HTTP_400_BAD_REQUEST)

    available = get_available_seats(train, data.get('date'))
    if count > available:
        return Response({"error": f"Only {available} seat(s) available for this date."}, status=status.HTTP_400_BAD_REQUEST)

    total_price = round(distance * float(train.price_per_km) * count, 2)

    try:
        with transaction.atomic():
            booking = Booking.objects.create(
                user=request.user,
                train=train,
                date=data.get('date'),
                seats_booked=count,
                status="PENDING",
                phone=data.get('phone', '').strip(),
                email=data.get('email', '').strip(),
                total_price=total_price,
            )
            for idx, p in enumerate(passengers_data, start=1):
                if not p.get('name') or not p.get('age'):
                    raise ValueError(f"Details missing for passenger #{idx}.")
                Passenger.objects.create(
                    booking=booking,
                    name=p['name'].strip(),
                    age=int(p['age']),
                    gender=p.get('gender', 'Male'),
                    seat_number="PENDING"
                )

        return Response({
            "message": f"Route confirmed ({distance} km). Proceed to payment.",
            "distance_km": distance,
            "booking": BookingSerializer(booking).data
        }, status=status.HTTP_201_CREATED)

    except ValueError as e:
        return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


# 4. PROCESS PAYMENT, ALLOCATE SEATS, GENERATE QR PDF & SEND EMAIL
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def api_process_payment(request, booking_id):
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)

    if booking.status != "PENDING":
        return Response({"error": f"Booking is already {booking.status}."}, status=status.HTTP_400_BAD_REQUEST)

    with transaction.atomic():
        final_status = "CONFIRMED"
        for passenger in booking.passengers.all():
            coach, seat = allocate_seat_and_coach(booking.train, booking.date)
            if not seat:
                final_status = "WAITING"
                passenger.seat_number = "WL"
            else:
                passenger.seat_number = seat
                passenger.coach = coach
            passenger.save()

        booking.status = final_status
        booking.save()

    # Generate PDF & QR Code in memory
    buffer = BytesIO()
    p = canvas.Canvas(buffer)
    p.drawString(100, 800, "IRCTC Ticket")
    p.drawString(100, 770, f"PNR: {booking.pnr}")
    p.drawString(100, 740, f"Train: {booking.train.name}")
    p.drawString(100, 710, f"Date: {booking.date}")
    p.drawString(100, 680, f"Status: {booking.status}")
    p.drawString(100, 650, f"Total Fare: ₹{booking.total_price}")

    y = 620
    for passenger in booking.passengers.all():
        p.drawString(100, y, f"{passenger.name} | Age: {passenger.age} | Seat: {passenger.seat_number} | Coach: {passenger.coach}")
        y -= 20

    qr_data = f"PNR: {booking.pnr}\nTrain: {booking.train.name}\nDate: {booking.date}\nStatus: {booking.status}"
    qr = qrcode.make(qr_data)
    qr_buffer = BytesIO()
    qr.save(qr_buffer, format='PNG')
    qr_buffer.seek(0)
    p.drawImage(ImageReader(qr_buffer), 400, 650, width=120, height=120)
    p.save()
    buffer.seek(0)

    # Send Email
    try:
        email = EmailMessage(
            subject="Your Train Ticket",
            body=f"Hello {booking.user.username},\n\nYour ticket is attached.\nPNR: {booking.pnr}",
            from_email="yourgmail@gmail.com",
            to=[booking.email],
        )
        email.attach(f"ticket_{booking.pnr}.pdf", buffer.read(), "application/pdf")
        email.send(fail_silently=True)
    except Exception:
        pass

    return Response({
        "message": "Payment successful and ticket confirmed.",
        "booking": BookingSerializer(booking).data
    })


# 5. DASHBOARD KPIS & USER BOOKINGS
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def api_dashboard_data(request):
    today = now().date()
    bookings_today = Booking.objects.filter(date__gte=today)
    user_bookings = bookings_today.filter(user=request.user).select_related('train').prefetch_related('passengers')

    return Response({
        "kpis": {
            "active_trains": Train.objects.count(),
            "bookings_today": bookings_today.count(),
            "confirmed": bookings_today.filter(status="CONFIRMED").count(),
            "waiting": bookings_today.filter(status="WAITING").count(),
        },
        "user_bookings": BookingSerializer(user_bookings, many=True).data
    })


# 6. ALL USER BOOKINGS (Optional ?status=CONFIRMED or ?status=WAITING filter)
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def api_booking_list(request):
    status_filter = request.query_params.get('status')
    qs = Booking.objects.filter(user=request.user).select_related('train').prefetch_related('passengers')
    if status_filter:
        qs = qs.filter(status=status_filter.upper())
    return Response(BookingSerializer(qs, many=True).data)


# 7. CANCEL BOOKING
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def api_cancel_booking(request, booking_id):
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)
    booking.status = "CANCELLED"
    booking.save()
    return Response({"message": f"PNR {booking.pnr} cancelled.", "status": "CANCELLED"})


# 8. PNR STATUS LOOKUP
@api_view(['POST'])
@permission_classes([AllowAny])
def api_pnr_lookup(request):
    pnr = request.data.get('pnr', '').strip()
    booking = Booking.objects.filter(pnr=pnr).select_related('train').prefetch_related('passengers').first()
    if not booking:
        return Response({"error": "Invalid PNR number."}, status=status.HTTP_404_NOT_FOUND)
    return Response(BookingSerializer(booking).data)


# 9. DOWNLOAD ERS PDF TICKET
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def api_download_ticket(request, booking_id):
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="ticket_{booking.pnr}.pdf"'

    p = canvas.Canvas(response)
    p.drawString(100, 800, "IRCTC Ticket")
    p.drawString(100, 770, f"PNR: {booking.pnr}")
    p.drawString(100, 740, f"Train: {booking.train.name}")
    p.drawString(100, 710, f"Date: {booking.date}")
    p.drawString(100, 680, f"Status: {booking.status}")
    p.drawString(100, 650, f"Phone: {booking.phone}")

    y = 620
    for passenger in booking.passengers.all():
        p.drawString(100, y, f"{passenger.name} | Age: {passenger.age} | Seat: {passenger.seat_number}")
        y -= 20

    p.save()
    return response


# 10. GEMINI AI CHATBOT (Stateless for decoupled frontend)
@api_view(['POST'])
@permission_classes([AllowAny])
def api_chat_endpoint(request):
    question = request.data.get("question", "").strip()
    previous_id = request.data.get("previous_interaction_id")

    if not question or len(question) > 1000:
        return Response({"error": "Please enter a question up to 1000 characters."}, status=status.HTTP_400_BAD_REQUEST)

    result = ask_railway_ai(question, previous_interaction_id=previous_id)
    return Response({
        "answer": result["answer"],
        "interaction_id": result.get("interaction_id")
    })