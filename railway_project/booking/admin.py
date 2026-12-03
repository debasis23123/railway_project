from django.contrib import admin
from .models import Train, Station, TrainRoute, Booking, Passenger


class TrainRouteInline(admin.TabularInline):
    model = TrainRoute
    extra = 3


class PassengerInline(admin.TabularInline):
    model = Passenger
    extra = 0


@admin.register(Train)
class TrainAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'seats', 'price_per_km')
    search_fields = ('name',)
    inlines = [TrainRouteInline]


@admin.register(Station)
class StationAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'code')
    search_fields = ('name', 'code')


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ('pnr', 'user', 'train', 'date', 'seats_booked', 'status', 'total_price')
    list_filter = ('status', 'date', 'train')
    search_fields = ('pnr', 'user__username', 'email', 'phone')
    inlines = [PassengerInline]


@admin.register(Passenger)
class PassengerAdmin(admin.ModelAdmin):
    list_display = ('name', 'age', 'gender', 'coach', 'seat_number', 'booking')
    search_fields = ('name', 'booking__pnr')