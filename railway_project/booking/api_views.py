import os
from django.contrib.auth.models import User
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from google import genai

from .models import Train, TrainRoute, Booking, Passenger
from .notifications import generate_ticket_pdf, send_ticket_email, send_ticket_sms


# 1. POST /api/register/
@api_view(['POST'])
@permission_classes([AllowAny])
def api_register(request):
    username = request.data.get('username', '').strip()
    email = request.data.get('email', '').strip()
    password = request.data.get('password', '')

    if not username or not password:
        return Response({'error': 'Username and password are required.'}, status=status.HTTP_400_BAD_REQUEST)

    if User.objects.filter(username=username).exists():
        return Response({'username': 'Username already exists.'}, status=status.HTTP_400_BAD_REQUEST)

    User.objects.create_user(username=username, email=email, password=password)
    return Response({'message': 'Registered successfully!'}, status=status.HTTP_201_CREATED)


# 2. GET /api/trains/
@api_view(['GET'])
@permission_classes([AllowAny])
def api_train_list(request):
    trains = Train.objects.prefetch_related('routes__station').all()
    data = [
        {
            'id': t.id,
            'train_number': f'128{t.id:02d}',
            'name': t.name,
            'train_name': t.name,
            'source': getattr(t, 'source', ''),
            'destination': getattr(t, 'destination', ''),
            'distance_km': getattr(t, 'distance', 0),
            'price_per_km': t.price_per_km,
            'seats': t.seats,
            'available_seats': t.seats,
            'routes': [
                {
                    'station_id': r.station.id,
                    'station_name': r.station.name,
                    'station_code': r.station.code,
                    'stop_order': r.stop_order,
                    'km_from_origin': r.km_from_origin,
                }
                for r in t.routes.all()
            ],
        }
        for t in trains
    ]
    return Response(data, status=status.HTTP_200_OK)


# 3. GET /api/bookings/
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def api_booking_list(request):
    bookings = (
        Booking.objects.filter(user=request.user)
        .select_related('train')
        .prefetch_related('passengers')
        .order_by('-id')
    )
    data = [
        {
            'id': b.id,
            'pnr': b.pnr,
            'train_name': b.train.name,
            'source': getattr(b.train, 'source', ''),
            'destination': getattr(b.train, 'destination', ''),
            'date': str(b.date),
            'seats_booked': b.seats_booked,
            'status': b.status,
            'total_price': b.total_price,
            'passengers': [
                {
                    'name': p.name,
                    'age': p.age,
                    'gender': p.gender,
                    'coach': p.coach,
                    'seat_number': p.seat_number,
                }
                for p in b.passengers.all()
            ],
        }
        for b in bookings
    ]
    return Response(data, status=status.HTTP_200_OK)


