from django.contrib import admin
from .models import Genre, Cast, Language, Movie, City, Theater, Screen, Show, Seat, Booking,Review,MovieImage,SeatHold

class ScreenInline(admin.TabularInline):
    model=Screen
    extra=0

class SeatInline(admin.TabularInline):
    model = Seat
    extra = 0

class MovieImageInline(admin.TabularInline):
    model = MovieImage
    extra = 1

@admin.register(Movie)
class MovieAdmin(admin.ModelAdmin):
    list_display = ['name', 'age_certificate','release_date','duration_minutes','description']
    search_fields = ['name']
    list_filter = ['genres','languages','age_certificate']
    inlines = [MovieImageInline]

@admin.register(MovieImage)
class MovieImageAdmin(admin.ModelAdmin):
    list_display = ['image','caption']

@admin.register(Theater)
class TheaterAdmin(admin.ModelAdmin):
    list_display = ['name', 'city']
    search_fields = ['name']
    list_filter = ['city']
    inlines = [ScreenInline]

@admin.register(Seat)
class SeatAdmin(admin.ModelAdmin):
    list_display = ['screen', 'seat_number']
    list_filter = ['screen']

@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ['user','show','price','booked_at']
    list_filter = ['show']

@admin.register(Genre)
class GenreAdmin(admin.ModelAdmin):
    list_display = ['name']
    search_fields = ['name']

@admin.register(Cast)
class CastAdmin(admin.ModelAdmin):
    list_display = ['name']

@admin.register(Language)
class LangAdmin(admin.ModelAdmin):
    list_display = ['name']

@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    list_display = ['name']
    search_fields = ['name']

@admin.register(Screen)
class ScreenAdmin(admin.ModelAdmin):
    list_display = ['name','theater']
    list_filter = ['theater']
    inlines = [SeatInline]

@admin.register(Show)
class ShowAdmin(admin.ModelAdmin):
    list_display = ['movie','screen','start_time','price']
    search_fields = ['movie__name']

@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ['movie','rating','is_reported','report_count','report_note']


@admin.register(SeatHold)
class SeatHoldAdmin(admin.ModelAdmin):
    list_display = ['seat','show','user','expires_at','created_at']