from decimal import Decimal, InvalidOperation

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.contrib import messages
from django.utils import timezone
from django.utils.dateparse import parse_date

from .models import BOM, BOMItem
from po.models import PurchaseOrder
from django.core.paginator import Paginator
from django.db.models import Q, Count
from datetime import datetime
from django.template.loader import render_to_string
from django.http import HttpResponse


# ======================================================
# BOM LIST
# ======================================================
@login_required
def bom_list(request):
    q = request.GET.get("q", "").strip()

    qs = BOM.objects.select_related("po", "created_by")

    if q:
        qs = qs.filter(
            Q(bom_no__icontains=q)
            | Q(po__po_number__icontains=q)
            | Q(po__oa_number__icontains=q)
            | Q(created_by__username__icontains=q)
        )

    qs = qs.annotate(
        # Count how many IndentSubItems reference any BOMItem of this BOM
        # items = related_name on BOMItem → bom
        # indent_sub_items = related_name on IndentSubItem → bom_item
        indent_link_count=Count("items__indent_sub_items", distinct=True),
    ).order_by("-id")

    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(request, "bom/bom_list.html", {"page_obj": page_obj, "q": q})


# ======================================================
# BOM CREATE
# ======================================================
@login_required
def bom_create(request):
    po_id = ""
    bom_date = timezone.localdate().isoformat()
    rows, header_errors, has_row_errors = [], [], False

    if request.method == "POST":
        po_id = request.POST.get("purchase_order", "").strip()
        bom_date = request.POST.get("bom_date", "").strip()

        po = PurchaseOrder.objects.filter(id=po_id).first() if po_id.isdigit() else None
        if not po:
            header_errors.append("Select an OA Number.")
        if not parse_date(bom_date or ""):
            header_errors.append("Enter a valid BOM date.")

        rows, has_row_errors = _read_bom_rows(request.POST)
        if not rows:
            header_errors.append("Add at least one BOM item.")

        if not header_errors and not has_row_errors:
            with transaction.atomic():
                bom = BOM.objects.create(
                    po=po,
                    bom_no=BOM.generate_bom_no(po),
                    bom_date=bom_date,
                    created_by=request.user,
                )
                _save_bom_rows(bom, rows)
            messages.success(request, f"BOM {bom.bom_no} created successfully.")
            return redirect("bom:bom_list")

    return render(
        request,
        "bom/bom_form.html",
        {
            "mode": "create",
            "bom": None,
            "purchase_orders": PurchaseOrder.objects.order_by("-id"),
            "form_po_id": po_id,
            "form_date": bom_date,
            "rows": rows,
            "header_errors": header_errors,
            "has_row_errors": has_row_errors,
            "item_types": BOMItem.ITEM_TYPE_CHOICES,
        },
    )


# ======================================================
# BOM DETAIL
# ======================================================
@login_required
def bom_detail(request, pk):
    bom = get_object_or_404(BOM.objects.select_related("po", "created_by"), pk=pk)
    items = bom.items.all()

    # Count how many IndentSubItems reference any BOMItem of this BOM
    from indent.models import IndentSubItem

    indent_link_count = IndentSubItem.objects.filter(bom_item__bom=bom).count()

    return render(
        request,
        "bom/bom_detail.html",
        {
            "bom": bom,
            "items": items,
            "indent_link_count": indent_link_count,
        },
    )


# ======================================================
# BOM EDIT
# ======================================================
@login_required
def bom_edit(request, pk):
    bom = get_object_or_404(BOM.objects.select_related("po"), pk=pk)
    bom_date = bom.bom_date.isoformat()
    header_errors, has_row_errors = [], False

    if request.method == "POST":
        bom_date = request.POST.get("bom_date", "").strip()
        if not parse_date(bom_date or ""):
            header_errors.append("Enter a valid BOM date.")

        rows, has_row_errors = _read_bom_rows(request.POST)
        if not rows:
            header_errors.append("Add at least one BOM item.")

        # Lines removed on screen must not be ones an indent already uses
        from indent.models import IndentSubItem

        kept_ids = {int(r["line_id"]) for r in rows if r["line_id"].isdigit()}
        used = (
            IndentSubItem.objects.filter(bom_item__bom=bom)
            .exclude(bom_item_id__in=kept_ids)
            .values_list("bom_item__item", flat=True)
            .distinct()
        )
        if used:
            header_errors.append(
                "These items are used in an indent and cannot be removed: "
                + ", ".join(used)
            )

        if not header_errors and not has_row_errors:
            with transaction.atomic():
                bom.bom_date = bom_date
                bom.save(update_fields=["bom_date"])
                _save_bom_rows(bom, rows)
            messages.success(request, "BOM updated successfully.")
            return redirect("bom:bom_detail", pk=bom.id)
    else:
        rows = [_row_from_item(item) for item in bom.items.all()]

    return render(
        request,
        "bom/bom_form.html",
        {
            "mode": "edit",
            "bom": bom,
            "purchase_orders": PurchaseOrder.objects.filter(id=bom.po_id),
            "form_po_id": str(bom.po_id),
            "form_date": bom_date,
            "rows": rows,
            "header_errors": header_errors,
            "has_row_errors": has_row_errors,
            "item_types": BOMItem.ITEM_TYPE_CHOICES,
        },
    )


