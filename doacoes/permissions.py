from rest_framework.permissions import SAFE_METHODS, BasePermission

SEGUROS = tuple(SAFE_METHODS)  # GET, HEAD, OPTIONS
TODOS = SEGUROS + ("POST", "PUT", "PATCH", "DELETE")


def eh_admin(user):
    return bool(user and user.is_authenticated and (user.is_superuser or user.is_staff))


def perfil_profissional(user):
    return getattr(user, "profissional", None)


def perfil_doador(user):
    return getattr(user, "doador", None)


class PermissaoPorPerfil(BasePermission):
    """Cada view declara os métodos HTTP permitidos para cada perfil:

    - metodos_profissional (padrão: somente leitura)
    - metodos_doador (padrão: nenhum)

    O administrador (is_superuser ou is_staff) pode tudo.
    """

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if eh_admin(user):
            return True
        if perfil_profissional(user):
            return request.method in getattr(view, "metodos_profissional", SEGUROS)
        if perfil_doador(user):
            return request.method in getattr(view, "metodos_doador", ())
        return False