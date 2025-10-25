from rest_framework import serializers
from .models import Categoria, Producto, ImagenProducto
import cloudinary.uploader

class CategoriaSerializer(serializers.ModelSerializer):
    
    class Meta:
        model = Categoria
        fields = ['id', 'nombre', 'descripcion']

class ImagenProductoSerializer(serializers.ModelSerializer):
    
    class Meta:
        model = ImagenProducto
        fields = ['id', 'url', 'public_id', 'descripcion']

class ProductoSerializer(serializers.ModelSerializer):
    categoria = CategoriaSerializer(read_only=True)
    categoria_id = serializers.PrimaryKeyRelatedField(
        queryset=Categoria.objects.all(), source='categoria', write_only=True
    )
    imagenes = ImagenProductoSerializer(many=True, required=False)

    class Meta:
        model = Producto
        fields = [
            'id','marca', 'nombre', 'descripcion', 'precio', 'stock',
            'url_imagen_principal', 'categoria', 'categoria_id',
            'imagenes', 'descuento','fecha_creacion', 'fecha_actualizacion'
        ]
        read_only_fields = ['fecha_creacion', 'fecha_actualizacion']

    def create(self, validated_data):
        print("Datos validados en create:", validated_data)  # Debug
        imagenes_data = validated_data.pop('imagenes', [])
        print("Imágenes extraídas:", imagenes_data)  # Debug
        
        producto = Producto.objects.create(**validated_data)
        print("Producto creado:", producto.id)  # Debug
        
        for imagen_data in imagenes_data:
            print("Creando imagen:", imagen_data)  # Debug
            ImagenProducto.objects.create(producto=producto, **imagen_data)
        
        # Recargar el producto con las imágenes
        producto.refresh_from_db()
        return producto

    def update(self, instance, validated_data):
        print("Datos validados en update:", validated_data)  # Debug
        imagenes_data = validated_data.pop('imagenes', None)
        print("Imágenes extraídas para update:", imagenes_data)  # Debug
        
        # Actualizar campos del producto
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        
        # Si se enviaron imágenes, reemplazar todas las anteriores
        if imagenes_data is not None:
            # Eliminar imágenes anteriores de Cloudinary
            for imagen_anterior in instance.imagenes.all():
                if imagen_anterior.public_id:
                    try:
                        print(f"Eliminando imagen de Cloudinary: {imagen_anterior.public_id}")  # Debug
                        cloudinary.uploader.destroy(imagen_anterior.public_id)
                    except Exception as e:
                        print(f"Error eliminando imagen: {e}")  # Debug
            
            # Eliminar de la DB
            instance.imagenes.all().delete()
            
            # Crear nuevas imágenes
            for imagen_data in imagenes_data:
                print("Creando nueva imagen:", imagen_data)  # Debug
                ImagenProducto.objects.create(producto=instance, **imagen_data)
        
        return instance

