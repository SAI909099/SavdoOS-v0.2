"""Catalog REST endpoints (docs/API.md §4). Every view resolves the shop from membership."""

from typing import cast

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from accounts.services import require_shop
from catalog import services
from catalog.serializers import (
    CategoryInputSerializer,
    CategorySerializer,
    PackTemplateInputSerializer,
    PackTemplateSerializer,
    PriceTierInputSerializer,
    PriceTierSerializer,
    ProductCreateSerializer,
    ProductImageSerializer,
    ProductSerializer,
    ProductUpdateSerializer,
    ProductVariantInputSerializer,
    ProductVariantSerializer,
    SupplierCreateSerializer,
    SupplierSerializer,
    SupplierUpdateSerializer,
)
from core.pagination import paginate


def _truthy(value: str | None) -> bool:
    return (value or "").lower() in {"1", "true", "yes"}


class CategoriesView(APIView):
    @extend_schema(responses=CategorySerializer(many=True))
    def get(self, request: Request) -> Response:
        shop = require_shop(cast(User, request.user))
        return Response(
            {"data": CategorySerializer(services.list_categories(shop), many=True).data}
        )

    @extend_schema(request=CategoryInputSerializer, responses=CategorySerializer)
    def post(self, request: Request) -> Response:
        shop = require_shop(cast(User, request.user))
        serializer = CategoryInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        category = services.create_category(shop, serializer.validated_data["name"])
        return Response(
            {"data": CategorySerializer(category).data},
            status=status.HTTP_201_CREATED,
        )