# 4. POST /api/bookings/create/ -> Creates booking with class-wise fare, allocates seats, sends PDF Email & SMS
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def api_create_booking(request):
    train_id = request.data.get('train_id') or request.data.get('route') or request.data.get('train')
    source_id = request.data.get('source_id')
    dest_id = request.data.get('dest_id')
    journey_date = request.data.get('date') or request.data.get('journey_date')
    phone = request.data.get('phone', '').strip() or '9999999999'
    email = (request.data.get('email') or request.user.email or '').strip()
    travel_class = str(
        request.data.get('travel_class') or request.data.get('seat_class') or 'SL'
    ).strip().upper()
    passengers = request.data.get('passengers', [])

    if not passengers:
        return Response({'error': 'At least one passenger is required.'}, status=status.HTTP_400_BAD_REQUEST)

    train = get_object_or_404(Train, pk=train_id)
    seats_needed = len(passengers)

    if train.seats < seats_needed:
        return Response({'error': f'Only {train.seats} seats left.'}, status=status.HTTP_400_BAD_REQUEST)

    class_multipliers = {
        'SL': 0.5,
        '3A': 1.0,
        '2A': 2.0,
        '1A': 3.0,
    }
    multiplier = class_multipliers.get(travel_class, 0.5)

    if source_id and dest_id:
        src_route = get_object_or_404(TrainRoute, train=train, station_id=source_id)
        dst_route = get_object_or_404(TrainRoute, train=train, station_id=dest_id)
        distance = abs(dst_route.km_from_origin - src_route.km_from_origin)
        if distance <= 0:
            return Response(
                {'error': 'Origin and destination cannot be the same.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        total_price = round(distance * float(train.price_per_km) * multiplier * seats_needed, 2)
    else:
        submitted_fare = float(request.data.get('total_fare') or request.data.get('total_price') or 0)
        if submitted_fare > 0:
            total_price = round(submitted_fare, 2)
        else:
            fallback_km = float(getattr(train, 'distance', 100) or 100)
            total_price = round(fallback_km * float(train.price_per_km) * multiplier * seats_needed, 2)

    coach_map = {'SL': 'S1', '3A': 'B2', '2A': 'A1', '1A': 'H1'}
    coach_code = coach_map.get(travel_class, 'S1')

    with transaction.atomic():
        booking = Booking.objects.create(
            user=request.user,
            train=train,
            date=journey_date,
            seats_booked=seats_needed,
            status='CONFIRMED',
            phone=phone,
            email=email,
            total_price=total_price,
        )
        # Ensure Booking.save() cannot overwrite the class-multiplied fare
        Booking.objects.filter(pk=booking.pk).update(total_price=total_price)
        booking.total_price = total_price

        for idx, p in enumerate(passengers, start=1):
            Passenger.objects.create(
                booking=booking,
                name=p.get('name'),
                age=int(p.get('age')),
                gender=p.get('gender', 'Male'),
                coach=coach_code,
                seat_number=str(train.seats - idx + 1),
            )

        train.seats -= seats_needed
        train.save()

    pdf_bytes = generate_ticket_pdf(booking)
    email_sent = send_ticket_email(booking, pdf_bytes)
    sms_sent = send_ticket_sms(booking)

    return Response(
        {
            'id': booking.pk,
            'pnr': booking.pnr,
            'travel_class': travel_class,
            'status': booking.status,
            'total_price': booking.total_price,
            'notifications': {
                'email_sent': email_sent,
                'email_to': booking.email,
                'sms_sent': sms_sent,
                'sms_to': booking.phone,
            },
            'booking': {
                'id': booking.pk,
                'pnr': booking.pnr,
                'travel_class': travel_class,
                'status': booking.status,
                'total_price': booking.total_price,
            },
        },
        status=status.HTTP_201_CREATED,
    )


# 5. POST /api/bookings/<int:booking_id>/pay/
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def api_process_payment(request, booking_id):
    booking = get_object_or_404(Booking, pk=booking_id, user=request.user)
    if booking.status == 'CANCELLED':
        return Response({'error': 'Cannot pay for a cancelled booking.'}, status=status.HTTP_400_BAD_REQUEST)

    booking.status = 'CONFIRMED'
    booking.save()
    return Response(
        {
            'message': 'Payment processed successfully.',
            'pnr': booking.pnr,
            'status': booking.status,
            'total_price': booking.total_price,
        },
        status=status.HTTP_200_OK,
    )


# 6. POST /api/bookings/<int:booking_id>/cancel/
@api_view(['POST'])
@permission_classes([IsAuthenticated])
def api_cancel_booking(request, booking_id):
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)
    if booking.status != 'CANCELLED':
        booking.status = 'CANCELLED'
        booking.save()
        booking.train.seats += booking.seats_booked
        booking.train.save()
    return Response({'message': 'Ticket cancelled.', 'pnr': booking.pnr, 'status': booking.status})


# 7. GET /api/bookings/<int:booking_id>/download/ -> Returns real ERS PDF file
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def api_download_ticket(request, booking_id):
    booking = get_object_or_404(Booking, id=booking_id, user=request.user)
    pdf_bytes = generate_ticket_pdf(booking)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="IRCTC_Ticket_{booking.pnr}.pdf"'
    return response


# 8. GET /api/dashboard/
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def api_dashboard_data(request):
    all_bookings = Booking.objects.all()
    user_bookings = (
        Booking.objects.filter(user=request.user)
        .select_related('train')
        .prefetch_related('passengers')
        .order_by('-id')
    )

    return Response(
        {
            'username': request.user.username,
            'email': request.user.email,
            'kpis': {
                'active_trains': Train.objects.count(),
                'bookings_today': all_bookings.count(),
                'confirmed': all_bookings.filter(status='CONFIRMED').count(),
                'waiting': all_bookings.filter(status='WAITING').count(),
            },
            'user_bookings': [
                {
                    'id': b.id,
                    'pnr': b.pnr,
                    'train_name': b.train.name,
                    'date': str(b.date),
                    'seats_booked': b.seats_booked,
                    'status': b.status,
                    'total_price': b.total_price,
                }
                for b in user_bookings
            ],
        }
    )


# 9. GET /api/pnr/?pnr=XXXXXXXXXX (or POST {"pnr": "..."})
@api_view(['GET', 'POST'])
@permission_classes([AllowAny])
def api_pnr_lookup(request):
    pnr = (request.query_params.get('pnr') or request.data.get('pnr', '')).strip().upper()
    if not pnr:
        return Response({'detail': 'Please provide a PNR number.'}, status=status.HTTP_400_BAD_REQUEST)

    booking = get_object_or_404(Booking, pnr=pnr)
    first_coach = booking.passengers.first().coach if booking.passengers.exists() else 'SL'
    coach_to_class = {'S1': 'SL', 'B2': '3A', 'A1': '2A', 'H1': '1A'}
    travel_class = coach_to_class.get(first_coach, first_coach)

    return Response(
        {
            'pnr': booking.pnr,
            'train_name': booking.train.name,
            'source': getattr(booking.train, 'source', ''),
            'destination': getattr(booking.train, 'destination', ''),
            'date': str(booking.date),
            'journey_date': str(booking.date),
            'travel_class': travel_class,
            'total_fare': f"{booking.total_price:.2f}",
            'status': booking.status,
            'passengers': [
                {
                    'name': p.name,
                    'age': p.age,
                    'gender': p.gender,
                    'status': f"{booking.status} / {p.coach} / {p.seat_number}",
                }
                for p in booking.passengers.all()
            ],
        }
    )


# 10. POST /api/chat/
@api_view(['POST'])
@permission_classes([AllowAny])
def api_chat_endpoint(request):
    user_message = (request.data.get('message') or request.data.get('question') or '').strip()
    if not user_message:
        return Response(
            {
                'reply': 'Ask me anything about trains, routes, or PNR.',
                'answer': 'Ask me anything about trains, routes, or PNR.',
            }
        )

    api_key = os.getenv('GEMINI_API_KEY')
    if not api_key:
        return Response(
            {
                'reply': 'GEMINI_API_KEY is not configured in Django.',
                'answer': 'GEMINI_API_KEY is not configured in Django.',
            }
        )

    try:
        client = genai.Client(api_key=api_key)
        res = client.models.generate_content(
            model='gemini-3.5-flash-lite',
            contents=f"You are RailFlow AI, an Indian Railways assistant. Keep answers brief.\nUser: {user_message}",
        )
        return Response({'reply': res.text, 'answer': res.text})
    except Exception as e:
        return Response(
            {'reply': f'AI error: {str(e)}', 'answer': f'AI error: {str(e)}'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


