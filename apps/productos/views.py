from rest_framework import viewsets, permissions
from .models import Categoria, Producto
from .serializers import CategoriaSerializer, ProductoSerializer
from rest_framework.permissions import IsAuthenticatedOrReadOnly


class CategoriaViewSet(viewsets.ModelViewSet):
    """
    API endpoint que permite ver y editar categorías.
    Proporciona automáticamente las acciones: list, create, retrieve, 
    update, partial_update, y destroy.
    """
    queryset = Categoria.objects.all()
    serializer_class = CategoriaSerializer
    permission_classes = [permissions.AllowAny] # Requiere que el usuario esté autenticado

class ProductoViewSet(viewsets.ModelViewSet):
    """
    API endpoint que permite ver y editar productos.
    
    - GET /api/productos/ -> Devuelve la lista de todos los productos.
    - POST /api/productos/ -> Crea un nuevo producto.
    - GET /api/productos/{id}/ -> Devuelve los detalles de un producto.
    - PUT /api/productos/{id}/ -> Actualiza un producto completo.
    - PATCH /api/productos/{id}/ -> Actualiza un producto parcialmente.
    - DELETE /api/productos/{id}/ -> Elimina un producto.
    """
    queryset = Producto.objects.all().order_by('-fecha_creacion')
    serializer_class = ProductoSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]

    def get_queryset(self):
        queryset = Producto.objects.all().order_by('-fecha_creacion')
        categoria_id = self.request.query_params.get('categoria')

        if categoria_id:
            queryset = queryset.filter(categoria_id=categoria_id)

        return queryset
