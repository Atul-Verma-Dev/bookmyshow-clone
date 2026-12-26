from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count,Q
from django.db.models.functions import Round
from .models import Movie, Seat, Booking, Show, Review


def get_watched_booking(user, movie):
    return Booking.objects.filter(
        user=user,
        show__movie=movie,
        show__start_time__lt=timezone.now(),
    ).first()


def movie_list(request):
    movies = Movie.objects.annotate(avg_rating=Round(Avg('review__rating'), 1))
    search_query = request.GET.get('search')
    if search_query:
        movies = movies.filter(name__icontains=search_query)
    return render(request,'movies/movie_list.html',{'movies':movies})

def theater_list(request,movie_id):
    movie = get_object_or_404(Movie,id=movie_id)
    shows = Show.objects.filter(movie=movie).select_related('screen__theater').order_by('screen__theater__name', 'start_time')
    grouped = {}
    for show in shows:
        grouped.setdefault(show.screen.theater, []).append(show)
    return render(request,'movies/theater_list.html',{'movie':movie,'grouped':grouped})



@login_required(login_url='/login/')
def book_seats(request,show_id):
    shows=get_object_or_404(Show,id=show_id)
    seats=Seat.objects.filter(screen=shows.screen)
    if request.method == 'POST':
        selected = request.POST.getlist('seats')
        if len(selected) != len(set(selected)):
            return render(request, 'movies/seat_selection.html', {'show': shows, 'seats': seats, 'error': 'Duplicate seat chosen.'})
        if not selected:
            return render(request, 'movies/seat_selection.html', {'show': shows, 'seats': seats, 'error': 'No seat selected'})
        booked_ids = set(Booking.objects.filter(show=shows).values_list('seat__id', flat=True))
        chosen_seats = []
        errors = []

        for seat_id in selected:
            if seat_id in booked_ids:
                s = Seat.objects.get(id=seat_id)
                errors.append(s.seat_number) 
                continue
            seat = get_object_or_404(Seat, id=seat_id, screen=shows.screen)
            chosen_seats.append(seat)

        if errors:
            msg = "The following seats are already booked: " + ", ".join(errors)
            return render(request, 'movies/seat_selection.html', {'show': shows, 'seats': seats, 'error': msg})

        if not chosen_seats:
            return render(request, 'movies/seat_selection.html', {'show': shows, 'seats': seats, 'error': 'No valid seat selected'})
        booking = Booking.objects.create(
            user=request.user,
            show=shows,
            price=shows.price * len(chosen_seats)
        )
        booking.seat.set(chosen_seats)
        return redirect('profile')


def movie_detail(request, movie_id):
    movie = get_object_or_404(Movie.objects.prefetch_related('images'), id=movie_id)
    poster = movie.image
    if not poster:
        first = movie.images.first()
        poster = first.image if first else None
    similar_movies = (Movie.objects.filter(Q(genres__in=movie.genres.all())|Q(languages__in=movie.languages.all()))).exclude(pk=movie.pk).distinct().order_by('-rating')[:6]
    trending_movies = (Movie.objects.annotate(booking_count=Count('show__booking'))).order_by('-booking_count')[:6]
    Recently_Released = (Movie.objects.filter(release_date__lte = timezone.now().date())).order_by('-release_date')[:6]
    avg_data = Review.objects.filter(movie=movie).aggregate(
        avg=Round(Avg('rating'), 1),
        count=Count('id'),
    )
    average_rating = avg_data.get('avg')
    review_count = avg_data.get('count') or 0

    reviews = (
        Review.objects.filter(movie=movie)
        .order_by('-created_date')
        .select_related('user')
    )
    reviewed_user_ids = set()
    for review in reviews:
        if get_watched_booking(review.user, movie):
            reviewed_user_ids.add(review.user_id)

    embed_id = (movie.trailer_url or "").strip()
    if "youtu.be" in embed_id:
        embed_id = embed_id.split("/").pop().split("?")[0]
    elif "youtube" in embed_id and "v=" in embed_id:
        embed_id = embed_id.split("v=", 1)[1].split("&")[0]
    elif "embed" in embed_id:
        embed_id = embed_id.rstrip("/").split("/").pop()
    else:
        embed_id = ""

    user_review = None
    can_review = False
    if request.user.is_authenticated:
        user_review = Review.objects.filter(movie=movie, user=request.user).first()
        can_review =  not user_review

    return render(
        request,
        'movies/movie_detail.html',
        {
            'movie': movie,
            'embed_id': embed_id,
            'reviews': reviews,
            'average_rating': average_rating,
            'review_count': review_count,
            'reviewed_user_ids': reviewed_user_ids,
            'user_review': user_review,
            'can_review': can_review,
            'similar_movies':similar_movies,
            'recent_movies':Recently_Released,
            'trending_movies':trending_movies,
            'poster': poster,
        },
    )


@login_required(login_url='/login/')
def movie_review(request, movie_id):
    movie = get_object_or_404(Movie, id=movie_id)

    existing_review = Review.objects.filter(movie=movie, user=request.user).first()

    if request.method == 'POST':
        rating_raw = request.POST.get('rating')
        comment = request.POST.get('comment', '').strip()

        if existing_review:
            if not rating_raw:
                messages.error(request, 'Please choose a rating.')
                return redirect('movie_detail', movie_id=movie.id)

            try:
                rating_value = int(rating_raw)
            except ValueError:
                messages.error(request, 'Invalid rating value.')
                return redirect('movie_detail', movie_id=movie.id)

            if rating_value < 1 or rating_value > 5:
                messages.error(request, 'Rating must be between 1 and 5.')
                return redirect('movie_detail', movie_id=movie.id)

            existing_review.rating = rating_value
            existing_review.comment = comment or None
            existing_review.booking = get_watched_booking(request.user,movie)
            existing_review.save()
            messages.success(request, 'Your review was updated.')
            return redirect('movie_detail', movie_id=movie.id)
        
        if not rating_raw:
            messages.error(request, 'Please choose a rating.')
            return redirect('movie_detail', movie_id=movie.id)

        try:
            rating_value = int(rating_raw)
        except ValueError:
            messages.error(request, 'Invalid rating value.')
            return redirect('movie_detail', movie_id=movie.id)

        if rating_value < 1 or rating_value > 5:
            messages.error(request, 'Rating must be between 1 and 5.')
            return redirect('movie_detail', movie_id=movie.id)
        booking=get_watched_booking(request.user,movie)
        review = Review.objects.create(
            user=request.user,
            movie=movie,
            rating=rating_value,
            comment=comment or None,
            booking=booking,
        )
        messages.success(request, 'Your review was submitted.')
        return redirect('movie_detail', movie_id=movie.id)

    return redirect('movie_detail', movie_id=movie.id)


@login_required
def report_flow(request,movie_id):
    movie = get_object_or_404(Movie,id=movie_id)
    if request.method == 'POST':
        review_id = request.POST.get('review_id')
        note=request.POST.get('report_note', '').strip()
        try:
            review=Review.objects.get(id=review_id)
            review.report_note = note
            review.is_reported = True
            review.report_count += 1
            review.save()
            messages.success(request,'Your report is submitted.We will look after it.Thank You')
            return redirect('movie_detail',movie_id=movie.id)
        except Review.DoesNotExist:
            messages.error(request,"review does not exist")
            return redirect('movie_detail',movie_id=movie.id)
    else:
        messages.error(request,"Method not allowed")
        return redirect('movie_detail',movie_id=movie.id)
        

