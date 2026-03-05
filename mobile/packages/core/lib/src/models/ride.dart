import 'package:freezed_annotation/freezed_annotation.dart';

part 'ride.freezed.dart';
part 'ride.g.dart';

enum RideCategory { eco, comfort, van }

enum RideStatus {
  requested,
  accepted,
  driver_arrived,
  started,
  completed,
  cancelled,
}

@freezed
class RideEstimate with _$RideEstimate {
  const factory RideEstimate({
    required String category,
    required int estimatedPrice,
    required int minPrice,
    required int maxPrice,
    required double surgeMultiplier,
    required int distanceM,
    required int durationS,
    required String currency,
  }) = _RideEstimate;

  factory RideEstimate.fromJson(Map<String, dynamic> json) =>
      _$RideEstimateFromJson(json);
}

@freezed
class Ride with _$Ride {
  const factory Ride({
    required String id,
    required String clientId,
    String? driverId,
    required String category,
    required String pickupAddress,
    required String dropoffAddress,
    required RideStatus status,
    required int basePrice,
    int? finalPrice,
    required double surgeMultiplier,
    int? estimatedDistanceM,
    int? estimatedDurationS,
    required bool isScheduled,
    DateTime? scheduledAt,
    required DateTime requestedAt,
    DateTime? acceptedAt,
    DateTime? startedAt,
    DateTime? completedAt,
    String? shareToken,
  }) = _Ride;

  factory Ride.fromJson(Map<String, dynamic> json) => _$RideFromJson(json);
}

@freezed
class CreateRideRequest with _$CreateRideRequest {
  const factory CreateRideRequest({
    required String pickupAddress,
    required double pickupLat,
    required double pickupLng,
    required String dropoffAddress,
    required double dropoffLat,
    required double dropoffLng,
    required String category,
    required String paymentMethod,
    String? promoCode,
    @Default(false) bool isScheduled,
    DateTime? scheduledAt,
    String? notes,
  }) = _CreateRideRequest;

  factory CreateRideRequest.fromJson(Map<String, dynamic> json) =>
      _$CreateRideRequestFromJson(json);
}
