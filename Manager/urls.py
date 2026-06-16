from django.urls import path
from Manager.views import *
from django.contrib.auth.views import LogoutView



app_name = "Manager"


urlpatterns = [
    path("" , TaskListView.as_view() , name="dashbord"),
    path("register/" , RegisterView.as_view() , name="register"),
    path("login/" , CustomLoginView.as_view() , name="login"),
    path("logout/" , LogoutView.as_view(next_page="Manager:login") , name="logout"),
    path("change_username/" , ChangeUsernameView.as_view() , name="change_username"),
    path("task_detail/<int:pk>/" , TaskDetailView.as_view() , name="task_detail"),
    path("new_task/" , TaskCreateView.as_view() , name="new_task"),
    path("task_edit/<int:pk>/" , TaskUpdateView.as_view() , name="task_edit"),
    path("task_delete/<int:pk>/" , TaskDeleteView.as_view() , name="task_delete"),
    path("complete_task/<int:pk>/" , complete_task , name="complete_task"),
    path("restore_task/<int:pk>/" , restore_task , name="restore_task"),
    
]
