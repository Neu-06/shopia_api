from django.shortcuts import render
from rest_framework import viewsets, permissions, response, status
from django.db.models import ProtectedError
from .models import TipoPago
from .serializers import TipoPagoSerializer
from django.contrib import messages 


class TipoPagoViewSet(viewsets.ModelViewSet):
    """
    ViewSet para el CRUD completo del modelo TipoPago.
    
    Proporciona automáticamente las acciones:
    - list (GET /api/pagos/metodos/)
    - create (POST /api/pagos/metodos/)
    - retrieve (GET /api/pagos/metodos/<pk>/)
    - update (PUT /api/pagos/metodos/<pk>/)
    - partial_update (PATCH /api/pagos/metodos/<pk>/)
    - destroy (DELETE /api/pagos/metodos/<pk>/)
    """
    queryset = TipoPago.objects.all()
    serializer_class = TipoPagoSerializer
        
    def get_permissions(self):
    
        if self.action in ['list', 'retrieve']:
            permission_classes = [permissions.IsAuthenticated] 
        else:
            permission_classes = [permissions.IsAdminUser]
        
        return [permission() for permission in permission_classes]

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        try:
            self.perform_destroy(instance)
            # Si tiene éxito, devuelve 204 No Content (estándar de DRF)
            return response.Response(status=status.HTTP_204_NO_CONTENT)
        except ProtectedError:
            # Si falla por protección, devuelve un error 400
            error_msg = f"No se puede eliminar '{instance.nombre}' porque está siendo usado en uno o más pagos. Recomendamos desactivarlo en su lugar."
            return response.Response(
                {"detail": error_msg},
                status=status.HTTP_400_BAD_REQUEST
            )
