from django.urls import path

from catalog.views import (
    CategoriesView,
    CategoryDetailView,
    PackTemplateDetailView,
    ProductArchiveView,
    ProductDetailView,
    ProductImageView,
    ProductsView,
    ProductTierDetailView,
    ProductTiersView,
    ProductUnarchiveView,
    ProductVariantsView,
    SupplierDetailView,
    SuppliersView,
    VariantPackTemplatesView,
)

app_name = "catalog"

urlpatterns = [
    path("categories", CategoriesView.as_view(), name="categories"),
    path("categories/<uuid:category_id>", CategoryDetailView.as_view(), name="category-detail"),
    path("suppliers", SuppliersView.as_view(), name="suppliers"),
    path("suppliers/<uuid:supplier_id>", SupplierDetailView.as_view(), name="supplier-detail"),
    path("products", ProductsView.as_view(), name="products"),
    path("products/<uuid:product_id>", ProductDetailView.as_view(), name="product-detail"),
    path(
        "products/<uuid:product_id>/archive",
        ProductArchiveView.as_view(),
        name="product-archive",
    ),
    path(
        "products/<uuid:product_id>/unarchive",
        ProductUnarchiveView.as_view(),
        name="product-unarchive",
    ),
    path("products/<uuid:product_id>/tiers", ProductTiersView.as_view(), name="product-tiers"),
    path(
        "products/<uuid:product_id>/tiers/<uuid:tier_id>",
        ProductTierDetailView.as_view(),
        name="product-tier-detail",
    ),
    path("products/<uuid:product_id>/image", ProductImageView.as_view(), name="product-image"),
    path(
        "products/<uuid:product_id>/variants",
        ProductVariantsView.as_view(),
        name="product-variants",
    ),
    path(
        "variants/<uuid:variant_id>/pack-templates",
        VariantPackTemplatesView.as_view(),
        name="variant-pack-templates",
    ),
    path(
        "pack-templates/<uuid:template_id>",
        PackTemplateDetailView.as_view(),
        name="pack-template-detail",
    ),
]
