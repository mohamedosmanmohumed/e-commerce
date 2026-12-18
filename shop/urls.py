from django.urls import path

from . import views

urlpatterns = [
    path('', views.marketplace, name='marketplace'),
    path('cart/', views.cart, name='cart'),
    path('cart/<int:pk>/update/', views.cart_update, name='cart_update'),
    path('cart/add-link/', views.cart_add_link, name='cart_add_link'),
    path('api/cart/add/', views.api_cart_add, name='api_cart_add'),
    path('bookmarklet/add/', views.bookmarklet_add, name='bookmarklet_add'),
]
