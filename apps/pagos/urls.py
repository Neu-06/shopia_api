from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

app_name = 'pagos' 
router = DefaultRouter()

router.register(r'metodos', views.TipoPagoViewSet, basename='tipopago')

urlpatterns = [
    path('', include(router.urls)),
    ]

