from django.db import models
from django.contrib.auth.models import User 
from django.core.exceptions import ValidationError
from datetime import timedelta
from django.utils import timezone


class Genre(models.Model):
    name = models.CharField(max_length=255)
    def __str__(self):
        return self.name


class Cast(models.Model):
    name = models.CharField(max_length=255)
    def __str__(self):
        return self.name

class Language(models.Model):
    name = models.CharField(max_length=255)
    def __str__(self):
        return self.name

# class Image_urls(models.Model): for later use
#     name = models.TextField(max_length=255)
#     def __str__(self):
#         return self.name

class Age_certification(models.TextChoices):
    U = "U","Universal"
    UA = "UA","Parental Control"
    A = "A","Adults Only"  


class Transaction_status(models.TextChoices):
    S = 'S','Success'
    F = 'F','Failed'
    C = 'C','Cancelled'
    R = 'R','Refunded'
    CC = 'CC','Created'

class Movie(models.Model):
    name= models.CharField(max_length=255) 
    age_certificate = models.CharField(max_length=10,choices=Age_certification.choices,default=Age_certification.U)
    trailer_url = models.URLField()
    genres = models.ManyToManyField(Genre)
    languages = models.ManyToManyField(Language)
    cast = models.ManyToManyField(Cast)
    release_date = models.DateField()
    duration_minutes = models.IntegerField()
    image= models.ImageField(upload_to="movies/")
    rating = models.DecimalField(max_digits=3,decimal_places=1)
    description= models.TextField(blank=True,null=True) # optional

    def __str__(self):
        return self.name

class MovieImage(models.Model):
    movie = models.ForeignKey(Movie, related_name='images',on_delete=models.CASCADE)
    image = models.ImageField(upload_to='movies/posters/')
    caption = models.CharField(max_length=255, blank=True)

    def __str__(self):
        return f'{self.movie.name} has {self.image}'

class City(models.Model):
    name = models.CharField(max_length=255)
    def __str__(self):
        return self.name

class Theater(models.Model):
    name = models.CharField(max_length=255)
    city = models.ForeignKey(City,on_delete=models.CASCADE)

    def __str__(self):
        return self.name

class Screen(models.Model):
    name = models.CharField(max_length=255)
    theater = models.ForeignKey(Theater,on_delete=models.CASCADE)
    def __str__(self):
        return self.name  

class Show(models.Model):
    movie = models.ForeignKey(Movie,on_delete=models.PROTECT)  
    screen = models.ForeignKey(Screen,on_delete=models.CASCADE)
    start_time = models.DateTimeField()
    price = models.DecimalField(max_digits=6,decimal_places=2)
    def clean(self):
        end = self.start_time+timedelta(minutes=self.movie.duration_minutes+30)
        others = Show.objects.filter(screen = self.screen).select_related("movie").exclude(pk=self.pk)
        for other in others:
            other_end = other.start_time+timedelta(minutes=other.movie.duration_minutes+30)
            if self.start_time<other_end and other.start_time<end:
                raise ValidationError("Overlap detected.kindly fix it")

    def __str__(self):
        return f'{self.movie.name} at {self.start_time}'

class Seat(models.Model):
    screen = models.ForeignKey(Screen,on_delete=models.CASCADE,related_name='seats')
    seat_number = models.CharField(max_length=10)
    def __str__(self):
        return f'{self.seat_number} at {self.screen.name}'  

class Booking_Status(models.TextChoices):
    X = 'X','Failed'
    P = 'P','Pending'
    C = 'C','Confirmed'

class Booking(models.Model):
    user=models.ForeignKey(User,on_delete=models.PROTECT)
    seat=models.ManyToManyField(Seat)
    show=models.ForeignKey(Show,on_delete=models.PROTECT)
    price = models.DecimalField(max_digits=6, decimal_places=2)
    booked_at=models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=10,choices=Booking_Status.choices,default=Booking_Status.P)
    def __str__(self):
       return f'Booking by{self.user.username} for {self.show} at {self.booked_at}'


class Review(models.Model):
    user = models.ForeignKey(User,on_delete=models.PROTECT)
    movie = models.ForeignKey(Movie,on_delete=models.PROTECT)
    rating = models.PositiveSmallIntegerField()
    comment = models.TextField(blank=True,null=True)
    created_date = models.DateTimeField(auto_now_add=True)
    booking = models.ForeignKey(Booking,null=True,blank=True,on_delete=models.CASCADE,related_name='reviews')
    report_count = models.IntegerField(default=0)
    is_reported = models.BooleanField(default=False)
    report_note = models.TextField(blank=True, null=True)
    def __str__(self):
        return f'{self.user} has given {self.rating} and said {self.comment} for {self.movie}'


class SeatHold(models.Model):
    seat = models.ForeignKey(Seat,on_delete=models.CASCADE)
    show = models.ForeignKey(Show,on_delete=models.CASCADE)
    user = models.ForeignKey(User,on_delete=models.CASCADE)
    created_at = models.DateTimeField(default=timezone.now)
    def get_expiry_time():
        return timezone.now() + timedelta(minutes=2)
    expires_at = models.DateTimeField(default=get_expiry_time)
    class Meta:
        indexes=[
            models.Index(fields=['expires_at'])
        ]
        constraints = [
        models.UniqueConstraint(fields=['seat', 'show'], name='unique_hold_seat_show')
        ]
    def __str__(self):
        return f'user:{self.user} is holding {self.seat} for {self.show} until {self.expires_at}'

class Recently_Viewed(models.Model):
    user = models.ForeignKey(User,on_delete=models.CASCADE)
    movie = models.ForeignKey(Movie,on_delete=models.CASCADE)
    viewed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'movie'],
                name='unique_user_movie_view'
            )
        ]

    def __str__(self):
        return f'{self.user} recently viewed {self.movie} at {self.viewed_at}'


class Payment(models.Model):
    user = models.ForeignKey(User,on_delete=models.PROTECT)
    show = models.ForeignKey(Show,on_delete=models.PROTECT)
    booking = models.ForeignKey(Booking,on_delete=models.PROTECT)
    Order_ID = models.CharField(max_length=64,null=True)
    Payment_ID = models.CharField(max_length=64,unique=True,null=True,blank=True)
    status = models.CharField(max_length=10,choices=Transaction_status.choices)
    seats = models.ManyToManyField(Seat)
    created_at = models.DateTimeField(default=timezone.now)
    amount = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f'{self.user} made a transaction for {self.show} having Payment_ID as {self.Payment_ID} at {self.created_at},current status:{self.status}'

