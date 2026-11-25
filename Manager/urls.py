from django.urls import path
from Manager.views import *
from django.contrib.auth.views import LogoutView
from Manager.admin_views import AdminLeaderBoardView, AdminUserDetailView



app_name = "Manager"


urlpatterns = [
    path("" , TaskListView.as_view() , name="dashboard"),
    path("register/" , RegisterView.as_view() , name="register"),
    path("login/" , CustomLoginView.as_view() , name="login"),
    path("logout/" , LogoutView.as_view(next_page="Manager:login") , name="logout"),
    path("change_username/" , ChangeUsernameView.as_view() , name="change_username"),
    path("task_detail/<int:pk>/" , TaskDetailView.as_view() , name="task_detail"),
    # path("new_task/" , TaskCreateView.as_view() , name="new_task"),
    path("task_edit/<int:pk>/" , TaskUpdateView.as_view() , name="task_edit"),
    path("task_delete/<int:pk>/" , TaskDeleteView.as_view() , name="task_delete"),
    path("complete_task/<int:pk>/" , complete_task , name="complete_task"),
    path("restore_task/<int:pk>/" , restore_task , name="restore_task"),
    path("add_tag/" , AddTagView.as_view() , name = "add_tag"),
    path("leader-board/" , LeaderBoardView.as_view() , name="leader-board"),
    path("admin-leaderboard/" , AdminLeaderBoardView.as_view() , name="admin_leaderboard"),
    path("admin-leaderboard/user/<int:pk>/" , AdminUserDetailView.as_view() , name="admin_user_detail"),
    path("tag-delete/<int:pk>/" , TagDeleteView.as_view() , name="tag_delete"),
    
    
    path("goallist/" , GoalListView.as_view() , name="goallist"),
    path("goals/create/" , GoalCreateView.as_view() , name="goal_create"),
    path("goals/<int:pk>/edit/" , GoalUpdateView.as_view() , name="goal_update"),
    path("goals/<int:pk>/delete/" , GoalDeleteView.as_view() , name="goal_delete"),
    
    
    path("<int:task_pk>/recurring/" , RecurringTaskCreateView.as_view() , name="recurring_create"),
    path("recurring/<int:pk>/edit/" , RecurringTaskUpdateView.as_view() , name="recurring_edit"),
    path("recurring/<int:pk>/delete/" , recurring_delete , name="recurring_delete"),
    
    
    
]
