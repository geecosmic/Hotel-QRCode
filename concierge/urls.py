from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy
# from . import views
from . import complaints, exports
from . import views, voids, lodging, room_status, tax_views
from concierge import views as concierge_views

urlpatterns = [
    
    path("login/", concierge_views.rate_limited_login, name="login"),
    # Guest QR portal
    path("r/<str:qr_token>/", views.guest_hub_view, name="guest_hub"),
    path("r/<str:qr_token>/menu/", views.guest_menu_view, name="guest_menu"),
    path("r/<str:qr_token>/food/", views.guest_menu_view, {"section": "food"}, name="guest_food"),
    path("r/<str:qr_token>/drinks/", views.guest_menu_view, {"section": "drinks"}, name="guest_drinks"),
    path("r/<str:qr_token>/requests/", views.guest_menu_view, {"section": "services"}, name="guest_requests"),
    path("r/<str:qr_token>/bill/", views.guest_bill_view, name="guest_bill"),

    # Staff / reception
    path("", views.reception_grid_view, name="home_reception"),
    path("reception/", views.reception_grid_view, name="reception_grid"),
    path("reception/rooms/<uuid:room_id>/checkin/", views.room_checkin_view, name="room_checkin"),
    path("reception/stays/<uuid:stay_id>/folio/", views.stay_folio_view, name="stay_folio"),
    path("reception/stays/<uuid:stay_id>/checkout/", views.stay_checkout_view, name="stay_checkout"),

    # Staff order board
    path("reception/orders/", views.staff_orders_board_view, name="staff_orders_board"),
    path("reception/orders/poll/", views.staff_orders_poll_partial, name="staff_orders_poll"),
    path("reception/orders/<uuid:req_id>/advance/", views.advance_request_status, name="advance_request"),

    # Staff menu management
    path("reception/menu/", views.staff_menu_list, name="staff_menu_list"),
    path("reception/menu/add/", views.staff_menu_add, name="staff_menu_add"),
    path("reception/menu/<uuid:item_id>/edit/", views.staff_menu_edit, name="staff_menu_edit"),
    path("reception/menu/<uuid:item_id>/toggle/", views.staff_menu_toggle, name="staff_menu_toggle"),

    # Staff settings
    path("reception/settings/", views.staff_settings, name="staff_settings"),
    path("reception/settings/save/", views.staff_settings_save, name="staff_settings_save"),
    
    # Staff room management
    path("reception/rooms/manage/", views.staff_rooms_list, name="staff_rooms_list"),
    path("reception/rooms/manage/add/", views.staff_rooms_add, name="staff_rooms_add"),
    path("reception/rooms/manage/<uuid:room_id>/edit/", views.staff_rooms_edit, name="staff_rooms_edit"),
    path("reception/rooms/manage/<uuid:room_id>/toggle/", views.staff_rooms_toggle, name="staff_rooms_toggle"),
    path("reception/rooms/manage/<uuid:room_id>/delete/", views.staff_rooms_delete, name="staff_rooms_delete"),
    path("reception/qr-codes/<uuid:room_id>/", views.reception_qr_single_view, name="reception_qr_single"),
    
    
        # Staff accounts
    path("reception/staff/", views.staff_users_list, name="staff_users_list"),
    path("reception/staff/add/", views.staff_users_add, name="staff_users_add"),
    path("reception/staff/<int:user_id>/delete/", views.staff_users_delete, name="staff_users_delete"),

    # Staff QR codes (stub, replaced in Part 14)
    path("reception/qr-codes/", views.reception_qr_codes_view, name="reception_qr_codes"),
    
    #redirect qr code
    path("q/<str:alias>/", views.qr_alias_redirect, name="qr_alias_redirect"),
    path("r/<str:qr_token>/verify/", views.guest_verify_view, name="guest_verify"),
    
    
    
    # Categories management
    path("reception/categories/", views.staff_categories_list, name="staff_categories_list"),
    path("reception/categories/add/", views.staff_categories_add, name="staff_categories_add"),
    path("reception/categories/<uuid:cat_id>/edit/", views.staff_categories_edit, name="staff_categories_edit"),
    path("reception/categories/<uuid:cat_id>/delete/", views.staff_categories_delete, name="staff_categories_delete"),
    path("reception/categories/<uuid:cat_id>/move-up/", views.staff_categories_move_up, name="staff_categories_move_up"),
    path("reception/categories/<uuid:cat_id>/move-down/", views.staff_categories_move_down, name="staff_categories_move_down"),
    
    # Payment + History
    path("reception/stays/<uuid:stay_id>/payment/", views.stay_record_payment, name="stay_record_payment"),
    path("reception/reports/", views.staff_reports, name="staff_reports"),
    path("reception/password/", auth_views.PasswordChangeView.as_view(
        template_name="staff/password.html", success_url=reverse_lazy("password_change_done")),
        name="password_change"),
    path("reception/password/done/", auth_views.PasswordChangeDoneView.as_view(
        template_name="staff/password.html", extra_context={"done": True}),
        name="password_change_done"),
    path("reception/history/", views.staff_history_view, name="staff_history"),
    
        # Guest order cancellation (pending only)
    path("r/<str:qr_token>/orders/<uuid:req_id>/cancel/",
         views.guest_cancel_order, name="guest_cancel_order"),

    # Staff order cancellation
    path("reception/orders/<uuid:req_id>/cancel/",
         views.staff_cancel_order, name="staff_cancel_order"),
    path("reception/orders/<uuid:req_id>/items/<int:item_index>/cancel/",
         views.staff_cancel_order_item, name="staff_cancel_order_item"),
    
    # Staff Enter's Order Manually===
    path("reception/stays/<uuid:stay_id>/order/", views.staff_new_order, name="staff_new_order"),
    
    path("reception/orders/<uuid:req_id>/void/", voids.staff_void_order, name="staff_void_order"),
    
    path("reception/rooms/<uuid:room_id>/register/", lodging.register_guest, name="register_guest"),
    path("reception/stays/<uuid:stay_id>/registration/", lodging.registration_record, name="registration_record"),
    
    path("reception/room-status/", room_status.room_status_page, name="room_status"),
    
    
    path("r/<str:qr_token>/bill/partial/", views.guest_bill_partial, name="guest_bill_partial"),
    
    path("reception/settings/taxes/", tax_views.save_tax_settings, name="save_tax_settings"),
    path("reception/history/export/", exports.stay_history_csv, name="staff_history_export"),
    
    path("reception/history/daily-sales/", exports.daily_sales_csv, name="staff_daily_sales"),
    path("reception/complaints/", complaints.staff_complaints, name="staff_complaints"),
    path("reception/complaints/<int:complaint_id>/resolve/", complaints.staff_complaint_resolve,
         name="staff_complaint_resolve"),
    path("r/<str:qr_token>/complaint/", complaints.guest_complaint, name="guest_complaint"),
    
    

]


