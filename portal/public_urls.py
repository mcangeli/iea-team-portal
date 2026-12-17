from django.urls import path

from portal.view_modules.public_site import (
    public_live_board,
    public_rider_detail,
    public_riders,
    public_schedule,
    public_show_detail,
    public_site_home,
)


from .horse_grid import course_download, team_request

urlpatterns = [
    path("public/<slug:site_slug>/shows/<slug:show_slug>/teams/", team_request, name="team_request"),
    path("public/<slug:site_slug>/shows/<slug:show_slug>/courses/<int:pk>/", course_download, name="course_download"),
    path("public/<slug:site_slug>/", public_site_home, name="public_site_home"),
    path("public/<slug:site_slug>/riders/", public_riders, name="public_riders"),
    path(
        "public/<slug:site_slug>/riders/<int:person_pk>/",
        public_rider_detail,
        name="public_rider_detail",
    ),
    path(
        "public/<slug:site_slug>/live/",
        public_live_board,
        name="public_live_board",
    ),
    path(
        "public/<slug:site_slug>/schedule/",
        public_schedule,
        name="public_schedule",
    ),
    path(
        "public/<slug:site_slug>/shows/<slug:show_slug>/",
        public_show_detail,
        name="public_show_detail",
    ),
]
