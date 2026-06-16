from django import forms
from Manager.models import Task , Tag
from django.utils import timezone
from django.db import models
from django.contrib.auth.forms import UserCreationForm , AuthenticationForm
from django.contrib.auth.models import User 
from django.core.exceptions import ValidationError
from .validators import CustomPasswordValidator
from .models import CustomUser




class TaskForm(forms.ModelForm) :
    class Meta :
        model = Task
        fields = ["title" , "priority" , "description" , "tags" , "due_date" , "start_date" , "reminder_date" , "reminder_type" , "reminder_enabled" , "finished"]
        widgets = {
            "title":forms.TextInput(attrs={"class":"form-control" , "placeholder":"Task Title"}),
            "description":forms.Textarea(attrs={"class":"form-control" , "placeholder":"A Description For Your Task ..." , "rows":4}),
            "priority":forms.Select(attrs={"class":"form-select"}),
            "start_date":forms.DateTimeInput(attrs={"class":"form-control" , "type":"datetime_local"}),
            "due_date":forms.DateTimeInput(attrs={"class":"form-control" , "type":"datetime_local"}),
            "reminder_date":forms.DateTimeInput(attrs={"class":"form-control" , "type":"datetime_local"}),
            "reminder_enabled":forms.CheckboxInput(attrs={"class":"form-check-input"}),
            "reminder_type":forms.Select(attrs={"class":"form-select"}),
            "finished":forms.CheckboxInput(attrs={"class":"form-check"}),
            "tags":forms.SelectMultiple(attrs={"class":"form-select"}),
        }

    def clean_due_date(self) :
        due_date = self.cleaned_data.get("due_date")
        if due_date and due_date < timezone.now() :
            raise forms.ValidationError("DueDate Cant Be In The Past !")
        return due_date
        
        
    def clean_reminder_date(self) :
        reminder_date = self.cleaned_data.get("reminder_date")
        due_date = self.cleaned_data.get("due_date")
        reminder_type = self.cleaned_data.get("reminder_type")
        reminder_enabled = self.cleaned_data.get("reminder_enabled")
        if reminder_enabled and reminder_type == "custom" :
            if not reminder_date :
                raise forms.ValidationError("You Have To Set A Reminder Date!")
            if due_date and reminder_date > due_date :
                raise forms.ValidationError("Reminder Date Can't Be After Due Date!")
            if reminder_date < timezone.now() :
                raise forms.ValidationError("Reminder Date Can't Be In The Past!")
        return reminder_date                


    def clean(self) :
        cleaned_data = super().clean()
        reminder_enabled = cleaned_data.get("reminder_enabled")
        reminder_type = cleaned_data.get("reminder_type")
        if reminder_enabled and reminder_type == "none" :
            raise forms.ValidationError("Pleass Select A Reminder Type!")
        return cleaned_data
            
            


class TagsForm(forms.ModelForm) :
    class Meta :
        model = Tag
        fields = ["name","color"]
        widgets = {
            "name":forms.TextInput(attrs={"class":"form-control" , "placeholder":"Tag Name"}),
            "color":forms.TextInput(attrs={"class":"form-control" , "type":"color"})
        }



class TaskFilterForm(forms.Form):
    FILTER_CHOICES = [
        ("all", "All"),
        ("today", "Today"),
        ("tomorrow", "Tomorrow"),
        ("this week", "This Week"),
        ("overdue", "Overdue"),
    ]
   
    date_filter = forms.ChoiceField(
        choices=FILTER_CHOICES,
        required=False,
        widget=forms.Select(attrs={"class": "form-select"})
    )
    priority_filter = forms.ChoiceField(
        choices=[("", "All Priorities")] + list(Task.PRIORITY),
        required=False,
        widget=forms.Select(attrs={"class": "form-select"})
    )
    tag_filter = forms.ModelChoiceField(
        queryset=Tag.objects.none(),
        required=False,
        widget=forms.Select(attrs={"class": "form-select"})
    )
    reminder_filter = forms.ChoiceField(
        choices=[
            ("", "All Tasks"),
            ("enabled", "Reminder Enabled"),
            ("disabled", "Reminder Disabled")
        ],
        required=False,
        widget=forms.Select(attrs={"class": "form-select"})
    )
   
    # فیلتر وضعیت تکمیل
    status_filter = forms.ChoiceField(
        choices=[
            ("", "All Tasks"),
            ("completed", "Completed"),
            ("pending", "Pending")
        ],
        required=False,
        widget=forms.Select(attrs={"class": "form-select"})
    )
   
    def __init__(self, *args, **kwargs):
        user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)
        if user:
            self.fields["tag_filter"].queryset = Tag.objects.filter(
                models.Q(user=user) | models.Q(user__isnull=True)
            )
            
            
#Register Forms
            
            
            
class CustomRegisterForm(UserCreationForm) :
    email = forms.EmailField(required=True , widget = forms.EmailInput(attrs={"class":"form-control" , "placeholder":"exmapleemail@gamil.com" , "autofocus":True}) , label = "EmailAddress")
    password1 = forms.CharField(required = True , widget = forms.PasswordInput(attrs={"class":"form-control" , "placeholder":"Password"}) , label = "Password" , help_text = CustomPasswordValidator().get_help_text())        
    password2 = forms.CharField(required = True , widget = forms.PasswordInput(attrs={"class":"form-control" , "placeholder":"Your Password Again"}) , label = "Password Repeat")
    class Meta:
        model = CustomUser
        fields = ["email" , "password1" , "password2"]
    
    def clean_passwrod1(self) :
        password = self.cleaned_data.get("password1")
        validator = CustomPasswordValidator()    
        email = self.cleaned_data.get("email")
        temp_user = CustomUser(email = email) if email else None
        validator.validate(password , user = temp_user)
        return password
    
    def save(self , commit = True) :        
        user = super().save(commit = False)
        user.email = self.cleaned_data["email"]
        base_username = user.email.split("@")[0]        
        username = base_username
        counter = 1
        while CustomUser.objects.filter(username=username).exists() :
            username = f"{base_username} {counter}"
            counter += 1
        user.username = username
        if commit :
            user.save()
        return user
        
        
               
                


class CustomLoginForm(AuthenticationForm) :
    
    username = forms.EmailField(widget = forms.EmailInput(attrs = {"class":"form-control" , "placeholder":"Your EmailAddress"}) , label = "Email")
    password = forms.CharField(widget = forms.PasswordInput(attrs={"class":"form-control" , "placeholder":"Your Password"}) , label = "Password")
    
    def __init__(self , *args , **kwargs) :
        super().__init__(*args , **kwargs)
        self.fields["username"].widget.attrs.update({"autofocus":True})
            
    
    
    
    