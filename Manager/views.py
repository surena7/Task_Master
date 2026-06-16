from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import *
from django.urls import reverse_lazy
from django.utils import timezone
from django.db.models import Q, Count, Sum
from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from Manager.models import Task, Tag
from Manager.forms import *
from datetime import datetime, timedelta
from django.contrib.auth import login , authenticate
from django.contrib.auth.views import LoginView
from django.views.generic import CreateView
from .forms import CustomRegisterForm , CustomLoginForm
from django.contrib.auth import login







class TaskListView(LoginRequiredMixin, ListView):
    model = Task
    template_name = "Manager/dashbord.html"
    context_object_name = "tasks"
    def get_queryset(self):
        queryset = Task.objects.filter(user=self.request.user)
       
        # فیلتر تاریخ
        date_filter = self.request.GET.get("date_filter")
        now = timezone.now()
       
        if date_filter == "today":
            queryset = queryset.filter(due_date__date=now.date())
        elif date_filter == "tomorrow":
            tomorrow = now.date() + timedelta(days=1)
            queryset = queryset.filter(due_date__date=tomorrow)
        elif date_filter == "this week":
            start_week = now.date() - timedelta(days=now.weekday())
            end_week = start_week + timedelta(days=6)
            queryset = queryset.filter(due_date__date__range=[start_week, end_week])
        elif date_filter == "overdue":
            queryset = queryset.filter(due_date__lt=now, finished=False)

        # فیلتر اولویت
        priority_filter = self.request.GET.get("priority_filter")
        if priority_filter:
            queryset = queryset.filter(priority=priority_filter)
       
        # فیلتر تگ
        tag_filter = self.request.GET.get("tag_filter")
        if tag_filter:
            queryset = queryset.filter(tags__id=tag_filter)  # اصلاح: tags__id
       
        # فیلتر یادآور
        reminder_filter = self.request.GET.get("reminder_filter")
        if reminder_filter == "enabled":
            queryset = queryset.filter(reminder_enabled=True)
        elif reminder_filter == "disabled":
            queryset = queryset.filter(reminder_enabled=False)
       
        # فیلتر وضعیت (جدید)
        status_filter = self.request.GET.get("status_filter")
        if status_filter == "completed":
            queryset = queryset.filter(finished=True)
        elif status_filter == "pending":
            queryset = queryset.filter(finished=False)
       
        # مرتب‌سازی
        sort_by = self.request.GET.get("sort", "due_date")
        if sort_by == "priority":
            queryset = queryset.order_by("priority", "due_date")  # priority صعودی (1 تا 5)
        elif sort_by == "-priority":
            queryset = queryset.order_by("-priority", "due_date")
        elif sort_by == "created":
            queryset = queryset.order_by("-created_at")
        elif sort_by == "title":
            queryset = queryset.order_by("title")
        else:
            queryset = queryset.order_by("due_date")
       
        return queryset
   
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["filter_form"] = TaskFilterForm(self.request.GET, user=self.request.user)
        context["current_filters"] = self.request.GET
       
        # آمار برای داشبورد
        tasks = Task.objects.filter(user=self.request.user)
        context["total_tasks"] = tasks.count()
        context["completed_tasks"] = tasks.filter(finished=True).count()
        context["pending_tasks"] = tasks.filter(finished=False).count()
        context["overdue_tasks"] = tasks.filter(
            finished=False,
            due_date__lt=timezone.now()
        ).count()
       
        
        return context



        
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # اضافه کردن فرم فیلتر به کانتکست
        context["filter_form"] = TaskFilterForm(self.request.GET, user=self.request.user)
        
        # آمار برای داشبورد
        context["total_tasks"] = Task.objects.filter(user=self.request.user).count()
        context["completed_tasks"] = Task.objects.filter(user=self.request.user, finished=True).count()
        context["pending_tasks"] = Task.objects.filter(user=self.request.user, finished=False).count()
        context["overdue_tasks"] = Task.objects.filter(
            user=self.request.user, 
            finished=False, 
            due_date__lt=timezone.now()
        ).count()
        
        return context








class TaskDetailView(LoginRequiredMixin , DetailView) :
    model = Task
    form_class = TaskForm
    template_name = "Manager/task-detail.html"
    context_object_name = "task"
    
    def get_request(self) :
        return Task.objects.filter(user = self.request.user)
    



