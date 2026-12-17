from functools import wraps
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied


def pengelola_required(view_func):
    """Memastikan otorisasi sisi server: hanya pengguna berperan PENGELOLA yang diizinkan."""
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not request.user.is_pengelola:
            raise PermissionDenied("Akses ditolak: fitur ini khusus Pengelola Ruang.")
        return view_func(request, *args, **kwargs)
    return _wrapped
