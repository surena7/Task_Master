from Manager.models import Task
from django.utils import timezone


# می خواهیم تمام تسک هایی که نیاز به یاداوری دارند را پیدا کنیم

def check_and_send_reminders() :
    tasks = Task.objects.filter(finished = False , reminder_enabled = True , reminder_sent = False)
    for task in tasks :
        if task.needs_reminder() :
            send_reminder_to_user(task)
            task.mark_reminder_sent()
            print(f"Reminder Sent For : {task.title}")



def send_reminder_to_user(task) :
     print(f"""
    ========================================
    REMINDER FOR: {task.user.username}
    Task: {task.title}
    Due: {task.due_date}
    Priority: {task.get_priority_display()}
    Description: {task.description}
    ========================================
    """)
     
     
 # مثال ارسال ایمیل ساده:
    # from django.core.mail import send_mail
    # send_mail(
    #     f'Reminder: {task.title}',
    #     f'Your task "{task.title}" is due on {task.due_date}',
    #     'noreply@yourapp.com',
    #     [task.user.email],
    #     fail_silently=True,
    # )
