from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone
from .models import Task
import threading


def sent_reminder_task(task) :
    from .reminder_check import send_reminder_to_user
    send_reminder_to_user(task)
    
    
    
    

@receiver(post_save,sender = Task)
def check_new_task_reminder(sender , instance , created , **kwargs) :
    if created and instance.reminder_enabled and not instance.reminder_sent :
        if instance.needs_reminder() :
            threading.Thread(target=sent_reminder_task, args=(instance,)).start()
