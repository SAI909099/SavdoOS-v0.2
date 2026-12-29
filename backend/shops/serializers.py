from rest_framework import serializers


class ShopCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
