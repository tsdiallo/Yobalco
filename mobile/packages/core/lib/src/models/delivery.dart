import 'package:freezed_annotation/freezed_annotation.dart';

part 'delivery.freezed.dart';
part 'delivery.g.dart';

enum ParcelSize { small, medium, large }

enum DeliveryStatus {
  pending,
  matched,
  courier_accepted,
  pickup_otp_verified,
  in_transit,
  dropoff_otp_verified,
  delivered,
  failed,
  cancelled,
}

@freezed
class Delivery with _$Delivery {
  const factory Delivery({
    required String id,
    required String senderId,
    String? courierId,
    required String pickupAddress,
    required String pickupContactName,
    required String pickupContactPhone,
    required String dropoffAddress,
    required String dropoffContactName,
    required String dropoffContactPhone,
    required String parcelSize,
    String? parcelDescription,
    String? parcelPhotoUrl,
    int? declaredValue,
    required bool isFragile,
    required int basePrice,
    int? finalPrice,
    int? insuranceFee,
    required DeliveryStatus status,
    String? pickupOtp,     // Visible expéditeur uniquement
    String? dropoffOtp,    // Visible destinataire uniquement
    int? estimatedDistanceM,
    int? estimatedDurationS,
    required DateTime createdAt,
  }) = _Delivery;

  factory Delivery.fromJson(Map<String, dynamic> json) =>
      _$DeliveryFromJson(json);
}

@freezed
class DeliveryEstimate with _$DeliveryEstimate {
  const factory DeliveryEstimate({
    required int basePrice,
    required int insuranceFee,
    required int platformFee,
    required int total,
    required int distanceM,
    required int durationS,
    required String currency,
    required List<String> compatibleVehicles,
  }) = _DeliveryEstimate;

  factory DeliveryEstimate.fromJson(Map<String, dynamic> json) =>
      _$DeliveryEstimateFromJson(json);
}
