from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views
from . import compra_inteligente

router = DefaultRouter()
router.register(r'metodos', views.TipoPagoViewSet, basename='tipopago')
router.register(r'carrito', views.CarritoViewSet, basename='carrito')
router.register(r'ventas', views.VentaViewSet, basename='venta')

urlpatterns = [
    path('', include(router.urls)),
    
    # Endpoints de compra inteligente
    path('compra-inteligente/comprar/', compra_inteligente.procesar_compra_prompt, name='comprar_prompt'),
    path('compra-inteligente/buscar/', compra_inteligente.procesar_busqueda_productos, name='buscar_productos'),
    path('compra-inteligente/agregar-carrito/', compra_inteligente.procesar_agregar_carrito, name='agregar_carrito'),
]

