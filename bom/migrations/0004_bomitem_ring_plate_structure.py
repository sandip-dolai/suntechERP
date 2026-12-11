"""
BOM line restructure: Ring / Plate items with dimensions, density and weight.

- BOM lines are no longer linked to a PO item (the BOM header holds the PO).
- "size" is renamed to "raw_material_size" so existing values are kept.
- quantity becomes a whole number (all existing values are whole numbers).
- Existing lines get a blank item_type until they are re-entered.
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("bom", "0003_alter_bomitem_options_bomitem_po_item_and_more"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="bomitem",
            options={"ordering": ["id"]},
        ),
        migrations.RemoveIndex(
            model_name="bomitem",
            name="bom_bomitem_po_item_53e28c_idx",
        ),
        migrations.RemoveField(
            model_name="bomitem",
            name="po_item",
        ),
        migrations.RenameField(
            model_name="bomitem",
            old_name="size",
            new_name="raw_material_size",
        ),
        migrations.AddField(
            model_name="bomitem",
            name="item_type",
            field=models.CharField(blank=True, choices=[("RING", "Ring"), ("PLATE", "Plate")], max_length=10),
        ),
        migrations.AlterField(
            model_name="bomitem",
            name="item",
            field=models.CharField(max_length=255, verbose_name="Item Name"),
        ),
        migrations.AddField(
            model_name="bomitem",
            name="outer_dia",
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True, verbose_name="OD (mm)"),
        ),
        migrations.AddField(
            model_name="bomitem",
            name="inner_dia",
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True, verbose_name="ID (mm)"),
        ),
        migrations.AddField(
            model_name="bomitem",
            name="length",
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True, verbose_name="Length (mm)"),
        ),
        migrations.AddField(
            model_name="bomitem",
            name="width",
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True, verbose_name="Width (mm)"),
        ),
        migrations.AddField(
            model_name="bomitem",
            name="thickness",
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True, verbose_name="Thickness (mm)"),
        ),
        migrations.AddField(
            model_name="bomitem",
            name="density",
            field=models.DecimalField(blank=True, decimal_places=3, max_digits=7, null=True, verbose_name="Density (g/cm³)"),
        ),
        migrations.AddField(
            model_name="bomitem",
            name="weight",
            field=models.DecimalField(blank=True, decimal_places=3, help_text="Per piece; calculated from dimensions × density", max_digits=12, null=True, verbose_name="Weight (kg)"),
        ),
        migrations.AlterField(
            model_name="bomitem",
            name="quantity",
            field=models.PositiveIntegerField(),
        ),
        migrations.AddField(
            model_name="bomitem",
            name="finished_size",
            field=models.CharField(blank=True, max_length=100),
        ),
    ]
