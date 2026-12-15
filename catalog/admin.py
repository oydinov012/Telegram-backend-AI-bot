from django.contrib import admin
from import_export import resources
from import_export.admin import ImportExportModelAdmin

from .models import Category, Product, ProductImage


class CategoryResource(resources.ModelResource):
    class Meta:
        model = Category
        fields = ["id", "store", "name"]
        clean_model_instances = True


class ProductResource(resources.ModelResource):
    class Meta:
        model = Product
        fields = ["id", "store", "name", "barcode", "unit", "category", "description"]
        # Nomlar takrorlanishi va boshqa do'kon kategoriyasi importda ham tekshirilsin.
        clean_model_instances = True


@admin.register(Category)
class CategoryAdmin(ImportExportModelAdmin):
    resource_classes = [CategoryResource]
    list_display = ["name", "store"]
    list_filter = ["store"]
    search_fields = ["name"]


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 0


@admin.register(Product)
class ProductAdmin(ImportExportModelAdmin):
    resource_classes = [ProductResource]
    list_display = ["name", "category", "unit", "barcode", "updated_at"]
    list_filter = ["category", "store"]
    search_fields = ["name", "normalized_name", "barcode"]
    autocomplete_fields = ["category"]
    list_select_related = ["category"]
    inlines = [ProductImageInline]
