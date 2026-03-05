"""Tests unitaires — sécurité (JWT, tokens, chiffrement)."""
from datetime import UTC, datetime, timedelta

import pytest

from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_access_token,
    decrypt_sensitive,
    encrypt_sensitive,
    generate_otp,
    hash_otp,
    hash_token,
    verify_otp,
)


class TestJWT:
    def test_create_and_decode_token(self):
        token = create_access_token(subject="user-123", role="client")
        payload = decode_access_token(token)
        assert payload["sub"] == "user-123"
        assert payload["role"] == "client"
        assert payload["type"] == "access"

    def test_expired_token_raises(self):
        token = create_access_token(
            subject="user-123",
            role="client",
            expires_delta=timedelta(seconds=-1),  # Déjà expiré
        )
        with pytest.raises(ValueError, match="Invalid token"):
            decode_access_token(token)

    def test_tampered_token_raises(self):
        token = create_access_token(subject="user-123", role="client")
        tampered = token[:-5] + "AAAAA"
        with pytest.raises(ValueError):
            decode_access_token(tampered)

    def test_refresh_token_is_urlsafe(self):
        token = create_refresh_token()
        assert len(token) > 32
        # URL-safe chars only
        import re
        assert re.match(r"^[A-Za-z0-9_\-]+$", token)

    def test_different_subjects_different_tokens(self):
        t1 = create_access_token("user-1", "client")
        t2 = create_access_token("user-2", "client")
        assert t1 != t2

    def test_token_hash_deterministic(self):
        token = "my-refresh-token"
        h1 = hash_token(token)
        h2 = hash_token(token)
        assert h1 == h2

    def test_different_tokens_different_hashes(self):
        h1 = hash_token("token-a")
        h2 = hash_token("token-b")
        assert h1 != h2


class TestOtpSecurity:
    def test_otp_is_digits_only(self):
        for _ in range(20):
            otp = generate_otp(6)
            assert otp.isdigit()

    def test_otp_correct_length(self):
        for length in [4, 6, 8]:
            otp = generate_otp(length)
            assert len(otp) == length

    def test_otp_hash_and_verify(self):
        otp = "123456"
        hashed = hash_otp(otp)
        assert verify_otp(otp, hashed)

    def test_wrong_otp_not_verified(self):
        otp = "123456"
        hashed = hash_otp(otp)
        assert not verify_otp("654321", hashed)

    def test_otp_hashes_are_different_for_same_value(self):
        """bcrypt doit générer des hashes différents (salt aléatoire)."""
        otp = "123456"
        h1 = hash_otp(otp)
        h2 = hash_otp(otp)
        assert h1 != h2  # Salts différents
        # Mais les deux vérifient avec le bon code
        assert verify_otp(otp, h1)
        assert verify_otp(otp, h2)


class TestEncryption:
    def test_encrypt_decrypt_roundtrip(self):
        original = "SENEGAL-CNI-123456789"
        encrypted = encrypt_sensitive(original)
        assert encrypted != original
        decrypted = decrypt_sensitive(encrypted)
        assert decrypted == original

    def test_different_plaintext_different_ciphertext(self):
        e1 = encrypt_sensitive("data-1")
        e2 = encrypt_sensitive("data-2")
        assert e1 != e2

    def test_encrypted_data_not_readable(self):
        """Les données chiffrées ne doivent pas contenir le texte clair."""
        original = "CNI-123456789"
        encrypted = encrypt_sensitive(original)
        assert original not in encrypted
