from django.urls import path
from Manager.views import *
from django.contrib.auth.views import LogoutView
from django.views.generic import RedirectView
from Manager.profile_views import PlayerProfileView, ProfileView, achievements_seen, tutorial_done
from Manager.admin_views import AdminLeaderBoardView, AdminUserDetailView
from Manager import control_panel, push_views



app_name = "Manager"


urlpatterns = [
    path("" , TaskListView.as_view() , name="dashboard"),
    path("register/" , RegisterView.as_view() , name="register"),
    path("login/" , CustomLoginView.as_view() , name="login"),
    path("logout/" , LogoutView.as_view(next_page="Manager:login") , name="logout"),
    path("profile/" , ProfileView.as_view() , name="profile"),
    # Old address of the (broken) username page; it is now part of the profile.
    path("change_username/" , RedirectView.as_view(pattern_name="Manager:profile") , name="change_username"),
    path("task_detail/<int:pk>/" , TaskDetailView.as_view() , name="task_detail"),
    # path("new_task/" , TaskCreateView.as_view() , name="new_task"),
    path("task_edit/<int:pk>/" , TaskUpdateView.as_view() , name="task_edit"),
    path("task_delete/<int:pk>/" , TaskDeleteView.as_view() , name="task_delete"),
    path("complete_task/<int:pk>/" , complete_task , name="complete_task"),
    path("restore_task/<int:pk>/" , restore_task , name="restore_task"),
    path("add_tag/" , AddTagView.as_view() , name = "add_tag"),
    path("leader-board/" , LeaderBoardView.as_view() , name="leader-board"),
    path("players/<int:pk>/" , PlayerProfileView.as_view() , name="player_profile"),
    path("achievements/seen/" , achievements_seen , name="achievements_seen"),
    path("tutorial/done/" , tutorial_done , name="tutorial_done"),
    path("notifications/subscribe/" , push_views.subscribe , name="push_subscribe"),
    path("notifications/unsubscribe/" , push_views.unsubscribe , name="push_unsubscribe"),
    path("notifications/test/" , push_views.send_test , name="push_test"),
    path("notifications/devices/<int:pk>/remove/" , push_views.remove_device , name="push_remove_device"),
    path("admin-leaderboard/" , AdminLeaderBoardView.as_view() , name="admin_leaderboard"),
    path("admin-leaderboard/user/<int:pk>/" , AdminUserDetailView.as_view() , name="admin_user_detail"),
    path("control-panel/" , control_panel.ControlPanelView.as_view() , name="control_panel"),
    path("control-panel/log/" , control_panel.AdminLogView.as_view() , name="admin_log"),
    path("control-panel/user/<int:pk>/<str:action>/" , control_panel.user_action , name="admin_user_action"),
    path("control-panel/announcements/new/" , control_panel.announcement_create , name="announcement_create"),
    path("control-panel/announcements/<int:pk>/toggle/" , control_panel.announcement_toggle , name="announcement_toggle"),
    path("control-panel/announcements/<int:pk>/delete/" , control_panel.announcement_delete , name="announcement_delete"),
    path("tag-delete/<int:pk>/" , TagDeleteView.as_view() , name="tag_delete"),
    
    
    path("goallist/" , GoalListView.as_view() , name="goallist"),
    path("goals/create/" , GoalCreateView.as_view() , name="goal_create"),
    path("goals/<int:pk>/edit/" , GoalUpdateView.as_view() , name="goal_update"),
    path("goals/<int:pk>/delete/" , GoalDeleteView.as_view() , name="goal_delete"),
    
    
    path("<int:task_pk>/recurring/" , RecurringTaskCreateView.as_view() , name="recurring_create"),
    path("recurring/<int:pk>/edit/" , RecurringTaskUpdateView.as_view() , name="recurring_edit"),
    path("recurring/<int:pk>/delete/" , recurring_delete , name="recurring_delete"),
    
    
    
]
