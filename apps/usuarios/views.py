from rest_framework import viewsets, permissions, status
from rest_framework.response import Response
from .utils import enviar_email_brevo
from rest_framework.views import APIView
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from django.contrib.auth import authenticate
from rest_framework_simplejwt.tokens import RefreshToken
from django.utils import timezone
import secrets
from django.db import models

from .models import Usuario, Rol, Bitacora, Notificacion
from .serializers import *


# LOGIN usando correo + password => devuelve access / refresh y usuario
class LoginJWTView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        correo = request.data.get("correo")
        password = request.data.get("password")

        # Verificar si existe el usuario
        try:
            usuario = Usuario.objects.get(correo=correo)

            # Verificar si está bloqueado
            if usuario.esta_bloqueado():
                tiempo_restante = (
                    usuario.bloqueado_hasta - timezone.now()
                ).seconds // 60
                return Response(
                    {
                        "detail": "Usuario bloqueado por múltiples intentos fallidos",
                        "bloqueado": True,
                        "minutos_restantes": tiempo_restante,
                    },
                    status=status.HTTP_423_LOCKED,
                )

        except Usuario.DoesNotExist:
            return Response(
                {"detail": "Credenciales inválidas"},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        # Autenticar
        user = authenticate(request, correo=correo, password=password)
        if not user:
            # Incrementar intentos fallidos
            usuario.incrementar_intentos_fallidos()
            registrar_bitacora(
                usuario,
                "LOGIN_FALLIDO",
                f'Intento de login fallido desde {request.META.get("REMOTE_ADDR", "IP desconocida")}',
                request,
            )

            if usuario.intentos_fallidos >= 3:
                return Response(
                    {
                        "detail": "Usuario bloqueado por múltiples intentos fallidos. Solicita recuperación de contraseña.",
                        "bloqueado": True,
                        "debe_recuperar": True,
                    },
                    status=status.HTTP_423_LOCKED,
                )

            return Response(
                {
                    "detail": "Credenciales inválidas",
                    "intentos_restantes": 3 - usuario.intentos_fallidos,
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if not user.estado:  # Cambié is_active por estado
            return Response(
                {"detail": "Usuario inactivo"}, status=status.HTTP_400_BAD_REQUEST
            )

        # Login exitoso - resetear intentos fallidos
        user.resetear_intentos_fallidos()
        registrar_bitacora(
            user,
            "LOGIN",
            f'Login exitoso desde {request.META.get("REMOTE_ADDR", "IP desconocida")}',
            request,
        )

        refresh = RefreshToken.for_user(user)
        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "usuario": UsuarioReadSerializer(user).data,
            }
        )


# PERFIL (para cliente - puede editar algunos campos)
class PerfilView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        ser = PerfilClienteSerializer(request.user)
        registrar_bitacora(
            request.user,
            "PERFIL_CONSULTADO",
            f'Acceso a perfil desde {request.META.get("REMOTE_ADDR", "IP desconocida")}',
            request,
        )
        return Response(ser.data)

    def put(self, request):
        ser = PerfilClienteSerializer(request.user, data=request.data, partial=True)
        if ser.is_valid():
            ser.save()
            registrar_bitacora(
                request.user,
                "PERFIL_ACTUALIZADO",
                f'Perfil actualizado desde {request.META.get("REMOTE_ADDR", "IP desconocida")}',
                request,
            )
            return Response(ser.data)
        return Response(ser.errors, status=400)

    @action(detail=False, methods=["post"])
    def cambiar_password(self, request):
        serializer = CambiarPasswordSerializer(data=request.data)
        if serializer.is_valid():
            usuario = request.user
            if not usuario.check_password(serializer.validated_data["password_actual"]):
                return Response({"detail": "Contraseña actual incorrecta"}, status=400)
            usuario.set_password(serializer.validated_data["password_nueva"])
            usuario.save()
            registrar_bitacora(
                usuario,
                "PASSWORD_CAMBIADO",
                f'Contraseña cambiada desde {request.META.get("REMOTE_ADDR", "IP desconocida")}',
                request,
            )
            return Response({"detail": "Contraseña actualizada correctamente"})
        return Response(serializer.errors, status=400)


# ROLES CRUD
class RolViewSet(viewsets.ModelViewSet):
    queryset = Rol.objects.all().order_by("id")
    serializer_class = RolSerializer
    permission_classes = [IsAuthenticated]


# USUARIOS CRUD (admin gestiona usuarios con rol admin o sin roles)
class UsuarioViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        # Usuarios con rol admin o sin roles
        return Usuario.objects.filter(
            models.Q(roles__nombre="admin") | models.Q(roles__isnull=True)
        ).distinct()

    def get_serializer_class(self):
        if self.action in ("create", "update", "partial_update"):
            return UsuarioWriteSerializer
        return UsuarioReadSerializer


# CLIENTES (solo usuarios con rol cliente)
class ClienteViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Usuario.objects.filter(roles__nombre="cliente").distinct()

    def get_serializer_class(self):
        if self.action in ("create", "update", "partial_update"):
            return UsuarioWriteSerializer
        return UsuarioReadSerializer


# REGISTRO público (solo clientes)
class RegistroView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        ser = RegistroSerializer(data=request.data)
        if ser.is_valid():
            user = ser.save()
            registrar_bitacora(
                user,
                "REGISTRO",
                f'Registro exitoso desde {request.META.get("REMOTE_ADDR", "IP desconocida")}',
                request,
            )
            return Response(
                {"id": user.id, "correo": user.correo}, status=status.HTTP_201_CREATED
            )
        return Response(ser.errors, status=status.HTTP_400_BAD_REQUEST)


# LOGOUT
class LogoutJWTView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get("refresh")
        if not refresh_token:
            return Response({"detail": "Falta refresh"}, status=400)
        try:
            token = RefreshToken(refresh_token)
            token.blacklist()  # requiere app blacklist
        except Exception:
            return Response({"detail": "Refresh inválido"}, status=400)
        return Response({"detail": "OK"})


# SOLICITAR RECUPERACIÓN (con email)
class SolicitarRecuperacionView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = SolicitarRecuperacionSerializer(data=request.data)
        if serializer.is_valid():
            correo = serializer.validated_data["correo"]
            try:
                usuario = Usuario.objects.get(correo=correo, estado=True)  # Cambié is_active por estado

                # Generar token seguro
                token = secrets.token_urlsafe(32)
                usuario.token_recuperacion = token
                usuario.token_expira = timezone.now() + timezone.timedelta(hours=1)
                usuario.save()

                # Enviar email con Brevo
                try:
                    enviar_email_brevo(
                        to_email=correo,
                        subject="Recuperación de Contraseña - SmartSales365",
                        html_content=f"""
                        <p>Hola {usuario.nombre},</p>
                        <p>Has solicitado recuperar tu contraseña. Usa el siguiente token para crear una nueva contraseña:</p>
                        <p><b>{token}</b></p>
                        <p>Este token expira en 1 hora.</p>
                        <p>Si no solicitaste este cambio, ignora este email.</p>
                        <br>
                        <p>Saludos,<br>Equipo SmartSales365</p>
                        """,
                    )

                    registrar_bitacora(
                        usuario,
                        "SOLICITAR_RECUPERACION",
                        f'Token de recuperación enviado desde {request.META.get("REMOTE_ADDR", "IP desconocida")}',
                        request,
                    )

                    return Response(
                        {
                            "detail": "Se ha enviado un token de recuperación a tu email",
                            "email_enviado": True,
                        }
                    )

                except Exception as e:
                    return Response(
                        {
                            "detail": "Error al enviar email con Brevo",
                            "error": str(e),
                            "token_temporal": token,  # Solo para desarrollo
                        }
                    )

            except Usuario.DoesNotExist:
                pass

        return Response(
            {"detail": "Si el correo existe, se enviará el token de recuperación"}
        )


# CONFIRMAR RECUPERACIÓN
class ConfirmarRecuperacionView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = ConfirmarRecuperacionSerializer(data=request.data)
        if serializer.is_valid():
            token = serializer.validated_data["token"]
            nueva_password = serializer.validated_data["nueva_password"]

            try:
                usuario = Usuario.objects.get(
                    token_recuperacion=token,
                    token_expira__gt=timezone.now(),
                    estado=True,  # Cambié is_active por estado
                )

                # Cambiar contraseña
                usuario.set_password(nueva_password)
                usuario.token_recuperacion = None
                usuario.token_expira = None
                # Desbloquear usuario y resetear intentos
                usuario.resetear_intentos_fallidos()
                usuario.save()

                registrar_bitacora(
                    usuario,
                    "RECUPERACION_EXITOSA",
                    f'Contraseña recuperada exitosamente desde {request.META.get("REMOTE_ADDR", "IP desconocida")}',
                    request,
                )

                return Response(
                    {"detail": "Contraseña actualizada correctamente", "exito": True}
                )

            except Usuario.DoesNotExist:
                return Response(
                    {"detail": "Token inválido o expirado"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class BitacoraViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Bitacora.objects.all().select_related("usuario").order_by("-fecha")
    serializer_class = BitacoraSerializer
    permission_classes = [IsAuthenticated]


class NotificacionViewSet(viewsets.ModelViewSet):
    queryset = Notificacion.objects.all().order_by("-fecha_push")
    serializer_class = NotificacionSerializer
    permission_classes = [IsAuthenticated]


# Función helper para registrar en bitácora
def registrar_bitacora(usuario, accion, descripcion="", request=None):
    ip = None
    if request:
        ip = request.META.get("HTTP_X_FORWARDED_FOR", request.META.get("REMOTE_ADDR"))
    Bitacora.objects.create(
        usuario=usuario, accion=accion, descripcion=descripcion, ip=ip
    )