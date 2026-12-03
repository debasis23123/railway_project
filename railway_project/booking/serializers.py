from rest_framework import serializers
from .models import Train, TrainRoute, Booking, Passenger

class TrainRouteSerializer(serializers.ModelSerializer):
    station_id = serializers.IntegerField(source='station.id', read_only=True)
    station_name = serializers.CharField(source='station.name', read_only=True)
    station_code = serializers.CharField(source='station.code', read_only=True)

    class Meta:
        model = TrainRoute
        fields = ['station_id', 'station_name', 'station_code', 'stop_order', 'km_from_origin']

class TrainSerializer(serializers.ModelSerializer):
    routes = TrainRouteSerializer(many=True, read_only=True)

    class Meta:
        model = Train
        fields = ['id', 'name', 'seats', 'price_per_km', 'routes']

class PassengerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Passenger
        fields = ['id', 'name', 'age', 'gender', 'seat_number']

class BookingSerializer(serializers.ModelSerializer):
    train_name = serializers.CharField(source='train.name', read_only=True)
    passengers = PassengerSerializer(many=True, read_only=True)

    class Meta:
        model = Booking
        fields = [
            'id', 'pnr', 'train', 'train_name', 'date',
            'seats_booked', 'status', 'total_price', 'phone', 'email', 'passengers'
        ]