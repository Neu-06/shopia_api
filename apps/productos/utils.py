import requests
from django.conf import settings
from django.utils import timezone

def notificar_stock_cero(producto):
    """
    Crea una notificación automática cuando el stock de un producto llega a 0.
    Envía notificaciones push a todos los clientes con FCM token.
    """
    from apps.usuarios.models import Usuario, Notificacion
    from apps.usuarios.firebase_service import enviar_push_notifications_masivas
    
    try:
        # Obtener clientes activos
        clientes = Usuario.objects.filter(roles__nombre='cliente', estado=True)
        
        if not clientes.exists():
            print("No hay clientes activos para notificar.")
            return
        
        # Obtener usuario admin con ID=4 como creador (o crear uno por defecto)
        try:
            creador = Usuario.objects.get(id=4)
        except Usuario.DoesNotExist:
            # Si no existe ID=4, usar el primer admin disponible
            creador = Usuario.objects.filter(roles__nombre='admin').first()
            if not creador:
                print("⚠️ No hay admin disponible para asignar como creador")
                creador = None
        
        # Crear notificación en BD
        notificacion = Notificacion.objects.create(
            titulo="Alerta de stock bajo",
            descripcion=f"Producto {producto.nombre} con stock de 0",
            tipo="sistema",
            plataforma="push",
            fecha_inicio=timezone.now(),
            estado=True,
            creado_por=creador  # ✅ Asignar creador
        )
        notificacion.usuarios.set(clientes)
        
        print(f"✅ Notificación de stock cero creada para {clientes.count()} clientes: {producto.nombre}")
        
        # ✅ ENVIAR NOTIFICACIONES PUSH
        # Obtener tokens FCM de clientes activos
        tokens_fcm = list(
            clientes.filter(fcm_token__isnull=False)
            .exclude(fcm_token='')
            .values_list('fcm_token', flat=True)
        )
        
        if tokens_fcm:
            resultado = enviar_push_notifications_masivas(
                tokens=tokens_fcm,
                titulo="Alerta de stock bajo",
                descripcion=f"Producto {producto.nombre} con stock de 0",
                data={
                    'tipo': 'stock_bajo',
                    'producto_id': str(producto.id),
                    'producto_nombre': producto.nombre,
                    'notificacion_id': str(notificacion.id)
                }
            )
            
            if resultado['success']:
                print(f"📱 Push enviadas: {resultado['success_count']} éxito, {resultado['failure_count']} fallidas")
            else:
                print(f"❌ Error al enviar push: {resultado.get('error', 'Desconocido')}")
        else:
            print("⚠️ No hay tokens FCM disponibles para enviar notificaciones push")
        
    except Exception as e:
        print(f"❌ Error al crear notificación de stock cero: {e}")
        import traceback
        traceback.print_exc()