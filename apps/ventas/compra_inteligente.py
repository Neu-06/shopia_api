import re
import traceback
from decimal import Decimal
from django.db.models import Q, F
from django.db import transaction
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

from apps.productos.models import Producto, Categoria
from apps.productos.utils import notificar_stock_cero
from apps.usuarios.models import Usuario
from .models import Venta, DetalleVenta, ItemCarrito, Carrito

# Palabras a filtrar del prompt
PALABRAS_FILTRO = [
    'comprar', 'agrega', 'agregar', 'añadir', 'dame', 'quiero', 'al', 'carrito',
    'un', 'una', 'uno', 'dos', 'tres', 'cuatro', 'cinco', 'del', 'la', 'el',
    'de', 'y', 'a', 'buscar', 'mostrar', 'ver'
]

# Mapa de números texto a enteros
NUMEROS_TEXTO = {
    'un': 1, 'una': 1, 'uno': 1,
    'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5,
    'seis': 6, 'siete': 7, 'ocho': 8, 'nueve': 9, 'diez': 10
}

def _extraer_cantidad_de_prompt(prompt: str) -> tuple:
    """Extrae la cantidad del prompt y devuelve (cantidad, prompt_limpio)"""
    cantidad = 1
    
    # Buscar número entero
    cantidad_match = re.search(r'(\d+)', prompt)    
    if cantidad_match:
        try:
            cantidad = int(cantidad_match.group(1))
            prompt = prompt.replace(cantidad_match.group(1), '', 1) 
        except: 
            pass
    else:
        # Buscar número en texto
        for palabra, valor in NUMEROS_TEXTO.items():
            if f" {palabra} " in f" {prompt} ":
                cantidad = valor
                prompt = prompt.replace(palabra, '', 1)
                break
    
    return cantidad, prompt

def _limpiar_prompt_busqueda(prompt: str) -> str:
    """Limpia el prompt de palabras innecesarias para la búsqueda"""
    tokens = prompt.split()
    search_tokens = [t for t in tokens if t not in PALABRAS_FILTRO]
    return " ".join(search_tokens).strip()

def _extraer_precios_de_prompt(prompt: str) -> dict:
    """Extrae parámetros de precio del prompt"""
    params = {}
    
    # Rango: "entre X y Y" o "de X a Y"
    match_rango = re.search(r"(?:entre|de)\s+(\d+)\s*(?:y|a)\s*(\d+)", prompt, re.IGNORECASE)
    if match_rango:
        params["precio__gte"] = int(match_rango.group(1)) 
        params["precio__lte"] = int(match_rango.group(2)) 
        return params

    # Máximo: "menos de X" o "hasta X"
    match_max = re.search(r"(?:menos de|hasta)\s+(\d+)", prompt, re.IGNORECASE)
    if match_max:
        params["precio__lte"] = int(match_max.group(1))
        return params

    # Mínimo: "más de X" o "desde X"
    match_min = re.search(r"(?:más de|desde)\s+(\d+)", prompt, re.IGNORECASE)
    if match_min:
        params["precio__gte"] = int(match_min.group(1))
        return params
        
    return params

def _extraer_categoria_de_prompt(prompt: str) -> int:
    """Intenta extraer una categoría del prompt"""
    try:
        categorias = Categoria.objects.all()
        for cat in categorias:
            if cat.nombre.lower() in prompt.lower():
                return cat.id
    except Exception as e:
        print(f"Error extrayendo categoría: {e}")
    return None


