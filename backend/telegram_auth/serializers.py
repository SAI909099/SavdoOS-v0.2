from rest_framework import serializers

from accounts.serializers import ShopSummarySerializer, UserSerializer


class TelegramAuthSerializer(serializers.Serializer):
    init_data = serializers.CharField(max_length=8192, trim_whitespace=False)


class AuthResponseSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()
    user = UserSerializer()
    shop = ShopSummarySerializer(allow_null=True)
    onboarding_required = serializers.BooleanField()


class OkSerializer(serializers.Serializer):
    ok = serializers.BooleanField()


class AuthMethodsSerializer(serializers.Serializer):
    telegram = serializers.BooleanField()
    dev_login_enabled = serializers.BooleanField()
