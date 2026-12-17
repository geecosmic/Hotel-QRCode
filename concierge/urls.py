from django.urls import path
from . import views



from django.urls import path
from . import views

urlpatterns = [
    # Guest QR portal
    path("h/<slug:hotel_slug>/r/<str:qr_token>/", views.guest_hub_view, name="guest_hub"),
    path("h/<slug:hotel_slug>/r/<str:qr_token>/menu/", views.guest_menu_view, name="guest_menu"),
    path("h/<slug:hotel_slug>/r/<str:qr_token>/food/", views.guest_menu_view, {"section": "food"}, name="guest_food"),
    path("h/<slug:hotel_slug>/r/<str:qr_token>/drinks/", views.guest_menu_view, {"section": "drinks"}, name="guest_drinks"),
    path("h/<slug:hotel_slug>/r/<str:qr_token>/requests/", views.guest_menu_view, {"section": "services"}, name="guest_requests"),
    path("h/<slug:hotel_slug>/r/<str:qr_token>/bill/", views.guest_bill_view, name="guest_bill"),
    path("h/<slug:hotel_slug>/r/<str:qr_token>/tracker/", views.guest_tracker_partial, name="guest_tracker_partial"),

    # Staff / reception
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
    path("reception/rooms/manage/<uuid:room_id>/regenerate-qr/", views.staff_rooms_regenerate_qr, name="staff_rooms_regenerate_qr"),
    path("reception/qr-codes/<uuid:room_id>/", views.reception_qr_single_view, name="reception_qr_single"),

    # Staff QR codes (stub, replaced in Part 14)
    path("reception/qr-codes/", views.reception_qr_codes_view, name="reception_qr_codes"),
    
]





# urlpatterns = [
#     # Guest QR portal
#     path("h/<slug:hotel_slug>/r/<str:qr_token>/", views.guest_hub_view, name="guest_hub"),
#     path("h/<slug:hotel_slug>/r/<str:qr_token>/menu/", views.guest_menu_view, name="guest_menu"),
#     path("h/<slug:hotel_slug>/r/<str:qr_token>/bill/", views.guest_bill_view, name="guest_bill"),
#     path("h/<slug:hotel_slug>/r/<str:qr_token>/tracker/", views.guest_tracker_partial, name="guest_tracker_partial"),

#     # Staff / reception
#     path("reception/", views.reception_grid_view, name="reception_grid"),
#     path("reception/rooms/<uuid:room_id>/checkin/", views.room_checkin_view, name="room_checkin"),
#     path("reception/stays/<uuid:stay_id>/folio/", views.stay_folio_view, name="stay_folio"),
#     path("reception/stays/<uuid:stay_id>/checkout/", views.stay_checkout_view, name="stay_checkout"),

#     # Staff order board
#     path("reception/orders/", views.staff_orders_board_view, name="staff_orders_board"),
#     path("reception/orders/poll/", views.staff_orders_poll_partial, name="staff_orders_poll"),
#     path("reception/orders/<uuid:req_id>/advance/", views.advance_request_status, name="advance_request"),

#     # Staff menu, settings, QR (stubs for now)
    
#     path("reception/settings/", views.staff_settings, name="staff_settings"),
#     path("reception/settings/save/", views.staff_settings_save, name="staff_settings_save"),

#     path("reception/qr-codes/", views.reception_qr_codes_view, name="reception_qr_codes"),
#     path("reception/menu/", views.staff_menu_list, name="staff_menu_list"),
#     path("reception/menu/add/", views.staff_menu_add, name="staff_menu_add"),
#     path("reception/menu/<uuid:item_id>/edit/", views.staff_menu_edit, name="staff_menu_edit"),
#     path("reception/menu/<uuid:item_id>/toggle/", views.staff_menu_toggle, name="staff_menu_toggle"),
    
#     path("h/<slug:hotel_slug>/r/<str:qr_token>/food/", views.guest_menu_view, {"section": "food"}, name="guest_food"),
#     path("h/<slug:hotel_slug>/r/<str:qr_token>/drinks/", views.guest_menu_view, {"section": "drinks"}, name="guest_drinks"),
# ]


