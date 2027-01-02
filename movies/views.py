from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count,Q
from django.db.models.functions import Round
from .models import Movie, Seat, Booking, Show, Review,SeatHold,Recently_Viewed,Genre,Language,City,Theater,Payment,Transaction_status,Booking_Status
from django.db import IntegrityError,transaction
import math
import razorpay
from django.conf import settings
from django.http import HttpResponse    
from django.views.decorators.csrf import csrf_exempt
import json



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
        booked_ids = set(Booking.objects.filter(show=shows,status=Booking_Status.C).values_list('seat__id', flat=True))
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
                return render(request,'movies/seat_selection.html',{'error':msg, 'seats': seats,'show':shows})
            booked_ids = set(Booking.objects.filter(show=shows,status=Booking_Status.C).values_list('seat__id', flat=True))
            already_booked = []
            for id in locked:
                if id in booked_ids:
                    already_booked.append(id)
            if already_booked:
                already_booked_seat_numbers = Seat.objects.in_bulk(already_booked)
                msg = "Some selected seats are already booked"
                return render(request,'movies/seat_selection.html',{'already_booked_seats':already_booked_seat_numbers,'error':msg, 'seats': seats,'show':shows})
            live_holds = SeatHold.objects.filter(show=shows, seat__in=locked, expires_at__gt=timezone.now()).exclude(user=request.user)
            if live_holds.exists():
                held_seats = live_holds.values_list('seat__seat_number', flat=True)
                msg = "Seats are already held by another user"
                return render(request,'movies/seat_selection.html',{'error':msg,'held_seats':held_seats, 'seats': seats,'show':shows})
            SeatHold.objects.filter(show=shows, user=request.user).delete()
            SeatHold.objects.filter(seat__in=locked, expires_at__lte=timezone.now()).delete()
            holds = [SeatHold(seat=s, show=shows, user=request.user) for s in locked]
            try:
                SeatHold.objects.bulk_create(holds)
            except IntegrityError:
                hold_failed = True
        if hold_failed:
            msg = "Seats are already held by another user"
            return render(request,'movies/seat_selection.html',{'error':msg, 'seats': seats,'show':shows})
        messages.success(request, 'Seats held for 2 minutes.')
        return redirect('order',show_id = shows.id)
    else:
        booked_ids = set(Booking.objects.filter(show=shows,status=Booking_Status.C).values_list('seat__id', flat=True))
        held_ids = set(SeatHold.objects.filter(show=shows, expires_at__gt=timezone.now()).exclude(user=request.user).values_list('seat__id', flat=True))
        for seat in seats: seat.is_booked = seat.id in booked_ids; seat.is_held = seat.id in held_ids
        release_expired_holds(shows)
        msg = request.GET.get('error', '')
        return render(request,'movies/seat_selection.html',{'error':msg,'seats':seats,'show':shows})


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
        