# ======================================================
# BOM DELETE
# ======================================================
@login_required
def bom_delete(request, pk):
    bom = get_object_or_404(BOM, pk=pk)

    if request.method == "POST":
        from indent.models import IndentSubItem

        if IndentSubItem.objects.filter(bom_item__bom=bom).exists():
            messages.error(
                request,
                f"Cannot delete BOM {bom.bom_no} — indent sub-items are linked to it.",
            )
            return redirect("bom:bom_list")

        bom_no = bom.bom_no
        bom.delete()
        messages.success(request, f"BOM {bom_no} deleted successfully.")

    return redirect("bom:bom_list")


# ======================================================
# BOM REPORT  — replace the existing bom_report view
# ======================================================
@login_required
def bom_report(request):
    today = datetime.today().date()

    date_from = request.GET.get("date_from") or today.strftime("%Y-%m-%d")
    date_to = request.GET.get("date_to") or today.strftime("%Y-%m-%d")
    po_id = request.GET.get("po", "")
    bom_no = request.GET.get("bom_no", "").strip()

    filters = {"bom_date__range": [date_from, date_to]}
    if po_id:
        filters["po_id"] = po_id
    if bom_no:
        filters["bom_no__icontains"] = bom_no

    qs = (
        BOM.objects.select_related("po", "created_by")
        .filter(**filters)
        .annotate(item_count=Count("items"))
        .order_by("-id")
    )

    summary = qs.aggregate(
        total_boms=Count("id"),
        unique_pos=Count("po", distinct=True),
        total_items=Count("items"),
    )

    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "bom/bom_report.html",
        {
            "page_obj": page_obj,
            "summary": summary,
            "filters": {
                "date_from": date_from,
                "date_to": date_to,
                "po": po_id,
                "bom_no": bom_no,
            },
            "purchase_orders": PurchaseOrder.objects.order_by("-id"),
            "q": "",
        },
    )


# ======================================================
# BOM REPORT EXCEL  — replace the existing view
# ======================================================
@login_required
def bom_report_excel(request):
    today = datetime.today().date()

    date_from = request.GET.get("date_from") or today.strftime("%Y-%m-%d")
    date_to = request.GET.get("date_to") or today.strftime("%Y-%m-%d")
    po_id = request.GET.get("po", "")
    bom_no = request.GET.get("bom_no", "").strip()

    filters = {"bom_date__range": [date_from, date_to]}
    if po_id:
        filters["po_id"] = po_id
    if bom_no:
        filters["bom_no__icontains"] = bom_no

    boms = (
        BOM.objects.select_related("po", "created_by")
        .prefetch_related("items")
        .filter(**filters)
        .order_by("-id")
    )

    html = render_to_string(
        "bom/bom_report_excel.html",
        {"boms": boms},
    )

    response = HttpResponse(html)
    response["Content-Type"] = "application/vnd.ms-excel"
    response["Content-Disposition"] = (
        f'attachment; filename="BOM_Report_{date_from}_to_{date_to}.xls"'
    )
    response["Pragma"] = "no-cache"
    response["Expires"] = "0"
    return response


# ======================================================
# HELPERS — BOM item rows (Ring / Plate)
# ======================================================
# Field names posted per row as "<name>[]" arrays (same order in every row).
ROW_FIELDS = [
    "line_id", "item_type", "item",
    "outer_dia", "inner_dia", "length", "width", "thickness",
    "density", "quantity", "material", "finished_size", "raw_material_size", "remarks",
]
DIMENSION_FIELDS = ["outer_dia", "inner_dia", "length", "width", "thickness"]
DIMENSION_LABELS = {
    "outer_dia": "OD", "inner_dia": "ID", "length": "Length",
    "width": "Width", "thickness": "Thickness",
}
TEXT_LIMITS = {"item": 255, "material": 255, "finished_size": 100, "raw_material_size": 100}


