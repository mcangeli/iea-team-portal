from django.urls import path

from . import host_show_family_views, host_show_ops_views, host_show_views

from .visiting_views import visiting_entries

from .horse_grid import horse_grid

from .visiting_horses import review_horse, visiting_coggins

from .barn_hoofprint import barn_hoofprint

from .team_rides import team_rides

urlpatterns = [
    path("shows/<int:show_pk>/team-rides/", team_rides, name="team_rides"),
    path("shows/<int:show_pk>/host/requests/<int:request_pk>/hoofprint.pdf", barn_hoofprint, name="barn_hoofprint"),
    path("shows/<int:show_pk>/host/offers/<int:offer_pk>/coggins/", visiting_coggins, name="visiting_coggins"),
    path("shows/<int:show_pk>/host/offers/<int:offer_pk>/", review_horse, name="review_horse"),
    path("shows/<int:show_pk>/host/grid/", horse_grid, name="horse_grid"),
    path("shows/<int:show_pk>/host/entries/", visiting_entries, name="visiting_entries"),
    path("shows/<int:show_pk>/host/entries/<int:pk>/", visiting_entries, name="edit_visiting_entry"),
    path("dashboard/show-manager/", host_show_views.dashboard_show_manager, name="dashboard_show_manager"),
    path("host-shows/", host_show_views.host_show_list, name="host_show_list"),
    path("shows/<int:show_pk>/host/", host_show_views.host_show_workspace, name="host_show_workspace"),
    path("shows/<int:show_pk>/host/edit/", host_show_views.host_show_edit, name="host_show_edit"),
    path("shows/<int:show_pk>/host/complete/", host_show_views.host_show_mark_complete, name="host_show_mark_complete"),
    path("shows/<int:show_pk>/host/reopen/", host_show_views.host_show_reopen, name="host_show_reopen"),
    path("shows/<int:show_pk>/host/command-center/", host_show_ops_views.host_command_center, name="host_command_center"),
    path("shows/<int:show_pk>/host/family/", host_show_family_views.host_family_information, name="host_family_information"),
    path("shows/<int:show_pk>/host/family/publish/", host_show_family_views.host_family_publication_edit, name="host_family_publication_edit"),
    path("shows/<int:show_pk>/host/manager/add/", host_show_views.show_manager_add, name="show_manager_add"),
    path("shows/<int:show_pk>/host/manager/<int:assignment_pk>/remove/", host_show_views.show_manager_remove, name="show_manager_remove"),
    path("shows/<int:show_pk>/host/staff/add/", host_show_views.host_staff_add, name="host_staff_add"),
    path("shows/<int:show_pk>/host/staff/<int:staff_pk>/edit/", host_show_views.host_staff_edit, name="host_staff_edit"),
    path("shows/<int:show_pk>/host/staff/<int:staff_pk>/remove/", host_show_views.host_staff_remove, name="host_staff_remove"),
    path("shows/<int:show_pk>/host/readiness/add/", host_show_ops_views.host_checkpoint_add, name="host_checkpoint_add"),
    path("shows/<int:show_pk>/host/readiness/<int:checkpoint_pk>/edit/", host_show_ops_views.host_checkpoint_edit, name="host_checkpoint_edit"),
    path("shows/<int:show_pk>/host/readiness/<int:checkpoint_pk>/complete/", host_show_ops_views.host_checkpoint_complete, name="host_checkpoint_complete"),
    path("shows/<int:show_pk>/host/duties/add/", host_show_ops_views.host_duty_add, name="host_duty_add"),
    path("shows/<int:show_pk>/host/duties/<int:duty_pk>/edit/", host_show_ops_views.host_duty_edit, name="host_duty_edit"),
    path("shows/<int:show_pk>/host/duties/<int:duty_pk>/status/", host_show_ops_views.host_duty_status, name="host_duty_status"),
]