@login_required(login_url='/login/')
def Order(request,show_id):
    show = get_object_or_404(Show,id=show_id)
    seats=Seat.objects.filter(screen=show.screen)
    def release_expired_holds(show):
        SeatHold.objects.filter(show=show,expires_at__lte=timezone.now()).delete()
    if request.method == 'POST':
        release_expired_holds(show)
        selected_seats = SeatHold.objects.filter(user=request.user,expires_at__gte=timezone.now(),show=show)
        ids = list(selected_seats.values_list('seat_id', flat=True))
        if not ids:
            msg = "Error:No Selected Seats Found"
            return render(request,'movies/seat_selection.html',{'error':msg, 'seats': seats,"show":show})
        else:
            selected_seats.values_list('seat_id', flat=True)
            booked_ids = set(Booking.objects.filter(show=show,status=Booking_Status.C).values_list('seat__id', flat=True))
            held_ids = set(SeatHold.objects.filter(show=show, expires_at__gt=timezone.now()).exclude(user=request.user).values_list('seat__id', flat=True))
            for seat in seats: seat.is_booked = seat.id in booked_ids; seat.is_held = seat.id in held_ids
            with transaction.atomic():
                locked = list(Seat.objects.select_for_update().filter(id__in=ids, screen=show.screen).order_by('id'))   
                if len(locked) != len(set(ids)):
                    msg = 'Invalid Seat Selected'
                    return render(request,'movies/seat_selection.html',{'error':msg,'seats':seats,"show":show})
                already_booked = []
                for id in locked:
                    if id.id in booked_ids:
                        already_booked.append(id)
                if already_booked:
                    already_booked_seat_numbers = Seat.objects.in_bulk(already_booked)
                    msg = "Some selected seats are already booked"
                    return render(request,'movies/seat_selection.html',{'already_booked_seats':already_booked_seat_numbers,'error':msg, 'seats': seats,"show":show})
                Hold_still_exists = SeatHold.objects.filter(user=request.user,show=show,seat__in=ids,expires_at__gt=timezone.now())
                if Hold_still_exists:
                    seat_count = len(selected_seats)
                    seat_price = show.price
                    total_amount = seat_count*seat_price
                    amount = (seat_count*seat_price)*100
                    booking = Booking.objects.create(
                        user=request.user,
                        show=show,
                        price=total_amount,
                        status = Booking_Status.P
                    )
                    booking.seat.set(locked)
                    payment = Payment.objects.create(
                        user=request.user,
                        show=show,
                        booking = booking,
                        Order_ID=None,
                        Payment_ID=None,
                        status=Transaction_status.CC,
                        amount=total_amount
                    )
                    payment.seats.set(locked)
            if Hold_still_exists:
                try:
                    client = razorpay.Client(
                    auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_SECRET_ID)
                    )
                    razorpay_order = client.order.create(data={
                    'amount': amount,
                    'currency': 'INR',
                    'receipt': f'booking_{payment.id}'
                    })

                    payment.Order_ID = razorpay_order['id']
                    payment.save(update_fields=['Order_ID'])
                    return render(request,'movies/order.html',{"payment":payment,"booking":booking,"show":show,"seats":locked,"amount":total_amount,"RAZORPAY_KEY_ID":settings.RAZORPAY_KEY_ID})
                except:
                    payment.status = Transaction_status.F
                    payment.save(update_fields=['status'])
                    booking.status = Booking_Status.X
                    booking.save(update_fields=['status'])
                    Hold_still_exists.delete()
                    msg = "Payment Failed.Try Again Later"
                    return render(request,'movies/seat_selection.html',{'error':msg, 'seats': seats,'show':show})
            else:
                msg = "Your seat hold expired. Please select seats again."
                return render(request,'movies/seat_selection.html',{'error':msg, 'seats': seats,'show':show})
    else:
        release_expired_holds(show)
        holds = SeatHold.objects.filter(user=request.user, show=show, expires_at__gt=timezone.now())
        if not holds.exists():
            return redirect("book_seats",show_id=show_id)
        else:
            held_seats = [h.seat for h in holds.select_related('seat')]
            total = holds.count() * show.price
            return render(request,"movies/order.html",{"show":show,"seats":held_seats,"amount":total,"error":None})


def confirm_payment(order_id, payment_id, amount,event):
    with transaction.atomic():
        if event == "payment.captured" or event == "order.paid":
            payment = Payment.objects.select_for_update().filter(Order_ID=order_id).first()
            if payment:
                if payment.status != Transaction_status.S:
                    if int(amount) == int(payment.amount * 100):
                        payment.status = Transaction_status.S
                        payment.Payment_ID = payment_id
                        payment.save(update_fields=['status','Payment_ID'])
                        payment.booking.status = Booking_Status.C
                        payment.booking.save(update_fields=['status'])
                        SeatHold.objects.filter(user=payment.user,show=payment.show).delete()
                        return True
                    else:
                        return False
                else:
                    return False
            else:
                return False
        elif event == "payment.failed":
            payment = Payment.objects.select_for_update().filter(Order_ID=order_id).first()
            if payment:
                if payment.status != Transaction_status.S:
                    payment.status = Transaction_status.F
                    payment.save(update_fields=['status'])
                    payment.booking.status = Booking_Status.X
                    payment.booking.save(update_fields=['status'])
                    SeatHold.objects.filter(user=payment.user,show=payment.show).delete()
                    return True
                else:
                    return False
            else:
                return False
        else:
            return False


@csrf_exempt
def razorpay_webhook(request):
    if request.method == "POST":
        body = request.body
        signature = request.headers.get("X-Razorpay-Signature")
        try:
            razorpay.utility.verify_webhook_signature(body.decode('utf-8'), signature, settings.RAZORPAY_WEBHOOK_SECRET)
        except razorpay.errors.SignatureVerificationError:
            return HttpResponse(status=400)
        try:
            data = json.loads(body)
            event = data.get('event')
        except Exception:
            return HttpResponse(status=200)
        try:
            payment_data = data['payload']['payment']['entity']
        except:
            return HttpResponse(status=200)
        payment_id = payment_data['id']
        order_id = payment_data['order_id']
        amount = payment_data['amount']
        confirm_payment(order_id,payment_id,amount,event)
        return HttpResponse(status=200)
    else:
        return HttpResponse(status=405)


