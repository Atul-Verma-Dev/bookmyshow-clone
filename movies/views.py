from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count,Q
from django.db.models.functions import Round
from .models import Movie, Seat, Booking, Show, Review,SeatHold,Recently_Viewed,Genre,Language,City,Theater
from django.db import IntegrityError,transaction
from django.db.models import F, ExpressionWrapper, DateTimeField
from datetime import timedelta
import math



def get_watched_booking(user, movie):
    return Booking.objects.filter(
        user=user,
        show__movie=movie,
        show__start_time__lt=timezone.now(),
    ).first()


def recommended_movies_for_user(user, exclude_movie_id=None, limit=6):
    all_movies = Movie.objects.all()
    if exclude_movie_id is not None:
        all_movies = all_movies.exclude(id=exclude_movie_id)
    all_movies = all_movies.annotate(booking_count=Count('show__booking'))
    if user.is_authenticated:
        watched = Movie.objects.filter(show__booking__user=user)
        if exclude_movie_id is not None:
            watched = watched.exclude(id=exclude_movie_id)
        watched_genres = list(watched.values_list('genres__name', flat=True).distinct())
        recent_movie_ids = list(
            Recently_Viewed.objects.filter(user=user)
            .order_by('-viewed_at')
            .values_list('movie_id', flat=True)[:5]
        )
        recent_genres = list(
            Genre.objects.filter(movie__id__in=recent_movie_ids)
            .values_list('name', flat=True)
            .distinct()
        )
        if watched_genres or recent_genres:
            genres = recent_genres + [g for g in watched_genres if g not in recent_genres]
            movies = all_movies.filter(genres__in=genres).distinct()
            movies = movies.order_by('-release_date', '-booking_count')[:limit]
            return movies
    movies = all_movies.annotate(
        rating_count=Count('review__rating'),
        avg_rating=Round(Avg('review__rating'), 1),
    )
    movies = movies.order_by('-release_date', '-booking_count', '-rating_count', '-avg_rating')[:limit]
    return movies

# sort results by popularity, newest releases, rating, and ticket price
# filter them using genre, language, city, theater, release date, rating, and show timings
# search movies by title 


