"""Portrait Hoofprint sheets for individual visiting team submissions."""
from io import BytesIO

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.cache import never_cache
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas

from .host_show_views import _can_manage_host_show, _host_show


HEADINGS = [
    ("Open", "OF"), ("Open", "Flat"), ("V Int", "OF"), ("V Int", "Flat"),
    ("JV Nov", "OF"), ("JV Nov", "Flat"), ("JV Beg", "WTC"), ("JV Beg", "WT"),
    ("F Int", "OF"), ("F Int", "Flat"), ("F Nov", "OF"), ("F Nov", "Flat"),
    ("F Beg", "WTC"), ("F Beg", "WT"),
]


def class_labels(show):
    return {str(c.pk): c.class_number.strip() or c.name for c in show.classes.all()}


def render_barn_hoofprint(submission):
    output = BytesIO()
    pdf = Canvas(output, pagesize=letter)
    pdf.setTitle("Hoofprint Form")
    horses = [offer.snapshot for offer in submission.offers.order_by("pk")]
    labels = class_labels(submission.show)
    notes = []
    standard_codes = {f"H{i}" for i in range(1, 15)}

    def text(x, y, value, size=9, bold=False, center=False):
        pdf.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        draw = pdf.drawCentredString if center else pdf.drawString
        draw(x, y, str(value))

    def field(x, y, width, value, label, lines=1, size=9):
        value = " ".join(str(value or "").split())
        if not value:
            return
        wrapped = simpleSplit(value, "Helvetica", size, width)
        if len(wrapped) > lines or any(pdf.stringWidth(line, "Helvetica", size) > width for line in wrapped):
            notes.append((label, value))
            wrapped = [f"[{len(notes)}]"]
        for index, line in enumerate(wrapped):
            text(x, y - index * (size + 1), line, size)

    def footer():
        text(26, 25, f"ArenaLine   /   Submission {submission.pk}   /   As submitted", 8)
        text(540, 25, f"Page {pdf.getPageNumber()}", 8)
        pdf.showPage()

    if submission.horses:
        notes.append(("Original horse list", submission.horses))
    for start in range(0, max(1, len(horses)), 6):
        text(306, 754, "Hoofprint Form", 16, True, True)
        field(26, 731, 438, submission.show.name, "Show", size=11)
        text(480, 731, submission.show.show_date.strftime("%b %d, %Y"), 10)
        for y, title, value in [
            (709, "Team name", submission.team), (693, "Horse provider", submission.horse_provider or submission.barn),
            (677, "Coach", submission.coach), (661, "Barn", submission.barn),
        ]:
            text(26, y, title, 9, True)
            field(108, y, 302, value, title)
        text(425, 709, "Region", 9, True)
        field(470, 709, 112, submission.region, "Region")
        text(425, 693, "Horses contributed", 9, True)
        text(535, 693, len(horses) if horses or not submission.horses else "See list")
        text(26, 641, "Checked boxes indicate suitable classes.   Crop / spur: Y yes, N no, O optional.   Changes: S simple, F flying, E either.", 8)
        for offset in range(6):
            index = start + offset
            top = 628 - offset * 86
            horse = horses[index] if index < len(horses) else {}
            prefix = f"Horse {index + 1}"
            pdf.setLineWidth(.45)
            if index >= 10:
                break
            pdf.rect(26, top - 86, 560, 86)
            text(30, top - 13, index + 1, 8, True)
            for x, title in [(44,"Horse name"), (124,"Size / breed"), (202,"Ht limit"), (243,"Wt limit")]:
                text(x, top - 12, title, 7, True)
            field(44, top - 24, 77, horse.get("name"), prefix + " name", 2, 8)
            size = " / ".join(str(horse[k]) for k in ("height_hands", "size_type", "breed", "sex") if horse.get(k))
            field(124, top - 24, 75, size, prefix + " size / breed", 2, 8)
            field(202, top - 24, 38, horse.get("height_restriction_notes"), prefix + " height limit", 2, 8)
            field(243, top - 24, 35, horse.get("weight_restriction_notes"), prefix + " weight limit", 2, 8)
            for x, title, key in [(30,"Crop","crop_preference"), (85,"Spur","spur_preference"), (140,"Changes","lead_change")]:
                text(x, top - 45, title, 7, True)
                text(x + 34, top - 45, horse.get(key, "")[:1].upper(), 8)
            selected = horse.get("class_labels")
            if selected is None:
                selected = [labels.get(str(pk), f"Removed class #{pk}") for pk in horse.get("classes", [])]
            codes = {code.upper() for code in selected}
            other = [code for code in selected if code.upper() not in standard_codes]
            if other:
                field(188, top - 45, 89, "Also: " + ", ".join(other), prefix + " other classes", size=7)
            text(30, top - 56, "Riding description", 7, True)
            field(30, top - 68, 247, horse.get("riding_description"), prefix + " riding description", 2, 8)
            for number, (level, kind) in enumerate(HEADINGS, 1):
                x = 283 + (number - 1) * 21.6
                pdf.line(x, top, x, top - 86)
                text(x + 10.8, top - 13, number, 8, True, True)
                text(x + 10.8, top - 25, level, 5.5, True, True)
                text(x + 10.8, top - 34, kind, 6, False, True)
                pdf.rect(x + 4.8, top - 66, 12, 12)
                if f"H{number}" in codes:
                    pdf.setLineWidth(1.7)
                    pdf.line(x + 6, top - 60, x + 10, top - 64)
                    pdf.line(x + 10, top - 64, x + 16, top - 55)
                    pdf.setLineWidth(.45)
        text(26, 94, "Typed signature", 8, True)
        field(26, 76, 300, submission.signed_by, "Typed signature", size=11)
        pdf.line(26, 69, 326, 69)
        text(368, 76, timezone.localtime(submission.submitted).strftime("Submitted %b %d, %Y, %I:%M %p %Z"), 8)
        if notes:
            text(26, 48, "Bracketed numbers refer to the attached submission notes.", 8)
        footer()

    y = 0
    for number, (label, value) in enumerate(notes, 1):
        for paragraph in [f"[{number}] {label}", *value.splitlines()]:
            # Bound long unbroken strings as well as normal word-wrapped text.
            for line in simpleSplit(paragraph, "Helvetica", 10, 550):
                while line:
                    if y < 55:
                        if y:
                            footer()
                        text(26, 750, "Hoofprint Form / Submission notes", 14, True)
                        y = 724
                    length = len(line)
                    while pdf.stringWidth(line[:length], "Helvetica", 10) > 550:
                        length //= 2
                    text(26, y, line[:length], 10)
                    line = line[length:]
                    y -= 14
        y -= 10
    if y:
        footer()
    pdf.save()
    return output.getvalue()


@login_required
@never_cache
def barn_hoofprint(request, show_pk, request_pk):
    show = _host_show(request, show_pk)
    if not _can_manage_host_show(request.user, show):
        raise PermissionDenied
    submission = get_object_or_404(show.team_requests, pk=request_pk)
    response = HttpResponse(render_barn_hoofprint(submission), content_type="application/pdf")
    barn = slugify(submission.barn) or "barn"
    response["Content-Disposition"] = f'inline; filename="hoofprint-{barn}-{submission.pk}.pdf"'
    return response
