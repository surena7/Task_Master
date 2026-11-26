"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path,include
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.auth import views as auth_views
from Manager import push_views




urlpatterns = [
    path('admin/', admin.site.urls),
    # Device notifications: the service worker must live at the site root to cover every page.
    path("sw.js", push_views.service_worker, name="service_worker"),
    path("manifest.webmanifest", push_views.manifest, name="web_manifest"),
    path("",include("web.urls")),
    path("dashboard/",include("Manager.urls")),
    # path("login/",auth_views.LoginView.as_view(
    #     template_name="registrations/login.html",
    #     redirect_authenticated_user = True), name="login"),
    # path("logout/" , auth_views.LogoutView.as_view() , name="logout"),
]



# Static files are served by runserver's staticfiles app in development (and by the
# web server in production). The old static(STATIC_URL, document_root=STATIC_ROOT)
# line was removed: STATIC_ROOT isn't set, so that route crashed when it was reached.
urlpatterns+=static(settings.MEDIA_URL,document_root=settings.MEDIA_ROOT)
