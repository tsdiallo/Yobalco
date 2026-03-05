-- ============================================================
-- YobalCo — Schéma Base de Données Complet
-- PostgreSQL 16 + PostGIS 3
-- ============================================================

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ============================================================
-- ENUMS
-- ============================================================

CREATE TYPE user_role AS ENUM ('client', 'driver', 'admin', 'superadmin');
CREATE TYPE user_status AS ENUM ('pending', 'active', 'suspended', 'deleted');
CREATE TYPE driver_status AS ENUM ('offline', 'available', 'busy', 'on_break');
CREATE TYPE kyc_status AS ENUM ('not_submitted', 'pending', 'approved', 'rejected');

CREATE TYPE vehicle_type AS ENUM ('bicycle', 'motorcycle', 'car', 'minivan', 'van');
CREATE TYPE vehicle_status AS ENUM ('pending', 'approved', 'rejected', 'suspended');

CREATE TYPE ride_category AS ENUM ('eco', 'comfort', 'van');
CREATE TYPE ride_status AS ENUM (
  'requested', 'accepted', 'driver_arrived', 'started', 'completed', 'cancelled'
);
CREATE TYPE ride_cancel_reason AS ENUM (
  'client_cancelled', 'driver_cancelled', 'no_driver_found', 'payment_failed', 'admin_cancelled'
);

CREATE TYPE carpool_status AS ENUM ('open', 'full', 'departed', 'completed', 'cancelled');
CREATE TYPE booking_status AS ENUM ('confirmed', 'cancelled', 'completed', 'no_show');

CREATE TYPE parcel_size AS ENUM ('small', 'medium', 'large');
CREATE TYPE delivery_status AS ENUM (
  'pending', 'matched', 'courier_accepted', 'pickup_otp_verified',
  'in_transit', 'dropoff_otp_verified', 'delivered', 'failed', 'cancelled'
);

CREATE TYPE payment_method AS ENUM ('wave', 'orange_money', 'visa', 'paydunya', 'wallet');
CREATE TYPE payment_status AS ENUM ('pending', 'authorized', 'captured', 'failed', 'refunded', 'disputed');
CREATE TYPE ledger_entry_type AS ENUM (
  'ride_payment', 'delivery_payment', 'carpool_payment',
  'driver_payout', 'platform_fee', 'escrow_lock', 'escrow_release',
  'refund', 'bonus', 'penalty', 'adjustment'
);

CREATE TYPE dispute_status AS ENUM ('open', 'under_review', 'resolved', 'closed');
CREATE TYPE dispute_type AS ENUM (
  'parcel_damaged', 'parcel_lost', 'wrong_route', 'driver_misconduct',
  'overcharge', 'no_show', 'other'
);

-- ============================================================
-- USERS & AUTHENTICATION
-- ============================================================

CREATE TABLE users (
  id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  phone           VARCHAR(20) UNIQUE NOT NULL,
  email           VARCHAR(255) UNIQUE,
  full_name       VARCHAR(255) NOT NULL,
  avatar_url      TEXT,
  role            user_role NOT NULL DEFAULT 'client',
  status          user_status NOT NULL DEFAULT 'pending',
  language        VARCHAR(10) NOT NULL DEFAULT 'fr',
  -- Sensitive fields (encrypted at application level)
  kyc_status      kyc_status NOT NULL DEFAULT 'not_submitted',
  kyc_id_type     VARCHAR(50),             -- 'cni', 'passport', 'permis'
  kyc_id_number_enc TEXT,                  -- AES-256 encrypted
  kyc_doc_url_enc   TEXT,                  -- S3 path, encrypted
  kyc_verified_at   TIMESTAMPTZ,
  kyc_verified_by   UUID REFERENCES users(id),
  -- Trust & safety
  is_trusted_verified BOOLEAN DEFAULT FALSE,
  emergency_contacts  JSONB DEFAULT '[]',  -- [{name, phone, relation}]
  -- Audit
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  last_login_at   TIMESTAMPTZ,
  deleted_at      TIMESTAMPTZ
);

