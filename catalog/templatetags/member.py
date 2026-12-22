"""회원 할인율과 회원가. 화면과 뷰가 함께 쓰는 한 곳이다.

    {% load member %}
    {{ product.price|member_price:member_tier|won }}
    {{ member_tier|discount_rate }}
"""

from django import template
from django.conf import settings

register = template.Library()


@register.filter
def discount_rate(tier):
    """회원 등급의 할인율(%)."""
    return settings.MEMBER_DISCOUNT_RATES[tier]


@register.filter
def member_price(price, tier):
    """정가와 회원 등급으로 회원가(원)를 계산한다. 할인율이 0이면 정가 그대로다."""
    rate = discount_rate(tier)
    if rate == 0:
        return price
    discounted = price * (100 - rate) // 100
    return discounted - discounted % 10  # 10원 미만 버림
