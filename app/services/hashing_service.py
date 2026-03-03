import hashlib


class HashingService:
    """Utility for generating stable hashes used in duplicate detection."""

    @staticmethod
    def generate_hash(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()