CREATE TABLE refresh_tokens (
  id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash      TEXT NOT NULL UNIQUE,    -- SHA-256 du token
  device_id       VARCHAR(255) NOT NULL,
  device_info     JSONB,                   -- {os, model, app_version}
  ip_address      INET,
  is_revoked      BOOLEAN DEFAULT FALSE,
  expires_at      TIMESTAMPTZ NOT NULL,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE otp_codes (
  id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  phone           VARCHAR(20) NOT NULL,
  purpose         VARCHAR(50) NOT NULL,   -- 'login', 'pickup', 'dropoff', 'carpool'
  reference_id    UUID,                   -- ride_id, delivery_id, etc.
  code_hash       TEXT NOT NULL,          -- bcrypt hash
  attempts        INTEGER DEFAULT 0,
  max_attempts    INTEGER DEFAULT 3,
  is_used         BOOLEAN DEFAULT FALSE,
  expires_at      TIMESTAMPTZ NOT NULL,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE admin_2fa (
  id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  user_id         UUID NOT NULL REFERENCES users(id) UNIQUE,
  totp_secret_enc TEXT NOT NULL,          -- Encrypted TOTP secret
  is_enabled      BOOLEAN DEFAULT FALSE,
  backup_codes    JSONB DEFAULT '[]',     -- Hashed backup codes
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- DRIVER PROFILES & VEHICLES
-- ============================================================

CREATE TABLE driver_profiles (
  id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  user_id             UUID NOT NULL REFERENCES users(id) UNIQUE,
  status              driver_status NOT NULL DEFAULT 'offline',
  current_location    GEOMETRY(POINT, 4326),
  last_location_at    TIMESTAMPTZ,
  heading             FLOAT,              -- degrees 0-360
  speed               FLOAT,             -- km/h
  -- Ratings
  rating              NUMERIC(3,2) DEFAULT 5.00,
  total_ratings       INTEGER DEFAULT 0,
  total_rides         INTEGER DEFAULT 0,
  total_deliveries    INTEGER DEFAULT 0,
  -- Financial
  wallet_balance      BIGINT DEFAULT 0,  -- centimes XOF
  total_earned        BIGINT DEFAULT 0,
  -- Availability settings
  active_modes        TEXT[] DEFAULT '{"vtc"}',   -- 'vtc', 'p2p', 'carpool'
  -- Anti-fraud
  device_id           VARCHAR(255),
  last_known_ip       INET,
  created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE vehicles (
  id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  driver_id       UUID NOT NULL REFERENCES driver_profiles(id),
  vehicle_type    vehicle_type NOT NULL,
  make            VARCHAR(100) NOT NULL,
  model           VARCHAR(100) NOT NULL,
  year            INTEGER,
  color           VARCHAR(50),
  plate_number    VARCHAR(20) NOT NULL,
  -- Documents (encrypted S3 paths)
  registration_doc_enc TEXT,
  insurance_doc_enc    TEXT,
  inspection_doc_enc   TEXT,
  -- Capacity
  passenger_capacity INTEGER DEFAULT 4,
  cargo_weight_kg    NUMERIC(8,2),       -- kg max pour livraison
  cargo_volume_m3    NUMERIC(8,3),       -- m3 pour livraison
  -- Status
  status          vehicle_status NOT NULL DEFAULT 'pending',
  approved_by     UUID REFERENCES users(id),
  approved_at     TIMESTAMPTZ,
  is_active       BOOLEAN DEFAULT TRUE,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- LOCATION TRACKING (Time-series)
-- ============================================================

CREATE TABLE location_pings (
  id              BIGSERIAL PRIMARY KEY,
  driver_id       UUID NOT NULL REFERENCES driver_profiles(id),
  reference_type  VARCHAR(20),           -- 'ride', 'delivery', null
  reference_id    UUID,
  location        GEOMETRY(POINT, 4326) NOT NULL,
  heading         FLOAT,
  speed           FLOAT,
  accuracy        FLOAT,
  recorded_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
) PARTITION BY RANGE (recorded_at);

-- Partitions mensuelles (à automatiser)
CREATE TABLE location_pings_2025_01 PARTITION OF location_pings
  FOR VALUES FROM ('2025-01-01') TO ('2025-02-01');
CREATE TABLE location_pings_2025_02 PARTITION OF location_pings
  FOR VALUES FROM ('2025-02-01') TO ('2025-03-01');
CREATE TABLE location_pings_default PARTITION OF location_pings DEFAULT;

-- ============================================================
-- VTC RIDES
-- ============================================================

CREATE TABLE rides (
  id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  client_id           UUID NOT NULL REFERENCES users(id),
  driver_id           UUID REFERENCES driver_profiles(id),
  vehicle_id          UUID REFERENCES vehicles(id),
  -- Category
  category            ride_category NOT NULL DEFAULT 'eco',
  -- Locations
  pickup_address      TEXT NOT NULL,
  pickup_location     GEOMETRY(POINT, 4326) NOT NULL,
  dropoff_address     TEXT NOT NULL,
  dropoff_location    GEOMETRY(POINT, 4326) NOT NULL,
  -- Route
  osrm_route          JSONB,             -- GeoJSON LineString + waypoints
  estimated_distance_m INTEGER,
  estimated_duration_s INTEGER,
  actual_distance_m    INTEGER,
  actual_duration_s    INTEGER,
  -- Scheduling
  is_scheduled        BOOLEAN DEFAULT FALSE,
  scheduled_at        TIMESTAMPTZ,
  -- Pricing
  base_price          BIGINT NOT NULL,   -- centimes XOF
  final_price         BIGINT,
  surge_multiplier    NUMERIC(3,2) DEFAULT 1.00,
  promo_code          VARCHAR(50),
  promo_discount      BIGINT DEFAULT 0,
  -- Status
  status              ride_status NOT NULL DEFAULT 'requested',
  cancel_reason       ride_cancel_reason,
  cancel_note         TEXT,
  -- Sharing
  share_token         VARCHAR(64) UNIQUE,
  -- Timestamps
  requested_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  accepted_at         TIMESTAMPTZ,
  driver_arrived_at   TIMESTAMPTZ,
  started_at          TIMESTAMPTZ,
  completed_at        TIMESTAMPTZ,
  cancelled_at        TIMESTAMPTZ,
  -- Rating
  client_rating       SMALLINT CHECK (client_rating BETWEEN 1 AND 5),
  driver_rating       SMALLINT CHECK (driver_rating BETWEEN 1 AND 5),
  client_comment      TEXT,
  driver_comment      TEXT
);

CREATE TABLE ride_events (
  id              BIGSERIAL PRIMARY KEY,
  ride_id         UUID NOT NULL REFERENCES rides(id),
  event_type      VARCHAR(50) NOT NULL,  -- status change, location snapshot, etc.
  actor_id        UUID REFERENCES users(id),
  actor_role      user_role,
  payload         JSONB DEFAULT '{}',
  location        GEOMETRY(POINT, 4326),
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- COVOITURAGE
-- ============================================================

CREATE TABLE carpools (
  id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  driver_id           UUID NOT NULL REFERENCES driver_profiles(id),
  vehicle_id          UUID NOT NULL REFERENCES vehicles(id),
  -- Route
  origin_address      TEXT NOT NULL,
  origin_location     GEOMETRY(POINT, 4326) NOT NULL,
  destination_address TEXT NOT NULL,
  destination_location GEOMETRY(POINT, 4326) NOT NULL,
  waypoints           JSONB DEFAULT '[]',  -- [{address, location, order}]
  osrm_route          JSONB,
  -- Timing
  departure_time      TIMESTAMPTZ NOT NULL,
  estimated_arrival   TIMESTAMPTZ,
  -- Seats & Pricing
  total_seats         SMALLINT NOT NULL,
  available_seats     SMALLINT NOT NULL,
  price_per_seat      BIGINT NOT NULL,     -- centimes XOF
  -- Rules
  luggage_allowed     BOOLEAN DEFAULT TRUE,
  pets_allowed        BOOLEAN DEFAULT FALSE,
  smoking_allowed     BOOLEAN DEFAULT FALSE,
  max_detour_minutes  INTEGER DEFAULT 15,
  -- Status
  status              carpool_status NOT NULL DEFAULT 'open',
  -- OTP départ
  departure_otp_hash  TEXT,
  -- Audit
  created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE carpool_bookings (
  id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  carpool_id      UUID NOT NULL REFERENCES carpools(id),
  passenger_id    UUID NOT NULL REFERENCES users(id),
  seats_booked    SMALLINT NOT NULL DEFAULT 1,
  -- Pickup/dropoff (peut être waypoint)
  pickup_address  TEXT,
  pickup_location GEOMETRY(POINT, 4326),
  dropoff_address TEXT,
  dropoff_location GEOMETRY(POINT, 4326),
  -- Payment
  total_amount    BIGINT NOT NULL,
  -- Status
  status          booking_status NOT NULL DEFAULT 'confirmed',
  otp_hash        TEXT,                   -- QR/OTP pour embarquement
  boarded_at      TIMESTAMPTZ,
  cancel_reason   TEXT,
  cancelled_at    TIMESTAMPTZ,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (carpool_id, passenger_id)
);

-- ============================================================
-- LIVRAISON P2P
-- ============================================================

CREATE TABLE deliveries (
  id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  sender_id           UUID NOT NULL REFERENCES users(id),
  courier_id          UUID REFERENCES driver_profiles(id),
  vehicle_id          UUID REFERENCES vehicles(id),
  -- Adresses
  pickup_address      TEXT NOT NULL,
  pickup_location     GEOMETRY(POINT, 4326) NOT NULL,
  pickup_contact_name TEXT NOT NULL,
  pickup_contact_phone VARCHAR(20) NOT NULL,
  dropoff_address     TEXT NOT NULL,
  dropoff_location    GEOMETRY(POINT, 4326) NOT NULL,
  dropoff_contact_name TEXT NOT NULL,
  dropoff_contact_phone VARCHAR(20) NOT NULL,
  -- Colis
  parcel_size         parcel_size NOT NULL,
  parcel_weight_kg    NUMERIC(8,2),
  parcel_volume_m3    NUMERIC(8,3),
  parcel_category     VARCHAR(100),       -- 'électronique', 'vêtement', etc.
  parcel_description  TEXT,
  parcel_instructions TEXT,
  parcel_photo_url    TEXT,
  declared_value      BIGINT,             -- centimes XOF (pour assurance)
  is_fragile          BOOLEAN DEFAULT FALSE,
  -- Route / ETA
  osrm_route          JSONB,
  estimated_distance_m INTEGER,
  estimated_duration_s INTEGER,
  -- Pricing
  base_price          BIGINT NOT NULL,
  final_price         BIGINT,
  insurance_fee       BIGINT DEFAULT 0,
  platform_fee        BIGINT DEFAULT 0,
  -- OTP sécurité
  pickup_otp_hash     TEXT NOT NULL,
  dropoff_otp_hash    TEXT NOT NULL,
  -- Status
  status              delivery_status NOT NULL DEFAULT 'pending',
  matched_at          TIMESTAMPTZ,
  courier_accepted_at TIMESTAMPTZ,
  pickup_verified_at  TIMESTAMPTZ,
  transit_started_at  TIMESTAMPTZ,
  delivered_at        TIMESTAMPTZ,
  failed_at           TIMESTAMPTZ,
  fail_reason         TEXT,
  cancelled_at        TIMESTAMPTZ,
  cancel_reason       TEXT,
  -- Ratings
  sender_rating       SMALLINT CHECK (sender_rating BETWEEN 1 AND 5),
  courier_rating      SMALLINT CHECK (courier_rating BETWEEN 1 AND 5),
  -- Audit
  created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE delivery_events (
  id              BIGSERIAL PRIMARY KEY,
  delivery_id     UUID NOT NULL REFERENCES deliveries(id),
  event_type      VARCHAR(50) NOT NULL,
  actor_id        UUID REFERENCES users(id),
  actor_role      user_role,
  payload         JSONB DEFAULT '{}',
  location        GEOMETRY(POINT, 4326),
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- PAYMENTS & LEDGER
-- ============================================================

CREATE TABLE payments (
  id                  UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  idempotency_key     VARCHAR(255) UNIQUE NOT NULL,
  -- Référence
  reference_type      VARCHAR(20) NOT NULL,  -- 'ride', 'delivery', 'carpool'
  reference_id        UUID NOT NULL,
  -- Acteurs
  payer_id            UUID NOT NULL REFERENCES users(id),
  payee_id            UUID REFERENCES users(id),   -- driver / platform
  -- Montants
  amount              BIGINT NOT NULL,       -- centimes XOF
  platform_fee        BIGINT DEFAULT 0,
  driver_share        BIGINT DEFAULT 0,
  currency            VARCHAR(3) DEFAULT 'XOF',
  -- Méthode
  payment_method      payment_method NOT NULL,
  provider            VARCHAR(50),           -- 'wave', 'orange_money', 'paydunya'
  provider_tx_id      TEXT,                  -- ID externe fournisseur
  provider_reference  TEXT,
  provider_raw        JSONB,                 -- Réponse brute pour audit
  -- Escrow
  is_escrow           BOOLEAN DEFAULT FALSE,
  escrow_released_at  TIMESTAMPTZ,
  escrow_released_by  UUID REFERENCES users(id),
  -- Status
  status              payment_status NOT NULL DEFAULT 'pending',
  failure_code        VARCHAR(100),
  failure_message     TEXT,
  -- Webhook
  webhook_received_at TIMESTAMPTZ,
  webhook_payload     JSONB,
  -- Remboursement
  refund_amount       BIGINT DEFAULT 0,
  refunded_at         TIMESTAMPTZ,
  refund_reason       TEXT,
  -- Audit
  created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE wallet_ledger (
  id              BIGSERIAL PRIMARY KEY,
  user_id         UUID NOT NULL REFERENCES users(id),
  payment_id      UUID REFERENCES payments(id),
  entry_type      ledger_entry_type NOT NULL,
  amount          BIGINT NOT NULL,          -- positif = crédit, négatif = débit
  balance_before  BIGINT NOT NULL,
  balance_after   BIGINT NOT NULL,
  description     TEXT,
  metadata        JSONB DEFAULT '{}',
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- DISPUTES
-- ============================================================

CREATE TABLE disputes (
  id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  reference_type  VARCHAR(20) NOT NULL,  -- 'ride', 'delivery'
  reference_id    UUID NOT NULL,
  reporter_id     UUID NOT NULL REFERENCES users(id),
  reported_id     UUID REFERENCES users(id),
  dispute_type    dispute_type NOT NULL,
  description     TEXT NOT NULL,
  evidence_urls   JSONB DEFAULT '[]',
  -- Assignation admin
  assigned_to     UUID REFERENCES users(id),
  -- Résolution
  status          dispute_status NOT NULL DEFAULT 'open',
  resolution_note TEXT,
  resolution_amount BIGINT DEFAULT 0,    -- montant remboursé
  resolved_at     TIMESTAMPTZ,
  resolved_by     UUID REFERENCES users(id),
  -- Audit
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE dispute_messages (
  id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  dispute_id      UUID NOT NULL REFERENCES disputes(id),
  sender_id       UUID NOT NULL REFERENCES users(id),
  sender_role     user_role NOT NULL,
  message         TEXT NOT NULL,
  attachments     JSONB DEFAULT '[]',
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- RATINGS
-- ============================================================

CREATE TABLE ratings (
  id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  reference_type  VARCHAR(20) NOT NULL,  -- 'ride', 'delivery', 'carpool'
  reference_id    UUID NOT NULL,
  rater_id        UUID NOT NULL REFERENCES users(id),
  ratee_id        UUID NOT NULL REFERENCES users(id),
  score           SMALLINT NOT NULL CHECK (score BETWEEN 1 AND 5),
  comment         TEXT,
  tags            TEXT[] DEFAULT '{}',   -- ['ponctuel', 'propre', 'courtois']
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (reference_type, reference_id, rater_id)
);

-- ============================================================
-- TARIFICATION & ZONES
-- ============================================================

CREATE TABLE pricing_rules (
  id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  name            VARCHAR(100) NOT NULL,
  service_type    VARCHAR(20) NOT NULL,   -- 'vtc', 'delivery', 'carpool'
  category        VARCHAR(50),            -- 'eco', 'comfort', 'van', 'small', 'medium', 'large'
  vehicle_type    vehicle_type,
  -- Base fare
  base_fare       BIGINT NOT NULL,        -- centimes XOF
  per_km          BIGINT NOT NULL,
  per_minute      BIGINT NOT NULL,
  minimum_fare    BIGINT NOT NULL,
  platform_fee_pct NUMERIC(5,2) DEFAULT 15.00,  -- %
  -- Zone
  zone_polygon    GEOMETRY(POLYGON, 4326),
  city            VARCHAR(100) DEFAULT 'Dakar',
  -- Surge
  surge_enabled   BOOLEAN DEFAULT TRUE,
  -- Validity
  is_active       BOOLEAN DEFAULT TRUE,
  effective_from  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  effective_until TIMESTAMPTZ,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE surge_events (
  id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  zone            GEOMETRY(POLYGON, 4326),
  multiplier      NUMERIC(3,2) NOT NULL,
  reason          TEXT,
  starts_at       TIMESTAMPTZ NOT NULL,
  ends_at         TIMESTAMPTZ NOT NULL,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- ADMIN & AUDIT
-- ============================================================

CREATE TABLE audit_logs (
  id              BIGSERIAL PRIMARY KEY,
  actor_id        UUID REFERENCES users(id),
  actor_role      user_role,
  action          VARCHAR(100) NOT NULL,
  resource_type   VARCHAR(50),
  resource_id     UUID,
  changes         JSONB DEFAULT '{}',   -- {before, after}
  ip_address      INET,
  user_agent      TEXT,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE notifications (
  id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  user_id         UUID NOT NULL REFERENCES users(id),
  title           TEXT NOT NULL,
  body            TEXT NOT NULL,
  data            JSONB DEFAULT '{}',
  channel         VARCHAR(20) DEFAULT 'push',  -- 'push', 'sms', 'email'
  fcm_message_id  TEXT,
  is_read         BOOLEAN DEFAULT FALSE,
  read_at         TIMESTAMPTZ,
  sent_at         TIMESTAMPTZ,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE promo_codes (
  id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
  code            VARCHAR(50) UNIQUE NOT NULL,
  description     TEXT,
  discount_type   VARCHAR(20) NOT NULL,  -- 'percent', 'fixed'
  discount_value  BIGINT NOT NULL,
  max_uses        INTEGER,
  used_count      INTEGER DEFAULT 0,
  min_order_amount BIGINT DEFAULT 0,
  service_types   TEXT[] DEFAULT '{}',
  valid_from      TIMESTAMPTZ NOT NULL,
  valid_until     TIMESTAMPTZ NOT NULL,
  is_active       BOOLEAN DEFAULT TRUE,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- INDEXES PERFORMANTS
-- ============================================================

-- Users
CREATE INDEX idx_users_phone ON users(phone);
CREATE INDEX idx_users_role_status ON users(role, status);

-- Refresh tokens
CREATE INDEX idx_refresh_tokens_user ON refresh_tokens(user_id);
CREATE INDEX idx_refresh_tokens_hash ON refresh_tokens(token_hash);

-- Driver location (spatial + performance)
CREATE INDEX idx_driver_location ON driver_profiles USING GIST(current_location);
CREATE INDEX idx_driver_status ON driver_profiles(status);
CREATE INDEX idx_driver_modes ON driver_profiles USING GIN(active_modes);

-- Vehicles
CREATE INDEX idx_vehicles_driver ON vehicles(driver_id);
CREATE INDEX idx_vehicles_type_status ON vehicles(vehicle_type, status);

-- Rides
CREATE INDEX idx_rides_client ON rides(client_id);
CREATE INDEX idx_rides_driver ON rides(driver_id);
CREATE INDEX idx_rides_status ON rides(status);
CREATE INDEX idx_rides_pickup ON rides USING GIST(pickup_location);
CREATE INDEX idx_rides_created ON rides(requested_at DESC);

-- Deliveries
CREATE INDEX idx_deliveries_sender ON deliveries(sender_id);
CREATE INDEX idx_deliveries_courier ON deliveries(courier_id);
CREATE INDEX idx_deliveries_status ON deliveries(status);
CREATE INDEX idx_deliveries_pickup ON deliveries USING GIST(pickup_location);

-- Carpools
CREATE INDEX idx_carpools_driver ON carpools(driver_id);
CREATE INDEX idx_carpools_status_departure ON carpools(status, departure_time);
CREATE INDEX idx_carpools_origin ON carpools USING GIST(origin_location);

-- Location pings (spatial + time)
CREATE INDEX idx_location_pings_driver_time ON location_pings(driver_id, recorded_at DESC);
CREATE INDEX idx_location_pings_spatial ON location_pings USING GIST(location);

-- Payments
CREATE INDEX idx_payments_reference ON payments(reference_type, reference_id);
CREATE INDEX idx_payments_payer ON payments(payer_id);
CREATE INDEX idx_payments_idempotency ON payments(idempotency_key);

-- Ledger
CREATE INDEX idx_ledger_user ON wallet_ledger(user_id, created_at DESC);

-- Audit
CREATE INDEX idx_audit_actor ON audit_logs(actor_id, created_at DESC);
CREATE INDEX idx_audit_resource ON audit_logs(resource_type, resource_id);

-- ============================================================
-- TRIGGERS
-- ============================================================

-- Updated_at automatique
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = NOW();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_users_updated_at
  BEFORE UPDATE ON users FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER trg_driver_profiles_updated_at
  BEFORE UPDATE ON driver_profiles FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER trg_deliveries_updated_at
  BEFORE UPDATE ON deliveries FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER trg_payments_updated_at
  BEFORE UPDATE ON payments FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER trg_carpools_updated_at
  BEFORE UPDATE ON carpools FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
CREATE TRIGGER trg_disputes_updated_at
  BEFORE UPDATE ON disputes FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Mise à jour automatique available_seats du covoiturage
CREATE OR REPLACE FUNCTION update_carpool_seats()
RETURNS TRIGGER AS $$
BEGIN
  IF TG_OP = 'INSERT' AND NEW.status = 'confirmed' THEN
    UPDATE carpools SET available_seats = available_seats - NEW.seats_booked WHERE id = NEW.carpool_id;
  ELSIF TG_OP = 'UPDATE' AND OLD.status = 'confirmed' AND NEW.status = 'cancelled' THEN
    UPDATE carpools SET available_seats = available_seats + OLD.seats_booked WHERE id = OLD.carpool_id;
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_carpool_booking_seats
  AFTER INSERT OR UPDATE ON carpool_bookings FOR EACH ROW EXECUTE FUNCTION update_carpool_seats();

-- Mise à jour rating driver
CREATE OR REPLACE FUNCTION update_driver_rating()
RETURNS TRIGGER AS $$
BEGIN
  UPDATE driver_profiles dp
  SET
    rating = (
      SELECT ROUND(AVG(r.score)::NUMERIC, 2)
      FROM ratings r
      JOIN users u ON u.id = NEW.ratee_id
      WHERE r.ratee_id = NEW.ratee_id
    ),
    total_ratings = (
      SELECT COUNT(*) FROM ratings WHERE ratee_id = NEW.ratee_id
    )
  WHERE dp.user_id = NEW.ratee_id;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_update_driver_rating
  AFTER INSERT ON ratings FOR EACH ROW EXECUTE FUNCTION update_driver_rating();