class CategoryDetailView(APIView):
    @extend_schema(responses=CategorySerializer)
    def get(self, request: Request, category_id: str) -> Response:
        shop = require_shop(cast(User, request.user))
        category = services.get_category(shop, category_id)
        return Response({"data": CategorySerializer(category).data})

    @extend_schema(request=CategoryInputSerializer, responses=CategorySerializer)
    def patch(self, request: Request, category_id: str) -> Response:
        shop = require_shop(cast(User, request.user))
        serializer = CategoryInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        category = services.rename_category(shop, category_id, serializer.validated_data["name"])
        return Response({"data": CategorySerializer(category).data})

    @extend_schema(request=None, responses=None)
    def delete(self, request: Request, category_id: str) -> Response:
        shop = require_shop(cast(User, request.user))
        services.delete_category(shop, category_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SuppliersView(APIView):
    @extend_schema(responses=SupplierSerializer(many=True))
    def get(self, request: Request) -> Response:
        shop = require_shop(cast(User, request.user))
        return Response({"data": SupplierSerializer(services.list_suppliers(shop), many=True).data})

    @extend_schema(request=SupplierCreateSerializer, responses=SupplierSerializer)
    def post(self, request: Request) -> Response:
        shop = require_shop(cast(User, request.user))
        serializer = SupplierCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        supplier = services.create_supplier(
            shop,
            serializer.validated_data["name"],
            serializer.validated_data.get("phone", ""),
        )
        return Response(
            {"data": SupplierSerializer(supplier).data},
            status=status.HTTP_201_CREATED,
        )


class SupplierDetailView(APIView):
    @extend_schema(responses=SupplierSerializer)
    def get(self, request: Request, supplier_id: str) -> Response:
        shop = require_shop(cast(User, request.user))
        supplier = services.get_supplier(shop, supplier_id)
        return Response({"data": SupplierSerializer(supplier).data})

    @extend_schema(request=SupplierUpdateSerializer, responses=SupplierSerializer)
    def patch(self, request: Request, supplier_id: str) -> Response:
        shop = require_shop(cast(User, request.user))
        serializer = SupplierUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        supplier = services.update_supplier(
            shop,
            supplier_id,
            name=serializer.validated_data.get("name"),
            phone=serializer.validated_data.get("phone"),
        )
        return Response({"data": SupplierSerializer(supplier).data})


class ProductsView(APIView):
    @extend_schema(responses=ProductSerializer(many=True))
    def get(self, request: Request) -> Response:
        shop = require_shop(cast(User, request.user))
        params = request.query_params
        queryset = services.list_products(
            shop,
            q=params.get("q"),
            barcode=params.get("barcode"),
            category_id=params.get("category_id"),
            low_stock=_truthy(params.get("low_stock")),
            include_archived=_truthy(params.get("include_archived")),
        )
        items, page = paginate(request, queryset)
        data = ProductSerializer(items, many=True, context={"request": request}).data
        return Response({"data": data, "page": page})

    @extend_schema(request=ProductCreateSerializer, responses=ProductSerializer)
    def post(self, request: Request) -> Response:
        user = cast(User, request.user)
        shop = require_shop(user)
        serializer = ProductCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = dict(serializer.validated_data)
        product = services.create_product(
            shop,
            user,
            name=values["name"],
            category_id=values.get("category_id"),
            sku=values.get("sku"),
            barcode=values.get("barcode"),
            cost_price=values["cost_price"],
            retail_price=values["retail_price"],
            wholesale_price=values["wholesale_price"],
            min_stock=values["min_stock"],
            pack_size=values.get("pack_size", 1),
            initial_quantity=values.get("initial_quantity", 0),
        )
        return Response(
            {"data": ProductSerializer(product, context={"request": request}).data},
            status=status.HTTP_201_CREATED,
        )


class ProductDetailView(APIView):
    @extend_schema(responses=ProductSerializer)
    def get(self, request: Request, product_id: str) -> Response:
        shop = require_shop(cast(User, request.user))
        product = services.get_product(shop, product_id)
        return Response({"data": ProductSerializer(product, context={"request": request}).data})

    @extend_schema(request=ProductUpdateSerializer, responses=ProductSerializer)
    def patch(self, request: Request, product_id: str) -> Response:
        user = cast(User, request.user)
        shop = require_shop(user)
        serializer = ProductUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = services.update_product(
            shop,
            user,
            product_id,
            data=dict(serializer.validated_data),
        )
        return Response({"data": ProductSerializer(product, context={"request": request}).data})

    @extend_schema(request=None, responses=ProductSerializer)
    def delete(self, request: Request, product_id: str) -> Response:
        """Archive instead of deleting (financial history must stay intact)."""
        user = cast(User, request.user)
        shop = require_shop(user)
        product = services.archive_product(shop, user, product_id)
        return Response({"data": ProductSerializer(product, context={"request": request}).data})


class ProductArchiveView(APIView):
    @extend_schema(request=None, responses=ProductSerializer)
    def post(self, request: Request, product_id: str) -> Response:
        user = cast(User, request.user)
        shop = require_shop(user)
        product = services.archive_product(shop, user, product_id)
        return Response({"data": ProductSerializer(product, context={"request": request}).data})


class ProductUnarchiveView(APIView):
    @extend_schema(request=None, responses=ProductSerializer)
    def post(self, request: Request, product_id: str) -> Response:
        user = cast(User, request.user)
        shop = require_shop(user)
        product = services.unarchive_product(shop, user, product_id)
        return Response({"data": ProductSerializer(product, context={"request": request}).data})


class ProductTiersView(APIView):
    @extend_schema(responses=PriceTierSerializer(many=True))
    def get(self, request: Request, product_id: str) -> Response:
        shop = require_shop(cast(User, request.user))
        product = services.get_product(shop, product_id)
        tiers = product.price_tiers.all()
        return Response({"data": PriceTierSerializer(tiers, many=True).data})

    @extend_schema(request=PriceTierInputSerializer, responses=PriceTierSerializer)
    def post(self, request: Request, product_id: str) -> Response:
        shop = require_shop(cast(User, request.user))
        serializer = PriceTierInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tier = services.add_price_tier(
            shop,
            product_id,
            min_quantity=serializer.validated_data["min_quantity"],
            price=serializer.validated_data["price"],
        )
        return Response(
            {"data": PriceTierSerializer(tier).data},
            status=status.HTTP_201_CREATED,
        )


class ProductTierDetailView(APIView):
    @extend_schema(request=None, responses=None)
    def delete(self, request: Request, product_id: str, tier_id: str) -> Response:
        shop = require_shop(cast(User, request.user))
        services.remove_price_tier(shop, product_id, tier_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProductImageView(APIView):
    @extend_schema(request=ProductImageSerializer, responses=ProductSerializer)
    def post(self, request: Request, product_id: str) -> Response:
        user = cast(User, request.user)
        shop = require_shop(user)
        serializer = ProductImageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product = services.set_product_image(
            shop,
            user,
            product_id,
            serializer.validated_data["image"],
        )
        return Response({"data": ProductSerializer(product, context={"request": request}).data})


class ProductVariantsView(APIView):
    @extend_schema(responses=ProductVariantSerializer(many=True))
    def get(self, request: Request, product_id: str) -> Response:
        shop = require_shop(cast(User, request.user))
        variants = services.list_variants(shop, product_id)
        return Response({"data": ProductVariantSerializer(variants, many=True).data})

    @extend_schema(request=ProductVariantInputSerializer, responses=ProductVariantSerializer)
    def post(self, request: Request, product_id: str) -> Response:
        shop = require_shop(cast(User, request.user))
        serializer = ProductVariantInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        variant = services.create_variant(
            shop,
            product_id,
            color=serializer.validated_data["color"],
            sku=serializer.validated_data["sku"],
            barcode=serializer.validated_data["barcode"],
        )
        return Response(
            {"data": ProductVariantSerializer(variant).data},
            status=status.HTTP_201_CREATED,
        )


class VariantPackTemplatesView(APIView):
    @extend_schema(responses=PackTemplateSerializer(many=True))
    def get(self, request: Request, variant_id: str) -> Response:
        shop = require_shop(cast(User, request.user))
        templates = services.list_pack_templates(shop, variant_id)
        return Response({"data": PackTemplateSerializer(templates, many=True).data})

    @extend_schema(request=PackTemplateInputSerializer, responses=PackTemplateSerializer)
    def post(self, request: Request, variant_id: str) -> Response:
        shop = require_shop(cast(User, request.user))
        serializer = PackTemplateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        template = services.create_pack_template(
            shop,
            variant_id,
            name=serializer.validated_data["name"],
            composition=serializer.validated_data["composition"],
        )
        return Response(
            {"data": PackTemplateSerializer(template).data},
            status=status.HTTP_201_CREATED,
        )


class PackTemplateDetailView(APIView):
    @extend_schema(responses=PackTemplateSerializer)
    def get(self, request: Request, template_id: str) -> Response:
        shop = require_shop(cast(User, request.user))
        template = services.get_pack_template(shop, template_id)
        return Response({"data": PackTemplateSerializer(template).data})

    @extend_schema(request=PackTemplateInputSerializer, responses=PackTemplateSerializer)
    def patch(self, request: Request, template_id: str) -> Response:
        shop = require_shop(cast(User, request.user))
        serializer = PackTemplateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        template = services.update_pack_template(
            shop,
            template_id,
            name=serializer.validated_data["name"],
            composition=serializer.validated_data["composition"],
        )
        return Response({"data": PackTemplateSerializer(template).data})

    @extend_schema(request=None, responses=None)
    def delete(self, request: Request, template_id: str) -> Response:
        shop = require_shop(cast(User, request.user))
        services.delete_pack_template(shop, template_id)
        return Response(status=status.HTTP_204_NO_CONTENT)
