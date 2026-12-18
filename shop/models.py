from decimal import Decimal

from django.db import models


class CartItem(models.Model):
    session_key = models.CharField(max_length=40, db_index=True)
    title = models.CharField(max_length=300)
    price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default='USD')
    image_url = models.URLField(max_length=2000, blank=True)
    source_url = models.URLField(max_length=2000)
    source_platform = models.CharField(max_length=40, default='Other')
    quantity = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [models.UniqueConstraint(fields=['session_key', 'source_url'], name='uniq_cart_source')]

    @property
    def line_total(self):
        return None if self.price is None else self.price * self.quantity

    def as_dict(self):
        return {
            'id': self.pk, 'title': self.title, 'price': self.price, 'currency': self.currency,
            'image_url': self.image_url, 'source_url': self.source_url,
            'source_platform': self.source_platform, 'quantity': self.quantity,
        }
