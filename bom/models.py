import math
from decimal import Decimal

from django.db import models, transaction
from django.contrib.auth import get_user_model

from po.models import PurchaseOrder

User = get_user_model()


class BOM(models.Model):
    """
    BOM Header — linked to a PO.
    Multiple BOMs can exist per PO.
    """

    bom_no = models.CharField(max_length=50, unique=True)
    po = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, related_name="boms")
    bom_date = models.DateField()
    created_by = models.ForeignKey(User, on_delete=models.PROTECT)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return self.bom_no

    @classmethod
    def generate_bom_no(cls, po):
        """
        Generates BOM number like:
        BOM/OA-00123/0001
        Uses po.oa_number as the reference segment.
        """
        with transaction.atomic():
            last_bom = (
                cls.objects.select_for_update().filter(po=po).order_by("-id").first()
            )

            last_no = 0
            if last_bom:
                try:
                    last_no = int(last_bom.bom_no.split("/")[-1])
                except (IndexError, ValueError):
                    last_no = 0

            next_no = str(last_no + 1).zfill(4)
            return f"BOM/{po.oa_number}/{next_no}"


class BOMItem(models.Model):
    """
    BOM line — one material piece needed for the PO (the BOM header holds the
    PO link). Two shapes, each with its own dimensions (all in mm):

      RING  : OD, ID, Length
      PLATE : Length, Width, Thickness

    Weight (kg, per piece) is always calculated from the dimensions and the
    density (g/cm³) — see calculate_weight(). Lines saved before item types
    existed have a blank item_type and no dimensions.
    """

    RING = "RING"
    PLATE = "PLATE"
    ITEM_TYPE_CHOICES = [(RING, "Ring"), (PLATE, "Plate")]

    # Dimension fields used by each item type, in display order
    DIMENSIONS = {
        RING: ["outer_dia", "inner_dia", "length"],
        PLATE: ["length", "width", "thickness"],
    }

    bom = models.ForeignKey(BOM, on_delete=models.CASCADE, related_name="items")
    item_type = models.CharField(max_length=10, choices=ITEM_TYPE_CHOICES, blank=True)
    item = models.CharField("Item Name", max_length=255)

    # Dimensions (mm) — which ones apply depends on item_type
    outer_dia = models.DecimalField("OD (mm)", max_digits=10, decimal_places=2, null=True, blank=True)
    inner_dia = models.DecimalField("ID (mm)", max_digits=10, decimal_places=2, null=True, blank=True)
    length = models.DecimalField("Length (mm)", max_digits=10, decimal_places=2, null=True, blank=True)
    width = models.DecimalField("Width (mm)", max_digits=10, decimal_places=2, null=True, blank=True)
    thickness = models.DecimalField("Thickness (mm)", max_digits=10, decimal_places=2, null=True, blank=True)

    density = models.DecimalField("Density (g/cm³)", max_digits=7, decimal_places=3, null=True, blank=True)
    weight = models.DecimalField(
        "Weight (kg)", max_digits=12, decimal_places=3, null=True, blank=True,
        help_text="Per piece; calculated from dimensions × density",
    )
    quantity = models.PositiveIntegerField()
    material = models.CharField(max_length=255)
    finished_size = models.CharField(max_length=100, blank=True)
    raw_material_size = models.CharField(max_length=100, blank=True)
    remarks = models.TextField(blank=True)

    class Meta:
        ordering = ["id"]
        indexes = [
            models.Index(fields=["bom"]),
        ]

    def __str__(self):
        return f"{self.bom.bom_no} — {self.item} ({self.material})"

    def save(self, *args, **kwargs):
        # Weight is never typed — always derived from dimensions × density
        self.weight = self.calculate_weight()
        super().save(*args, **kwargs)

    def calculate_weight(self):
        """
        Weight of ONE piece in kg, or None if the dimensions are incomplete.
        Volume is in mm³ and density in g/cm³, so kg = mm³ × g/cm³ / 1,000,000.
        """
        dims = [getattr(self, f) for f in self.DIMENSIONS.get(self.item_type, [])]
        if not dims or self.density is None or any(d is None for d in dims):
            return None

        if self.item_type == self.RING:
            od, inner, length = dims
            volume = Decimal(math.pi) / 4 * (od * od - inner * inner) * length
        else:  # PLATE
            length, width, thickness = dims
            volume = length * width * thickness

        return (volume * self.density / Decimal(1_000_000)).quantize(Decimal("0.001"))

    @property
    def dimensions_display(self):
        """e.g. 'OD 120 × ID 80 × L 50' (ring) or 'L 500 × W 200 × T 20' (plate)."""
        labels = {"outer_dia": "OD", "inner_dia": "ID", "length": "L", "width": "W", "thickness": "T"}
        parts = [
            f"{labels[f]} {getattr(self, f).normalize():f}"
            for f in self.DIMENSIONS.get(self.item_type, [])
            if getattr(self, f) is not None
        ]
        return " × ".join(parts)
