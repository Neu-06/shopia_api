from rest_framework import serializers
from .models import TipoPago

class TipoPagoSerializer(serializers.ModelSerializer):
    class Meta:
        model = TipoPago
        fields = [
            'id', 
            'nombre', 
            'activo'
        ]
        read_only_fields = ['id']

    def validate_nombre(self, value):
        if not value.strip():
            raise serializers.ValidationError("El nombre no puede estar vacío.")
        
        return value
