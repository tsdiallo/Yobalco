"""Tests unitaires — service de tarification."""
import pytest

from app.models.ride import RideCategory
from app.services.pricing import PricingService


class TestRidePricing:
    def setup_method(self):
        self.pricing = PricingService()

    def test_eco_minimum_fare(self):
        """Course Eco courte → prix minimum garanti."""
        breakdown = self.pricing.calculate_ride_price(
            category=RideCategory.eco,
            distance_m=500,  # 500m
            duration_s=120,  # 2 min
        )
        assert breakdown.total >= breakdown.min_fare

    def test_comfort_more_expensive_than_eco(self):
        """Comfort doit être plus cher qu'Eco pour la même distance."""
        eco = self.pricing.calculate_ride_price(
            category=RideCategory.eco,
            distance_m=5000,
            duration_s=900,
        )
        comfort = self.pricing.calculate_ride_price(
            category=RideCategory.comfort,
            distance_m=5000,
            duration_s=900,
        )
        assert comfort.total > eco.total

    def test_van_most_expensive(self):
        """Van doit être plus cher que Comfort."""
        comfort = self.pricing.calculate_ride_price(
            category=RideCategory.comfort,
            distance_m=5000,
            duration_s=900,
        )
        van = self.pricing.calculate_ride_price(
            category=RideCategory.van,
            distance_m=5000,
            duration_s=900,
        )
        assert van.total > comfort.total

    def test_surge_multiplier_increases_price(self):
        """Le surge multiplier augmente le prix proportionnellement."""
        normal = self.pricing.calculate_ride_price(
            category=RideCategory.eco,
            distance_m=5000,
            duration_s=900,
            surge_multiplier=1.0,
        )
        surge = self.pricing.calculate_ride_price(
            category=RideCategory.eco,
            distance_m=5000,
            duration_s=900,
            surge_multiplier=1.5,
        )
        assert surge.total > normal.total
        assert surge.surge_multiplier == 1.5

    def test_promo_discount_reduces_price(self):
        """Un code promo réduit le prix final."""
        normal = self.pricing.calculate_ride_price(
            category=RideCategory.eco,
            distance_m=5000,
            duration_s=900,
        )
        discounted = self.pricing.calculate_ride_price(
            category=RideCategory.eco,
            distance_m=5000,
            duration_s=900,
            promo_discount=50_000,  # -500 FCFA
        )
        assert discounted.total == normal.total - 50_000

    def test_driver_share_less_than_total(self):
        breakdown = self.pricing.calculate_ride_price(
            category=RideCategory.eco,
            distance_m=5000,
            duration_s=900,
        )
        driver_share = self.pricing.get_driver_share(breakdown.total, "vtc")
        assert driver_share < breakdown.total
        assert driver_share > 0

    def test_price_currency_is_xof(self):
        breakdown = self.pricing.calculate_ride_price(
            category=RideCategory.eco,
            distance_m=5000,
            duration_s=900,
        )
        assert breakdown.currency == "XOF"


class TestDeliveryPricing:
    def setup_method(self):
        self.pricing = PricingService()

    def test_small_cheaper_than_large(self):
        small = self.pricing.calculate_delivery_price("small", 5000)
        large = self.pricing.calculate_delivery_price("large", 5000)
        assert large.total > small.total

    def test_insurance_fee_on_declared_value(self):
        """Valeur déclarée génère des frais d'assurance."""
        no_insurance = self.pricing.calculate_delivery_price("medium", 5000, declared_value=0)
        with_insurance = self.pricing.calculate_delivery_price(
            "medium", 5000, declared_value=1_000_000  # 10 000 FCFA
        )
        assert with_insurance.insurance_fee > 0
        assert with_insurance.total > no_insurance.total

    def test_no_insurance_without_declared_value(self):
        breakdown = self.pricing.calculate_delivery_price("small", 5000, declared_value=0)
        assert breakdown.insurance_fee == 0

    def test_minimum_fare_enforced(self):
        """Très petite distance → prix minimum."""
        breakdown = self.pricing.calculate_delivery_price("small", 100)  # 100m
        assert breakdown.total >= breakdown.min_fare


class TestSurgePricing:
    def setup_method(self):
        self.pricing = PricingService()

    def test_surge_returns_float(self):
        surge = self.pricing.get_current_surge(14.693, -17.447)
        assert isinstance(surge, float)
        assert surge >= 1.0