def _to_decimal(value, max_value):
    """Positive Decimal below max_value, or None if blank/invalid."""
    try:
        number = Decimal(value)
    except (InvalidOperation, TypeError):
        return None
    if not number.is_finite() or number <= 0 or number >= max_value:
        return None
    return number


def _read_bom_rows(post):
    """
    Read and validate the posted BOM item rows.

    Returns (rows, has_errors). Each row is a dict of the raw posted strings
    (so the form can be re-shown exactly as typed) plus:
      "errors": list of messages for that row
      "clean":  dict of validated model values (only when the row is valid)
    Completely blank rows are ignored.
    """
    columns = {f: post.getlist(f"{f}[]") for f in ROW_FIELDS}
    count = max(len(v) for v in columns.values())
    rows, has_errors = [], False

    for i in range(count):
        row = {f: (columns[f][i] if i < len(columns[f]) else "").strip() for f in ROW_FIELDS}
        if not any(row[f] for f in ROW_FIELDS if f != "line_id"):
            continue  # blank row

        errors, clean = [], {}
        item_type = row["item_type"]
        if item_type not in BOMItem.DIMENSIONS:
            errors.append("Select the item type (Ring or Plate).")

        for field, label in (("item", "Item name"), ("material", "Material")):
            if not row[field]:
                errors.append(f"{label} is required.")
        for field, limit in TEXT_LIMITS.items():
            if len(row[field]) > limit:
                errors.append(f"{field.replace('_', ' ').capitalize()} must be at most {limit} characters.")
            clean[field] = row[field]

        # Dimensions that belong to the chosen type; the others are cleared
        for field in DIMENSION_FIELDS:
            clean[field] = None
        for field in BOMItem.DIMENSIONS.get(item_type, []):
            value = _to_decimal(row[field], Decimal("100000000"))
            if value is None:
                errors.append(f"{DIMENSION_LABELS[field]} must be a number greater than 0.")
            else:
                clean[field] = value.quantize(Decimal("0.01"))
        if (
            item_type == BOMItem.RING
            and clean["outer_dia"] is not None
            and clean["inner_dia"] is not None
            and clean["inner_dia"] >= clean["outer_dia"]
        ):
            errors.append("ID must be smaller than OD.")

        density = _to_decimal(row["density"], Decimal("10000"))
        if density is None:
            errors.append("Density must be a number greater than 0.")
        clean["density"] = density.quantize(Decimal("0.001")) if density else None

        if not row["quantity"].isdigit() or int(row["quantity"]) < 1:
            errors.append("Qty must be a whole number (1, 2, 3 …).")
        else:
            clean["quantity"] = int(row["quantity"])

        if not row["finished_size"]:
            errors.append("Finished size is required.")

        clean["item_type"] = item_type
        clean["remarks"] = row["remarks"]

        row["errors"] = errors
        if errors:
            has_errors = True
        else:
            row["clean"] = clean
            # Show the server-calculated weight if the form is re-displayed
            row["weight"] = BOMItem(**clean).calculate_weight()
        rows.append(row)

    return rows, has_errors


def _save_bom_rows(bom, rows):
    """
    Save validated rows to the BOM. Existing lines are updated in place (so
    indent sub-items that point at them stay linked); new rows are created;
    lines no longer on the form are deleted. Weight is always recalculated.
    """
    existing = {item.id: item for item in bom.items.all()}
    kept_ids = set()

    for row in rows:
        line_id = int(row["line_id"]) if row["line_id"].isdigit() else None
        item = existing.get(line_id) or BOMItem(bom=bom)
        for field, value in row["clean"].items():
            setattr(item, field, value)
        item.save()  # model save() recalculates the weight
        kept_ids.add(item.id)

    BOMItem.objects.filter(bom=bom).exclude(id__in=kept_ids).delete()


def _row_from_item(item):
    """Saved BOM line → row dict in the same shape the form posts."""
    row = {}
    for field in ROW_FIELDS:
        if field == "line_id":
            row[field] = str(item.id)
            continue
        value = getattr(item, field)
        if isinstance(value, Decimal):
            value = f"{value.normalize():f}"
        row[field] = "" if value is None else str(value)
    row["weight"] = item.weight
    row["errors"] = []
    return row


@login_required
def bom_print(request, pk):
    bom = get_object_or_404(
        BOM.objects.select_related("po", "po__company", "created_by"), pk=pk
    )
    items = bom.items.all()
    return render(request, "bom/bom_print.html", {"bom": bom, "items": items})
