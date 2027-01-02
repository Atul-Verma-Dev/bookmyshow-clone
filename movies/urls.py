from django.urls import path
from . import views
urlpatterns=[
    path('',views.movie_list,name='movie_list'),
    path('<int:movie_id>/theaters',views.theater_list,name='theater_list'),
    path('theater/<int:show_id>/seats/book/',views.book_seats,name='book_seats'),
    path('<int:movie_id>/', views.movie_detail, name='movie_detail'),
    path('<int:movie_id>/review/', views.movie_review, name='movie_review'),
    path('<int:movie_id>/report/', views.report_flow, name='report_flow'),
    path('order/<int:show_id>/', views.Order, name='order'),
    path('payments/webhook/', views.razorpay_webhook, name='razorpay_webhook'),
    path('payments/verify/', views.verify_payment, name='verify_payment'),
    path('payments/cancel/', views.cancel_payment, name='cancel_payment'),
]