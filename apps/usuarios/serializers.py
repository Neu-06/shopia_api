from rest_framework import serializers
from .models import Usuario, Rol, Bitacora, Notificacion

class RolSerializer(serializers.ModelSerializer):
    class Meta:
        model = Rol
        fields = ['id', 'nombre']

class UsuarioReadSerializer(serializers.ModelSerializer):
    roles = RolSerializer(many=True, read_only=True)

    class Meta:
        model = Usuario
        fields = [
            'id', 'correo', 'nombre', 'apellido', 'telefono', 'sexo', 
            'estado', 'last_login', 'roles', 'date_joined', 'actualizado'
        ]

class UsuarioWriteSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False)
    roles = serializers.PrimaryKeyRelatedField(
        queryset=Rol.objects.all(), many=True, required=False
    )

    class Meta:
        model = Usuario
        fields = [
            'id', 'correo', 'password', 'nombre', 'apellido', 'telefono', 
            'sexo', 'roles', 'estado'
        ]

    def to_internal_value(self, data):
        if self.instance and 'password' not in data:
            self.fields['password'].required = False
        return super().to_internal_value(data)

    def create(self, validated_data):
        roles = validated_data.pop('roles', [])
        password = validated_data.pop('password')
        user = Usuario.objects.create_user(password=password, **validated_data)
        if roles:
            user.roles.set(roles)
        return user

    def update(self, instance, validated_data):
        roles = validated_data.pop('roles', None)
        password = validated_data.pop('password', None)
        for k, v in validated_data.items():
            setattr(instance, k, v)
        if password:
            instance.set_password(password)
        instance.save()
        if roles is not None:
            instance.roles.set(roles)
        return instance

# Serializer para registro público (solo clientes)
class RegistroSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=4)

    class Meta:
        model = Usuario
        fields = ['correo', 'password', 'nombre', 'apellido', 'telefono', 'sexo']

    def create(self, validated_data):
        password = validated_data.pop('password')
        user = Usuario.objects.create_user(password=password, **validated_data)
        # Asignar rol "cliente" por defecto
        rol_cliente, _ = Rol.objects.get_or_create(nombre='cliente')
        user.roles.add(rol_cliente)
        return user

# Serializer para que cliente edite su perfil (campos limitados)
class PerfilClienteSerializer(serializers.ModelSerializer):
    roles = RolSerializer(many=True, read_only=True)

    class Meta:
        model = Usuario
        fields = [
            'id', 'correo', 'nombre', 'apellido', 'telefono', 'sexo', 'roles', 'date_joined'
        ]
        read_only_fields = ['correo']  # El cliente no puede cambiar su correo

class CambiarPasswordSerializer(serializers.Serializer):
    password_actual = serializers.CharField()
    password_nueva = serializers.CharField(min_length=4)

class SolicitarRecuperacionSerializer(serializers.Serializer):
    correo = serializers.EmailField()

class ConfirmarRecuperacionSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=100)
    nueva_password = serializers.CharField(min_length=6, max_length=128)
    confirmar_password = serializers.CharField(max_length=128)
    
    def validate(self, attrs):
        if attrs['nueva_password'] != attrs['confirmar_password']:
            raise serializers.ValidationError("Las contraseñas no coinciden")
        return attrs

class BitacoraSerializer(serializers.ModelSerializer):
    usuario_correo = serializers.CharField(source='usuario.correo', read_only=True)

    class Meta:
        model = Bitacora
        fields = ['id', 'usuario', 'usuario_correo', 'accion', 'descripcion', 'ip', 'fecha']
        read_only_fields = ['fecha']

class NotificacionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notificacion
        fields = ['id', 'asunto', 'mensaje', 'fecha_push', 'usuario']