class TaskCreateView(LoginRequiredMixin , CreateView) :
    model = Task
    form_class = TaskForm
    template_name = "Manager/task_form.html"
    success_url = reverse_lazy("Manager:home")
    
    def form_valid(self , form) :
        form.instance.user = self.request.user
        messages.success(self.request , "Task Created Successfully!")
        return super().form_valid(form)
    
    def form_invalid(self , form) :
        messages.error(self.request , "Your Informations Are Invalid!")
        return super().form_invalid(form)
    
    def get_context_data(self , **kwargs) :
        context = super().get_context_data(**kwargs)
        context["title"] = "Create New Task!"
        return context
    
    
    



class TaskUpdateView(LoginRequiredMixin , UpdateView) :
    model = Task
    form_class = TaskForm
    template_name = "Manager/task_form.html"
    success_url = reverse_lazy("Manager:dashbord")
    
    def get_queryset(self) :
        return Task.objects.filter(user = self.request.user)
    
    def form_valid(self , form) :
        messages.success(self.request , "Task Updated Successfully!")
        return super().form_valid(form)
    
    def get_context_data(self , **kwargs) :
        context = super().get_context_data(**kwargs)
        context["title"] = "Edit Task"
        return context
    
    
    
    
    
    
class TaskDeleteView(LoginRequiredMixin , DeleteView) :
    model = Task
    template_name = "Manager/task_confrim_delete.html"
    success_url = reverse_lazy("Manager:dashbord")
    
    def get_queryset(self) :
        return Task.objects.filter(user = self.request.user)
    
    def delete(self , request , *args , **kwargs) :
        messages.success(self.request , "Task Deleted Successfully!")
        return super(request , *args , **kwargs)
    
    
    
    

    
    
    
    
    
@login_required
def complete_task(request , pk) :
    task = get_object_or_404(Task , pk=pk , user=request.user)
    if request.method == "POST" :
        if not task.finished :
            task.finished = True
            task.completed_at = timezone.now()
            task.save()
            messages.success(request , f" Task '{task.title}' completed ")
        else :
            messages.error(request , "Your Task Is Already Completed!")
            next_url = request.POST.get(reverse_lazy("Manager:dashbord"))
            return redirect(next_url)
    return redirect("Manager:dashbord")





@login_required
def restore_task(request , pk) :
    task = get_object_or_404(Task , pk=pk ,user=request.user)
    if request.method == "POST" :
        if task.finished :
            task.finished = False
            task.save()
            
            
            
            

#Register And Login




class RegisterView(CreateView) :
    form_class = CustomRegisterForm
    template_name = "registrations/signup.html"
    success_url = reverse_lazy("Manager:dashbord")
    
    def form_valid(self , form) :
        user = form.save()
        login(self.request , user)
        messages.success(self.request , f"Wellcome {user.username} To TaskMaster! Your account has been created successfully!")
        return super().form_valid(form)
    
    def form_invalid(self , form) :
        messages.error(self.request , "Pless Solve The Issue Below!")
        return super().form_invalid(form)
    
    def get_context_data(self , **kwargs) :
        context = super().get_context_data(**kwargs)
        context["title"] = "register"
        return context
    
    
    
    
class CustomLoginView(LoginView) :
    form_class = CustomLoginForm
    template_name = "registrations/login.html"
    redirect_authenticated_user = True
    
    def get_success_url(self) :
        return reverse_lazy("Manager:dashbord")
    
    def form_valid(self , form) :
        username = form.cleaned_data.get("username")
        messages.success(self.request , f"Wellcome Back {username} To TaskMaster!")
        return super().form_valid(form)
    
    def form_invalid(self , form) :
        messages.error(self.request , "Invalid UserName Or Password!")
        return super().form_invalid(form)
    
    
    
    
class ChangeUsernameView(LoginRequiredMixin , UpdateView) :
    model = CustomUser
    fields = ["username"]
    template_name = "Manager/change_username.html"
    success_url = reverse_lazy("Manager:dashbord")
    
    def get_object(self) :
        return self.request.user
    
    def form_valid(self , form) :
        try :
            new_username = form.cleaned_data["username"]
            self.request.user.change_username(new_username)
            messages.success(self.request , f"Your Username Changed To {new_username} Successfully!")
            return super().form_valid(form)
        except ValueError as E :
            messages.error(self.request , str(E))
            return self.form_invalid(form)
        
    def get_context_data(self , **kwargs) :
        context = super().get_context_data(**kwargs)
        context["can_change"] = self.request.user.can_change_username
        return context