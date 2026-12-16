from django.contrib import admin
from import_export import resources
from import_export.admin import ImportExportModelAdmin

from .models import ExtractionJob, Invoice, InvoiceFile, InvoiceItem, Supplier


class SupplierResource(resources.ModelResource):
    class Meta:
        model = Supplier
        fields = ["id", "store", "name", "type", "phone", "inn"]
        clean_model_instances = True


@admin.register(Supplier)
class SupplierAdmin(ImportExportModelAdmin):
    resource_classes = [SupplierResource]
    list_display = ["name", "type", "phone", "inn", "store"]
    list_filter = ["type", "store"]
    search_fields = ["name", "inn", "phone"]


class InvoiceFileInline(admin.TabularInline):
    model = InvoiceFile
    extra = 0
    readonly_fields = ["telegram_file_id"]


class InvoiceItemInline(admin.TabularInline):
    model = InvoiceItem
    extra = 0
    fields = [
        "item_code",
        "raw_name",
        "product",
        "quantity",
        "unit",
        "unit_price",
        "discount",
        "total_price",
        "is_bonus",
        "category_suggestion",
    ]
    autocomplete_fields = ["product"]


class ExtractionJobInline(admin.TabularInline):
    """Nakladnoy qaysi model bilan, necha pulga o'qilgani va qanday xatolar topilgani."""

    model = ExtractionJob
    extra = 0
    fields = ["model", "status", "errors", "input_tokens", "output_tokens", "cost_usd", "finished_at"]
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ["__str__", "supplier", "invoice_date", "total_amount", "status", "created_by", "created_at"]
    list_filter = ["status", "supplier", "store"]
    search_fields = ["invoice_number", "supplier__name", "items__raw_name"]
    date_hierarchy = "created_at"
    list_select_related = ["supplier", "created_by"]
    autocomplete_fields = ["supplier"]
    readonly_fields = ["created_by", "photo_request", "confirmed_by", "confirmed_at", "created_at"]
    inlines = [InvoiceFileInline, InvoiceItemInline, ExtractionJobInline]

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(ExtractionJob)
class ExtractionJobAdmin(admin.ModelAdmin):
    """AI urinishlari jurnali, faqat ko'rish uchun."""

    list_display = ["invoice", "model", "status", "input_tokens", "output_tokens", "cost_usd", "created_at"]
    list_filter = ["status", "model"]
    list_select_related = ["invoice"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
