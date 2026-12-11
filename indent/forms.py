from django import forms
from django.forms import inlineformset_factory, BaseInlineFormSet

from .models import Indent, IndentItem
from po.models import PurchaseOrder, PurchaseOrderItem, POProcess


def indent_processes(purchase_order_id):
    """
    PO processes an indent can be raised under: Production processes that
    have an indent code set in the Department Process Master (e.g. RAW, ACC,
    PAC). Shared by the form and the AJAX dropdown so both always agree.
    """
    if not str(purchase_order_id or "").isdigit():
        return POProcess.objects.none()
    return (
        POProcess.objects.filter(
            purchase_order_id=purchase_order_id,
            department_process__department="Production",
            department_process__code__gt="",
        )
        .select_related("department_process")
        .order_by("department_process__sequence", "department_process__id")
    )


# ======================================================
# INDENT HEADER FORM
# ======================================================
class IndentForm(forms.ModelForm):
    class Meta:
        model = Indent
        fields = [
            "purchase_order",
            "po_process",
            "indent_date",
            "remarks",
        ]
        widgets = {
            "purchase_order": forms.Select(attrs={"class": "input po-select"}),
            "po_process": forms.Select(
                attrs={"class": "input po-process-select"}
            ),
            "indent_date": forms.DateInput(
                attrs={"type": "date", "class": "input"}
            ),
            "remarks": forms.Textarea(attrs={"rows": 3, "class": "input"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # PO is picked by OA number (searchable dropdown); PO no. is shown alongside
        self.fields["purchase_order"].queryset = (
            PurchaseOrder.objects.select_related("company").order_by("-id")
        )
        self.fields["purchase_order"].label_from_instance = lambda po: po.oa_number

        # Start with empty process queryset — populated by PO selection
        self.fields["po_process"].queryset = POProcess.objects.none()

        # POST (create): filter processes by submitted PO
        if self.data.get("purchase_order"):
            self.fields["po_process"].queryset = indent_processes(
                self.data.get("purchase_order")
            )

        # Edit (initial load): filter processes by existing PO
        elif self.instance.pk:
            self.fields["po_process"].queryset = indent_processes(
                self.instance.purchase_order_id
            )

    def clean(self):
        cleaned_data = super().clean()
        po = cleaned_data.get("purchase_order")
        po_process = cleaned_data.get("po_process")

        if po and po_process:
            # Process must belong to the selected PO
            if po_process.purchase_order_id != po.id:
                raise forms.ValidationError(
                    "Selected process does not belong to the selected PO."
                )
            # Process must be Production department
            if po_process.department_process.department != "Production":
                raise forms.ValidationError(
                    "Indent can only be created for Production processes."
                )

        return cleaned_data


# ======================================================
# INDENT ITEM FORM
# ======================================================
class IndentItemForm(forms.ModelForm):
    class Meta:
        model = IndentItem
        fields = [
            "purchase_order_item",
            "required_quantity",
            "uom",
            "remarks",
        ]
        widgets = {
            "purchase_order_item": forms.Select(
                attrs={"class": "input po-item-select"}
            ),
            "required_quantity": forms.NumberInput(
                attrs={"step": "0.001", "class": "input"}
            ),
            "uom": forms.TextInput(attrs={"class": "input"}),
            "remarks": forms.Textarea(attrs={"rows": 2, "class": "input"}),
        }

    def __init__(self, *args, **kwargs):
        self.purchase_order = kwargs.pop("purchase_order", None)
        super().__init__(*args, **kwargs)

        # POST (create/update): filter items by submitted PO
        if self.data.get("purchase_order"):
            po_id = self.data.get("purchase_order")
            qs = PurchaseOrderItem.objects.filter(purchase_order_id=po_id)

        # Edit (initial load): filter items by existing PO
        elif self.purchase_order:
            qs = PurchaseOrderItem.objects.filter(purchase_order=self.purchase_order)

        else:
            qs = PurchaseOrderItem.objects.none()

        self.fields["purchase_order_item"].queryset = qs
        self.fields["purchase_order_item"].label_from_instance = (
            lambda obj: obj.material_description
        )

    def clean_required_quantity(self):
        # Skip validation on empty forms (no PO item selected)
        if not self.cleaned_data.get("purchase_order_item"):
            return self.cleaned_data.get("required_quantity")
        qty = self.cleaned_data.get("required_quantity")
        if qty is None or qty <= 0:
            raise forms.ValidationError("Required quantity must be greater than zero.")
        return qty


# ======================================================
# INDENT ITEM FORMSET
# ======================================================
class BaseIndentItemFormSet(BaseInlineFormSet):

    def clean(self):
        super().clean()
        valid_forms = [
            form
            for form in self.forms
            if form.cleaned_data
            and not form.cleaned_data.get("DELETE", False)
            and form.cleaned_data.get("purchase_order_item")
        ]
        if not valid_forms:
            raise forms.ValidationError("At least one indent item is required.")


IndentItemFormSet = inlineformset_factory(
    Indent,
    IndentItem,
    form=IndentItemForm,
    formset=BaseIndentItemFormSet,
    extra=0,
    can_delete=True,
)
