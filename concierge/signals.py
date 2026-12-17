from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from .models import ServiceRequest


@receiver([post_save, post_delete], sender=ServiceRequest)
def sync_stay_session_bill(sender, instance, **kwargs):
    if instance.stay_session:
        instance.stay_session.recalculate_total()
        
        
        
        
        