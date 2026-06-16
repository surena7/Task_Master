from django.db import models
from django.conf import settings
from django.utils import timezone
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.utils import timezone
from django.core.validators import validate_email
from django.core.exceptions import ValidationError






class Tag(models.Model) :
    user = models.ForeignKey(settings.AUTH_USER_MODEL , on_delete=models.CASCADE , related_name="tags" , null=True , blank=True)
    name = models.CharField(max_length=30 , unique=True)
    color = models.CharField(max_length=30 , default="#ffffff")
    def __str__(self) :
        return self.name
    class Meta :
        unique_together = [["name" , "user"]]




# class RecurringRule(models.Model) :
#     TYPE = [
#         ("daily","Daily"),
#         ("weekly","Weekly"),
#         ("monthly","Monthly"),
#         ("yearly","Yearly"),
#         ("custom","Custom"),
#     ]
    
#     WEEKDAYS = [
#         (1,"Monday"),
#         (2,"Tuseday"),
#         (3,"Wednesday"),
#         (4,"Thursday"),
#         (5,"Friday"),
#         (6,"Sunday"),
#         (7,"Saturday"),
#     ]
     
     
#     type = models.CharField(max_length=30 , choices=TYPE , default="custom")
#     interval = models.PositiveIntegerField(default=1 , help_text = "day , week , month ")




class Task(models.Model):
    
    PRIORITY = (
            ("1","📋 Neither"),
            ("2","⏰ Urgent, not important"),
            ("3","🗂️ Neither urgent not important"),
            ("4","📌 Important, not urgent"),
            ("5","⚡ Urgent & Important"),
    )
    
    REMINDER_OPTIONS = (
        ("none","No Reminder"),
        ("before","Send Reminder Befor Due Date"),
        ("custom","Custom Reminder Date"),
    )
    

    
    title = models.CharField(max_length=100)
    user = models.ForeignKey(settings.AUTH_USER_MODEL , on_delete=models.CASCADE)
    priority = models.CharField(max_length=30 , choices=PRIORITY , default="3")
    description = models.TextField(blank=True)
    tags = models.ManyToManyField(Tag , blank=True , related_name="tasks")
    finished = models.BooleanField(default=False)
    # day_finished_at = models.CharField(max_length=30 , choices=WEEKDAYS , default="1")
    due_date = models.DateTimeField(db_index=True, verbose_name="Due Date")
    start_date = models.DateTimeField(null=True, blank=True)
    reminder_enabled = models.BooleanField(default=False)
    reminder_type = models.CharField(max_length=30 , choices=REMINDER_OPTIONS , default="none")
    reminder_date = models.DateTimeField(null=True, blank=True)
    reminder_sent = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    estimated_minutes = models.PositiveIntegerField(null=True, blank=True)
    spent_minutes = models.PositiveIntegerField(default=0)
    def __str__(self) :
        return self.title
    # وقتی تسک کامل شد زمان اتمام را ثبت کنه
    def save(self , *args , **kwargs) :
        if self.finished and not self.completed_at :
            self.completed_at = timezone.now()
        super().save(*args , **kwargs)
    # Do we need a reminder ?
    def needs_reminder(self) :
        if not self.reminder_enabled :
            return False
        if self.reminder_sent :
            return False
        if self.finished :
            return False
        
        now = timezone.now()
        if self.reminder_type == "custom" and self.reminder_date :
            return now >= self.reminder_date
        
        if self.reminder_type == "before" and self.due_date :
            reminder_time = self.due_date-timezone.timedelta(hours = 1)
            return now >= reminder_time
        
        if self.reminder_type == "on_time" and self.due_date :
            return now >= self.due_date
            
        return False            
        
    def reminder_mark_sent(self) :
        self.reminder_sent = True
        self.save(update_fileds = ["reminder_sent"])








class CustomUserManager(BaseUserManager):
    """مدیریت سفارشی برای ساخت کاربر با ایمیل"""
   
    def create_user(self, email, password=None, **extra_fields):
        """ساخت کاربر معمولی"""
        if not email:
            raise ValueError('Email is required!')
       
        email = self.normalize_email(email)
        validate_email(email)  # اعتبارسنجی ایمیل
       
        # ساخت نام کاربری موقت از ایمیل
        username = email.split('@')[0]
        # اطمینان از یکتا بودن
        base_username = username
        counter = 1
        while self.model.objects.filter(username=username).exists():
            username = f"{base_username}{counter}"
            counter += 1
       
        user = self.model(
            email=email,
            username=username,
            **extra_fields
        )
        user.set_password(password)
        user.save(using=self._db)
        return user
   
    def create_superuser(self, email, password=None, **extra_fields):
        """ساخت ادمین"""
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)
       
        return self.create_user(email, password, **extra_fields)


class CustomUser(AbstractUser):
    """مدل کاربر سفارشی با ایمیل به عنوان فیلد اصلی"""
   
    # حذف نیازمندی username (اما نگهش می‌داریم برای سازگاری)
    username = models.CharField(
        max_length=150,
        unique=True,
        blank=True,
        null=True,
        help_text="Optional. You can change this later in your profile."
    )
   
    # ایمیل به عنوان فیلد اصلی
    email = models.EmailField(
        unique=True,
        validators=[validate_email],
        error_messages={
            'unique': "This email is already registered!",
        }
    )
   
    # فیلدهای اضافی
    can_change_username = models.BooleanField(default=True)
    username_changed_at = models.DateTimeField(null=True, blank=True)
   
    USERNAME_FIELD = 'email'  # فیلد اصلی برای لاگین
    REQUIRED_FIELDS = []  # فیلدهای اجباری برای createsuperuser
   
    objects = CustomUserManager()
   
    def save(self, *args, **kwargs):
        # اگر username خالی بود، از ایمیل بساز
        if not self.username:
            base_username = self.email.split('@')[0]
            username = base_username
            counter = 1
            while CustomUser.objects.filter(username=username).exclude(pk=self.pk).exists():
                username = f"{base_username}{counter}"
                counter += 1
            self.username = username
        super().save(*args, **kwargs)
   
    def change_username(self, new_username):
        """تغییر نام کاربری با اعتبارسنجی"""
        if not self.can_change_username:
            raise ValueError("You cannot change your username anymore!")
       
        if CustomUser.objects.filter(username=new_username).exclude(pk=self.pk).exists():
            raise ValueError("This username is already taken!")
       
        if len(new_username) < 3:
            raise ValueError("Username must be at least 3 characters!")
       
        if len(new_username) > 150:
            raise ValueError("Username must be less than 150 characters!")
       
        self.username = new_username
        self.can_change_username = False
        self.username_changed_at = timezone.now()
        self.save()
   
    def __str__(self):
        return self.email