def movie_list(request):
    movies = Movie.objects.annotate(avg_rating=Round(Avg('review__rating'), 1))
    current_city     = request.GET.get('city')
    current_theater  = request.GET.get('theater')
    time_start = request.GET.get('time_start')
    time_end = request.GET.get('time_end')
    current_lang     = request.GET.get('lang')
    current_genres   = request.GET.getlist('genre')
    current_search   = request.GET.get('search')
    try:
        current_page = int(request.GET.get('page', '1'))
    except ValueError:
        current_page = 1
        msg = "Invalid Page Value"
        return render(request,'movies/movie_list.html',{'movies':movies,'error':msg})
    
    current_release_after = request.GET.get('release_after')
    current_min_rating = request.GET.get('min_rating')
    selected_sorts = request.GET.getlist('sort')
    page_maxima = 8

    def filter_helper(movies):
        if current_search:
            movies = movies.filter(name__icontains=current_search)
        if current_city:
            movies = movies.filter(show__screen__theater__city__name__icontains=current_city)
        if current_lang:
            movies = movies.filter(languages__in=[current_lang])
        if current_theater:
            movies = movies.filter(show__screen__theater__name__icontains=current_theater)
        if current_min_rating:
            movies = movies.exclude(avg_rating=None)
            movies = movies.filter(avg_rating__gte=current_min_rating)
        if current_release_after:
            movies = movies.filter(release_date__gte=current_release_after)
        if current_genres:
            movies = movies.filter(genres__in=current_genres)
        if time_start and time_end:
            movies = movies.filter(show__start_time__gte=time_start,show__start_time__lte=time_end)
        if time_start or time_end:
            if time_start:
                movies = movies.filter(show__start_time__gte=time_start)
            if time_end:
                movies = movies.filter(show__start_time__lte=time_end)
        return movies

    def sort_helper(movies):
        if selected_sorts != []:
            if 'popularity' in selected_sorts:
                movies = movies.annotate(booking_count=Count('show__booking'))
                movies = movies.annotate(rating_count=Count('review__rating'))
            sort_options = {
                'newest_release':('release_date',),'rating':('-avg_rating',),'ticket_price_asc':('show__price',),'ticket_price_des':('-show__price',),'popularity':('-rating_count','-booking_count',)
            }
            ordering = []
            for s in selected_sorts:
                if s in sort_options:
                    ordering.extend(sort_options[s])
            movies = movies.order_by(*ordering)
        else:
            movies = movies.order_by('name')

        return movies

    def page_helper(movies):
        movie_count = movies.count()
        if movie_count%8==0:
            movies_till_index = current_page*8
            movies_from_index = movies_till_index-8
            if movies_from_index<0:
                movies_from_index = 0
            movies = movies[movies_from_index:movies_till_index]
            return movies
        else:
            full_pages = math.floor(movie_count/8)
            if current_page<=full_pages:
                movies_till_index = current_page*8
                movies_from_index = movies_till_index-8
                if movies_from_index<0:
                    movies_from_index = 0
            else:
                movies_till_index = (movie_count%8)
                movies_from_index = full_pages*8
            movies = movies[movies_from_index:movies_till_index]
            return movies


    movies = filter_helper(movies)
    movies = sort_helper(movies).distinct()
    live_match_count = movies.count()
    page_count=math.ceil(live_match_count/8)
    movies = page_helper(movies)
    params = request.GET.copy()
    params.pop('page', None)
    query_string = params.urlencode()
    context = {
        'movies': movies,
        'live_match_count': live_match_count,
        'page_count': page_count,
        'current_page': current_page,
        'page_range': range(1, page_count + 1),
        'query_string': query_string,
        'genres': Genre.objects.all(),
        'languages': Language.objects.all(),
        'cities': City.objects.all(),
        'theaters': Theater.objects.all(),
        'selected_genres': current_genres,
        'selected_sorts': selected_sorts,
    }
    return render(request,'movies/movie_list.html',context)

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
    def release_expired_holds(show):
        SeatHold.objects.filter(show=show,expires_at__lte=timezone.now()).delete()
    if request.method == 'POST':
        release_expired_holds(shows)
        selected = request.POST.getlist('seats')
        ids = [int(x) for x in selected]
        booked_ids = set(Booking.objects.filter(show=shows).values_list('seat__id', flat=True))
        held_ids = set(SeatHold.objects.filter(show=shows, expires_at__gt=timezone.now()).exclude(user=request.user).values_list('seat__id', flat=True))
        for seat in seats: seat.is_booked = seat.id in booked_ids; seat.is_held = seat.id in held_ids
        if len(selected) != len(set(selected)):
            return render(request, 'movies/seat_selection.html', {'show': shows, 'seats': seats, 'error': 'Duplicate seat chosen.'})
        if not selected:
            return render(request, 'movies/seat_selection.html', {'show': shows, 'seats': seats, 'error': 'No seat selected'})
        hold_failed = False
        with transaction.atomic():
            locked = list(Seat.objects.select_for_update().filter(id__in=ids, screen=shows.screen).order_by('id'))   
            if len(locked) != len(set(ids)):
                msg = 'Invalid Seat Selected'
                return render(request,'movies/seat_selection.html',{'error':msg, 'seats': seats})
            booked_ids = set(Booking.objects.filter(show=shows).values_list('seat__id', flat=True))
            already_booked = []
            for id in locked:
                if id in booked_ids:
                    already_booked.append(id)
            if already_booked:
                already_booked_seat_numbers = Seat.objects.in_bulk(already_booked)
                msg = "Some selected seats are already booked"
                return render(request,'movies/seat_selection.html',{'already_booked_seats':already_booked_seat_numbers,'error':msg, 'seats': seats})
            live_holds = SeatHold.objects.filter(show=shows, seat__in=locked, expires_at__gt=timezone.now()).exclude(user=request.user)
            if live_holds.exists():
                held_seats = live_holds.values_list('seat__seat_number', flat=True)
                msg = "Seats are already held by another user"
                return render(request,'movies/seat_selection.html',{'error':msg,'held_seats':held_seats, 'seats': seats})
            SeatHold.objects.filter(show=shows, user=request.user).delete()
            SeatHold.objects.filter(seat__in=locked, expires_at__lte=timezone.now()).delete()
            holds = [SeatHold(seat=s, show=shows, user=request.user) for s in locked]
            try:
                SeatHold.objects.bulk_create(holds)
            except IntegrityError:
                hold_failed = True
        if hold_failed:
            msg = "Seats are already held by another user"
            return render(request,'movies/seat_selection.html',{'error':msg, 'seats': seats})
        messages.success(request, 'Seats held for 2 minutes.')
        return redirect('movie_detail',show_id=shows.movie.id)  
    else:
        booked_ids = set(Booking.objects.filter(show=shows).values_list('seat__id', flat=True))
        held_ids = set(SeatHold.objects.filter(show=shows, expires_at__gt=timezone.now()).exclude(user=request.user).values_list('seat__id', flat=True))
        for seat in seats: seat.is_booked = seat.id in booked_ids; seat.is_held = seat.id in held_ids
        release_expired_holds(shows)
        msg = "Method not allowed"
        return render(request,'movies/seat_selection.html',{'error':msg,'seats':seats})


def movie_detail(request, movie_id):
    movie = get_object_or_404(Movie.objects.prefetch_related('images'), id=movie_id)
    if request.user.is_authenticated:
        movies = Movie.objects.filter(show__booking__user=request.user).distinct().exclude(id=movie_id)
        Recently_Viewed.objects.update_or_create(
            user=request.user,
            movie=movie,
            defaults={'viewed_at': timezone.now()}
        )
    else:
        movies = Movie.objects.exclude(id=movie_id)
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

    
    recommended_movies = recommended_movies_for_user(request.user, exclude_movie_id=movie_id)

    return render(
        request,
        'movies/movie_detail.html',
        {
            'recommended_movies':recommended_movies,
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
        

