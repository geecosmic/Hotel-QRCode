from django.db import migrations


def backfill(apps, schema_editor):
    """Give existing rows the hotel of the record they belong to."""
    for app, name, parent in (("core", "Payment", "stay_session"),
                              ("core", "GuestRegistration", "stay"),
                              ("concierge", "OrderAudit", "order")):
        Model = apps.get_model(app, name)
        for row in Model.objects.filter(hotel__isnull=True).select_related(parent):
            row.hotel_id = getattr(row, parent).hotel_id
            row.save(update_fields=["hotel"])

    # With one hotel so far, its staff accounts belong to it
    Hotel = apps.get_model("core", "Hotel")
    User = apps.get_model("auth", "User")
    StaffProfile = apps.get_model("core", "StaffProfile")
    if Hotel.objects.count() == 1:
        hotel = Hotel.objects.get()
        for user in User.objects.filter(is_superuser=False, staff_profile__isnull=True):
            StaffProfile.objects.create(user=user, hotel=hotel)


class Migration(migrations.Migration):
    dependencies = [("core", "0016_multi_tenant"), ("concierge", "0007_multi_tenant")]
    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
