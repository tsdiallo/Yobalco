import 'dart:async';
import 'dart:convert';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

/// Service de tracking temps réel via WebSocket.
class TrackingService {
  static const _storage = FlutterSecureStorage();

  WebSocketChannel? _channel;
  StreamSubscription? _subscription;

  final StreamController<TrackingUpdate> _updateController =
      StreamController<TrackingUpdate>.broadcast();

  Stream<TrackingUpdate> get updates => _updateController.stream;

  /// Commence à suivre une course ou livraison.
  Future<void> startTracking({
    required String wsBaseUrl,
    required String referenceType, // 'ride' ou 'delivery'
    required String referenceId,
  }) async {
    await stopTracking();

    final token = await _storage.read(key: 'access_token');
    if (token == null) return;

    final uri = Uri.parse(
      '$wsBaseUrl/ws/track/$referenceType/$referenceId?token=$token',
    );

    _channel = WebSocketChannel.connect(uri);

    _subscription = _channel!.stream.listen(
      (message) {
        try {
          final data = jsonDecode(message as String) as Map<String, dynamic>;
          _updateController.add(TrackingUpdate.fromJson(data));
        } catch (_) {}
      },
      onError: (_) => _reconnect(wsBaseUrl, referenceType, referenceId),
      onDone: () => _reconnect(wsBaseUrl, referenceType, referenceId),
    );

    // Heartbeat
    Timer.periodic(const Duration(seconds: 30), (_) {
      _channel?.sink.add('ping');
    });
  }

  /// Stream de position du driver (utilisé côté driver app).
  Future<void> startSendingLocation({
    required String wsBaseUrl,
    required String driverId,
    String? referenceType,
    String? referenceId,
  }) async {
    final token = await _storage.read(key: 'access_token');
    if (token == null) return;

    final uri = Uri.parse(
      '$wsBaseUrl/ws/driver/$driverId?token=$token',
    );

    _channel = WebSocketChannel.connect(uri);
  }

  Future<void> sendLocation({
    required double lat,
    required double lng,
    double? heading,
    double? speed,
    double? accuracy,
    String? referenceType,
    String? referenceId,
  }) async {
    _channel?.sink.add(jsonEncode({
      'lat': lat,
      'lng': lng,
      if (heading != null) 'heading': heading,
      if (speed != null) 'speed': speed,
      if (accuracy != null) 'accuracy': accuracy,
      if (referenceType != null) 'reference_type': referenceType,
      if (referenceId != null) 'reference_id': referenceId,
    }));
  }

  Future<void> stopTracking() async {
    await _subscription?.cancel();
    await _channel?.sink.close();
    _channel = null;
  }

  Future<void> _reconnect(
    String wsBaseUrl,
    String referenceType,
    String referenceId,
  ) async {
    await Future<void>.delayed(const Duration(seconds: 3));
    await startTracking(
      wsBaseUrl: wsBaseUrl,
      referenceType: referenceType,
      referenceId: referenceId,
    );
  }

  void dispose() {
    stopTracking();
    _updateController.close();
  }
}

class TrackingUpdate {
  final double lat;
  final double lng;
  final double? heading;
  final double? speed;
  final int? etaSeconds;
  final DateTime? updatedAt;

  const TrackingUpdate({
    required this.lat,
    required this.lng,
    this.heading,
    this.speed,
    this.etaSeconds,
    this.updatedAt,
  });

  factory TrackingUpdate.fromJson(Map<String, dynamic> json) {
    return TrackingUpdate(
      lat: (json['lat'] as num).toDouble(),
      lng: (json['lng'] as num).toDouble(),
      heading: (json['heading'] as num?)?.toDouble(),
      speed: (json['speed'] as num?)?.toDouble(),
      etaSeconds: json['eta_seconds'] as int?,
      updatedAt: json['updated_at'] != null
          ? DateTime.parse(json['updated_at'] as String)
          : null,
    );
  }
}