@api_view(['POST'])
@permission_classes([IsAuthenticated])
@transaction.atomic 
def procesar_compra_prompt(request):
    """
    Endpoint para comprar productos mediante prompt de voz/texto.
    Formato: "comprar [cantidad] [producto]"
    Ejemplo: "comprar 2 laptops dell"
    """
    prompt = request.data.get('prompt', '').lower()
    if not prompt:
        return Response({"error": "No se recibió ningún prompt."}, status=status.HTTP_400_BAD_REQUEST)

    print(f"[COMPRA INTELIGENTE] Procesando prompt: {prompt}")

    try:
        usuario_perfil = Usuario.objects.get(correo=request.user.correo)
    except Usuario.DoesNotExist:
        return Response({"error": "Usuario no encontrado."}, status=status.HTTP_404_NOT_FOUND)
    except Exception as e:
        return Response({"error": f"Error de autenticación: {e}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    cantidad, prompt_limpio = _extraer_cantidad_de_prompt(prompt)
    print(f"[COMPRA INTELIGENTE] Cantidad detectada: {cantidad}")

    search_text = _limpiar_prompt_busqueda(prompt_limpio)

    if not search_text:
        return Response({"error": "No pude identificar un producto en tu frase."}, status=status.HTTP_400_BAD_REQUEST)

    print(f"[COMPRA INTELIGENTE] Texto de búsqueda limpio: '{search_text}'")

    try:
        productos_encontrados = Producto.objects.filter(
            Q(nombre__icontains=search_text) |
            Q(marca__icontains=search_text) |
            Q(categoria__nombre__icontains=search_text)
        )
        
        if not productos_encontrados.exists():
            return Response({
                "success": False,
                "error": f"Producto no encontrado: '{search_text}'."
            }, status=status.HTTP_404_NOT_FOUND)
        
        producto = productos_encontrados.first()
        
        print(f"[COMPRA INTELIGENTE] Producto encontrado: {producto.nombre} (ID: {producto.id})")

        if producto.stock < cantidad:
            return Response({
                "success": False,
                "error": f"Stock insuficiente para '{producto.nombre}'. Solo quedan {producto.stock} unidades."
            }, status=status.HTTP_400_BAD_REQUEST)

        direccion_envio = "Calle 0"
        monto_total = producto.precio * cantidad

        nueva_venta = Venta.objects.create(
            usuario=usuario_perfil,
            monto_total=monto_total,
            direccion=direccion_envio,
            estado='PAGADA'
        )

        DetalleVenta.objects.create(
            venta=nueva_venta,
            producto=producto,
            precio_unitario=producto.precio, 
            cantidad=cantidad
        )

        # CAMBIO: Verificar stock antes de actualizar y notificar si llega a 0
        stock_anterior = producto.stock
        nuevo_stock = stock_anterior - cantidad
        
        producto.stock = F('stock') - cantidad
        producto.save()
        
        # Si el stock llegó a 0, crear notificación
        if stock_anterior > 0 and nuevo_stock == 0:
            producto.refresh_from_db()
            notificar_stock_cero(producto)
        
        # NUEVO: Actualizar categoría preferida
        try:
            if producto.categoria:
                usuario_perfil.categoria_preferida = producto.categoria
                usuario_perfil.save(update_fields=['categoria_preferida'])
        except Exception as e:
            print(f"Error al actualizar preferencia: {e}")

        return Response({
            "success": True,
            "message": f"¡Compra exitosa! {cantidad} x {producto.nombre}",
            "producto_nombre": producto.nombre,
            "cantidad": cantidad,
            "monto_total": str(monto_total),
            "venta_id": nueva_venta.id,
            "nota": "Puedes ver tu compra en el historial de ventas"
        }, status=status.HTTP_200_OK)

    except Exception as e:
        traceback.print_exc()
        return Response({
            "success": False,
            "error": f"Error al procesar la compra: {str(e)}"
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def procesar_busqueda_productos(request):
    """
    Endpoint para procesar búsquedas inteligentes de productos.
    Devuelve parámetros para navegación o productos encontrados.
    """
    prompt = request.data.get('prompt', '').lower()
    if not prompt:
        return Response({"error": "No se recibió ningún prompt."}, status=status.HTTP_400_BAD_REQUEST)

    print(f"[BÚSQUEDA INTELIGENTE] Procesando: {prompt}")

    params = {}
    
    # Extraer precios
    params.update(_extraer_precios_de_prompt(prompt))
    
    # Extraer categoría
    categoria_id = _extraer_categoria_de_prompt(prompt)
    if categoria_id:
        params['categoria_id'] = categoria_id
    
    # Texto de búsqueda libre
    search_text = _limpiar_prompt_busqueda(prompt)
    if search_text and not params:
        params['search'] = search_text

    if not params:
        return Response({"error": "No pude entender tu búsqueda."}, status=status.HTTP_400_BAD_REQUEST)

    # Determinar acción de navegación
    if 'categoria_id' in params and 'precio__gte' not in params and 'precio__lte' not in params:
        return Response({
            "accion": "navegar",
            "url": f"/categoria/{params['categoria_id']}",
            "params": {}
        }, status=status.HTTP_200_OK)
    
    # Búsqueda por precios o texto
    return Response({
        "accion": "navegar",
        "url": "/catalogo/buscar",
        "params": params
    }, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def procesar_agregar_carrito(request):
    """
    Endpoint para agregar productos al carrito mediante voz/texto.
    Formato: "agregar [cantidad] [producto]"
    Ejemplo: "agregar 3 laptops hp"
    """
    prompt = request.data.get('prompt', '').lower()
    producto_id = request.data.get('producto_id', None)
    
    print(f"[AGREGAR CARRITO] Prompt: '{prompt}', Producto ID: {producto_id}")

    try:
        usuario_perfil = Usuario.objects.get(correo=request.user.correo)
    except Usuario.DoesNotExist:
        return Response({"error": "Usuario no encontrado."}, status=status.HTTP_404_NOT_FOUND)

    # Extraer cantidad del prompt
    cantidad, prompt_limpio = _extraer_cantidad_de_prompt(prompt)
    print(f"[AGREGAR CARRITO] Cantidad: {cantidad}")

    # Si no hay producto_id, buscar por nombre
    if not producto_id:
        search_text = _limpiar_prompt_busqueda(prompt_limpio)
        
        if not search_text:
            return Response({
                "success": False,
                "error": "No pude identificar el producto."
            }, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            productos_encontrados = Producto.objects.filter(
                Q(nombre__icontains=search_text) |
                Q(marca__icontains=search_text) |
                Q(categoria__nombre__icontains=search_text)
            )
            
            if not productos_encontrados.exists():
                return Response({
                    "success": False,
                    "error": f"Producto no encontrado: '{search_text}'."
                }, status=status.HTTP_404_NOT_FOUND)
            
            producto = productos_encontrados.first()
            producto_id = producto.id
            
        except Exception as e:
            return Response({
                "success": False,
                "error": f"Error al buscar producto: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    try:
        producto = Producto.objects.get(id=producto_id)
    except Producto.DoesNotExist:
        return Response({
            "success": False,
            "error": "Producto no encontrado."
        }, status=status.HTTP_404_NOT_FOUND)

    # Verificar stock
    if producto.stock < cantidad:
        return Response({
            "success": False,
            "error": f"Stock insuficiente para '{producto.nombre}'. Solo quedan {producto.stock} unidades."
        }, status=status.HTTP_400_BAD_REQUEST)

    # Obtener o crear carrito
    carrito, _ = Carrito.objects.get_or_create(usuario=usuario_perfil)
    
    # Calcular precio con descuento
    precio_final = producto.precio
    if producto.descuento and producto.descuento > 0:
        descuento_decimal = Decimal(str(producto.descuento))
        precio_final = producto.precio * (Decimal('1') - descuento_decimal / Decimal('100'))
    
    # Agregar o actualizar item
    item_carrito, created = ItemCarrito.objects.get_or_create(
        carrito=carrito,
        producto=producto,
        defaults={
            'precio_unitario': precio_final,
            'cantidad': cantidad
        }
    )

    if not created:
        nueva_cantidad = item_carrito.cantidad + cantidad
        if producto.stock < nueva_cantidad:
            return Response({
                "success": False,
                "error": f"Stock insuficiente. Ya tienes {item_carrito.cantidad} en el carrito y solo quedan {producto.stock} unidades."
            }, status=status.HTTP_400_BAD_REQUEST)
        item_carrito.cantidad = nueva_cantidad
        item_carrito.save()

    return Response({
        "success": True,
        "message": f"¡Operación exitosa! {cantidad} x {producto.nombre} agregado al carrito",
        "producto": producto.nombre,
        "cantidad": cantidad,
        "total_en_carrito": item_carrito.cantidad
    }, status=status.HTTP_200_OK)