@login_required(login_url="/login/")
def verify_payment(request):
    if request.method == 'POST':
        try:
            client = razorpay.Client(
                auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_SECRET_ID)
            )
            razorpay_order_id = request.POST.get('razorpay_order_id')
            razorpay_payment_id = request.POST.get('razorpay_payment_id')
            razorpay_signature = request.POST.get('razorpay_signature')
        except:
            return redirect('movie_list')   
        payment = Payment.objects.filter(user=request.user,Order_ID=razorpay_order_id).first()
        if payment:
            try:
                razorpay.utility.verify_payment_signature({
                    'razorpay_order_id': payment.Order_ID,
                    'razorpay_payment_id': razorpay_payment_id,
                    'razorpay_signature': razorpay_signature})
                payment_details = client.payment.fetch(razorpay_payment_id)
                if payment_details['status'] == "captured":
                    status = "payment.captured"
                else:
                    status = "payment.failed"
                if payment_details['currency'] == 'INR':
                    confirm_payment(razorpay_order_id,razorpay_payment_id,payment_details['amount'],status)
                    payment.refresh_from_db()
                    if payment.status == Transaction_status.S:
                        return redirect('profile')
                    if payment.status == Transaction_status.F:
                        msg = "Payment failed. Please select seats again."
                        messages.error(request,msg)
                        return redirect('book_seats',show_id=payment.show.id)
                    if payment.status == Transaction_status.CC:
                        return redirect('order', show_id=payment.show.id)
                else:
                    msg = "Payment Record not matching"
                    messages.error(request,msg)
                    return redirect('book_seats', show_id=payment.show.id)
            except razorpay.errors.SignatureVerificationError:
                messages.error(request,"Invalid Payment")
                return redirect('book_seats', show_id=payment.show.id)
        else:
            msg = "Payment Record not found"
            messages.error(request,msg)
            return redirect('movie_list')
    else:
        return HttpResponse(status=405)
        

@login_required(login_url="/login/")
def cancel_payment(request):
    if request.method == "POST":
        try:
            client = razorpay.Client(
                auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_SECRET_ID)
            )
        except:
            return redirect('movie_list')   
        try:
            data = json.loads(request.body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return HttpResponse(status=400)
        order_id = data.get("Order_ID") if isinstance(data, dict) else None
        if order_id:
            try:
                payment_details = client.order.payments(order_id)
            except:
                messages.error(request,"Razorpay Call Failed.Try again")
                return redirect('movie_list')
            with transaction.atomic():
                payment = Payment.objects.select_for_update().filter(user = request.user,Order_ID=order_id).first()
                if payment:
                    if payment.status != Transaction_status.S:
                        if payment.status == Transaction_status.CC:
                            x = -1
                            for i in range(len(payment_details['items'])):
                                if payment_details['items'][i]['status'] == 'captured':
                                    x = i
                            if x != -1:
                                payment.status = Transaction_status.S
                                payment.Payment_ID = payment_details['items'][x]['id']
                                payment.save(update_fields=['status','Payment_ID'])
                                payment.booking.status = Booking_Status.C
                                payment.booking.save(update_fields=['status'])
                                SeatHold.objects.filter(user=payment.user,show=payment.show).delete()
                                msg = "Payment Succesful"
                                messages.success(request,msg)            
                                return redirect('profile')
                            else:
                                payment.status = Transaction_status.C
                                payment.save(update_fields=['status'])
                                payment.booking.status = Booking_Status.X
                                payment.booking.save(update_fields=['status'])
                                SeatHold.objects.filter(user=payment.user,show=payment.show).delete()
                                msg = "Payment Failed"
                                messages.error(request,msg)            
                                return redirect('book_seats',show_id=payment.show.id)
                        else:
                            messages.error(request,"Payment Failed/Cancelled")
                            return redirect('book_seats',show_id=payment.show.id)
                    else:
                        return redirect('profile')
                else:
                    messages.error(request,"Payment Record not found")
                    return redirect('movie_list')
        else:
            messages.error(request,"Order ID not found")            
            return redirect('movie_list')
    else:
        return HttpResponse(status=405)
                


    

            
            







                







    