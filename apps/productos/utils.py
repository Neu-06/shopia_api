import requests
from django.conf import settings
from django.utils import timezone

def notificar_stock_cero(producto):
    """
    Crea una notificación automática cuando el stock de un producto llega a 0.
    Se ejecuta internamente sin necesidad de autenticación.
    """
    from apps.usuarios.models import Usuario, Notificacion
    
    try:
        # Corrección aquí: usar 'estado' en vez de 'is_active'
        clientes = Usuario.objects.filter(roles__nombre='cliente', estado=True)
        
        if not clientes.exists():
            print("No hay clientes activos para notificar.")
            return
        
        notificacion = Notificacion.objects.create(
            titulo="Alerta de stock bajo",
            descripcion=f"Producto {producto.nombre} con stock de 0",
            tipo="sistema",
            plataforma="push",
            fecha_inicio=timezone.now(),
            estado=True
        )
        notificacion.usuarios.set(clientes)
        print(f"✅ Notificación de stock cero creada para {clientes.count()} clientes: {producto.nombre}")
        
    except Exception as e:
        print(f"❌ Error al crear notificación de stock cero: {e}")